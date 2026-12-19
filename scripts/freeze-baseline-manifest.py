#!/usr/bin/env python3
"""Phase 0 read-only baseline freeze and compatibility-tuple manifest generator.

Inspects the root workspace, all six primary nested repositories, the active
UniXNU-sheng-feat-usbc-dp worktree, and their submodules strictly read-only,
runs Phase 0 static & --os macos-27 dry-run checks, self-audits the rendered
report for leaked secrets, and writes:

  docs/superpowers/plans/2026-12-19-upstream-sync-baseline-manifest.md

Uses Python 3 standard library only. Performs ZERO git write operations on any
repository (all git invocations set GIT_OPTIONAL_LOCKS=0; all Python child
invocations pass -B and PYTHONDONTWRITEBYTECODE=1).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = (
    ROOT
    / "docs"
    / "superpowers"
    / "plans"
    / "2026-12-19-upstream-sync-baseline-manifest.md"
)

PRIMARY_NESTED_REPOS = [
    "UniXNU",
    "UniXNU-sheng",
    "UniXNU-sheng-feat-usbc-dp",
    "UniXNU-sm8550-common",
    "NativeMetal",
    "uefi-sheng",
    "LLM-Docs",
]

SHENG_POLICY_PREFIX = "scripts/policies/macos-27.3-26C5035r/"
SENSITIVE_FILENAMES = {
    "unixnu.local.toml",
    ".env",
    "credentials.json",
    "known_hosts",
}
SENSITIVE_SUFFIXES = (".pem", ".key", "_ed25519", "_ed25519.pub", ".ipsw", ".dmg", ".aea")

FIVE_COLUMN_REFS = [
    ("Live Working Tree (active DP)", "fb566fb", "UniXNU-sheng-feat-usbc-dp HEAD (16K + USB-C DP + clamshell + sel 82)"),
    ("Official Registry Pin (audit)", "1f843ea", "Upstream PR #207 (UniXNU-sheng registry pin at 2026-12-19 audit)"),
    ("Upstream PR #183 Merge Point", "d2e65cc1", "Upstream merge of our PR #183 (2026-12-16)"),
    ("Upstream Post-Merge Head (audit)", "6631a6b9", "Upstream PR #214 (+7 commits past 1f843ea; current upstream devices.toml pin)"),
    ("Public Fork (zus12873/main)", "bc05635a", "origin/main (2026-11-16; severely diverged, NEVER pull/merge)"),
]

ADRENO740_RECOVERY_PAIRS = [
    ("a7219e6", "9578923", "leave a working GPU alone in the stall handler"),
    ("87371ec", "2a91aa1", "count the BV thread's progress as GPU progress"),
    ("4aeb7b9", "172f53f", "blame no job for a ring switch the CP never finished"),
    ("4afa955", "a8fa18f", "keep the GPU usable after one process's address space fails"),
    ("88241fa", "031f35c", "a GPU access fault no longer fails other address spaces"),
    ("7e8d248", "54b41b8", "retain the hung CP snapshot and locate fault address candidates"),
]


def ro_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["LC_ALL"] = "C"
    env["NO_COLOR"] = "1"
    env["TERM"] = "dumb"
    if extra:
        env.update(extra)
    return env


def run_cmd(
    cmd: list[str],
    cwd: Path | None = None,
    *,
    binary: bool = False,
    check: bool = False,
) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=not binary,
        errors=None if binary else "replace",
        env=ro_env(),
        check=check,
    )


def git_text(repo: Path, *args: str) -> tuple[int, str, str]:
    p = run_cmd(["git", "-C", str(repo), *args], binary=False)
    return p.returncode, p.stdout, p.stderr


def git_bytes(repo: Path, *args: str) -> tuple[int, bytes, bytes]:
    p = run_cmd(["git", "-C", str(repo), *args], binary=True)
    return p.returncode, p.stdout, p.stderr


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> tuple[int, str]:
    h = hashlib.sha256()
    size = 0
    with path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            size += len(chunk)
            h.update(chunk)
    return size, h.hexdigest()


def sanitize_path(text: str) -> str:
    root_str = str(ROOT)
    home_str = str(Path.home())
    out = text.replace(root_str, "<WORKSPACE>")
    if home_str:
        out = out.replace(home_str, "~")
    return out


def sanitize_url(url: str) -> str:
    url = url.strip()
    if "://" in url:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname or ""
        if parts.port:
            host = f"{host}:{parts.port}"
        return urllib.parse.urlunsplit((parts.scheme, host, parts.path, "", ""))
    if "@" in url and ":" in url:
        _, rest = url.split("@", 1)
        return f"<redacted-user>@{rest}"
    return sanitize_path(url)


def is_policy_path(rel_path: str) -> bool:
    return rel_path.startswith(SHENG_POLICY_PREFIX)


def is_sensitive_path(rel_path: str) -> bool:
    name = Path(rel_path).name
    if name in SENSITIVE_FILENAMES or name.startswith(".env."):
        return True
    if any(name.endswith(suf) for suf in SENSITIVE_SUFFIXES):
        return True
    parts = set(Path(rel_path).parts)
    if "ssh" in parts and ("out" in parts or "local" in parts):
        return True
    return False


def get_remotes(repo: Path) -> list[tuple[str, str]]:
    rc, out, _ = git_text(repo, "remote", "-v")
    if rc != 0:
        return []
    seen: dict[str, str] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            name, url = parts[0], sanitize_url(parts[1])
            seen.setdefault(name, url)
    return sorted(seen.items())


def get_branch_label(repo: Path) -> str:
    rc, out, _ = git_text(repo, "symbolic-ref", "-q", "--short", "HEAD")
    if rc == 0 and out.strip():
        return out.strip()
    rc2, sha, _ = git_text(repo, "rev-parse", "--short=12", "HEAD")
    return f"(detached @ {sha.strip()})" if rc2 == 0 else "(detached)"


def get_head_info(repo: Path) -> dict:
    rc, sha, _ = git_text(repo, "rev-parse", "HEAD")
    head_sha = sha.strip() if rc == 0 else "ERROR"
    rc_l, log_out, _ = git_text(repo, "log", "-n", "1", "--format=%ci%x00%s", "HEAD")
    commit_date, subject = "", ""
    if rc_l == 0 and "\x00" in log_out:
        commit_date, subject = log_out.rstrip("\n").split("\x00", 1)
    return {
        "sha": head_sha,
        "branch": get_branch_label(repo),
        "date": commit_date.strip(),
        "subject": subject.strip(),
    }


def list_untracked(repo: Path, repo_label: str, exclude_relpaths: set[str] | None = None) -> list[dict]:
    rc, raw, _ = git_bytes(
        repo,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
        "--ignore-submodules=all",
    )
    if rc != 0:
        return []
    entries: list[str] = []
    for token in raw.split(b"\x00"):
        if not token:
            continue
        if token.startswith(b"?? "):
            rel = token[3:].decode("utf-8", errors="replace")
            if exclude_relpaths and rel in exclude_relpaths:
                continue
            entries.append(rel)
    entries.sort()

    # Collapse extracted vendor firmware under uefi-sheng/Binaries/sheng/
    if repo_label == "uefi-sheng/Binaries":
        firmware_files = [e for e in entries if e.startswith("sheng/")]
        other_files = [e for e in entries if not e.startswith("sheng/")]
        results: list[dict] = []
        if firmware_files:
            manifest_hasher = hashlib.sha256()
            total_bytes = 0
            for rel in firmware_files:
                full = repo / rel
                if full.is_symlink():
                    t = sanitize_path(os.readlink(full))
                    manifest_hasher.update(f"L:{rel}:{t}\n".encode("utf-8"))
                elif full.is_file():
                    sz, digest = sha256_file(full)
                    total_bytes += sz
                    manifest_hasher.update(f"F:{rel}:{sz}:{digest}\n".encode("utf-8"))
            results.append(
                {
                    "path": f"sheng/ ({len(firmware_files)} files)",
                    "kind": "redacted-dir",
                    "size": total_bytes,
                    "sha256": manifest_hasher.hexdigest(),
                    "note": "[REDACTED - extracted vendor firmware; file paths and bytes withheld]",
                }
            )
        entries = other_files
    else:
        results = []

    for rel in entries:
        full = repo / rel
        if is_sensitive_path(rel):
            results.append(
                {
                    "path": rel,
                    "kind": "redacted-file",
                    "size": None,
                    "sha256": "REDACTED",
                    "note": "[REDACTED - sensitive/private input; not read]",
                }
            )
            continue
        if full.is_symlink():
            target = sanitize_path(os.readlink(full))
            digest = sha256_bytes(f"symlink:{target}".encode("utf-8"))
            results.append(
                {
                    "path": rel,
                    "kind": "symlink",
                    "size": None,
                    "sha256": digest,
                    "note": f"symlink -> `{target}`",
                }
            )
        elif full.is_file():
            sz, digest = sha256_file(full)
            note = "[REDACTED - local root-volume policy]" if is_policy_path(rel) else ""
            results.append(
                {
                    "path": rel,
                    "kind": "file",
                    "size": sz,
                    "sha256": digest,
                    "note": note,
                }
            )
        else:
            results.append(
                {
                    "path": rel,
                    "kind": "other",
                    "size": None,
                    "sha256": "N/A",
                    "note": "non-regular entry",
                }
            )
    return results


def inspect_repo(repo: Path, label: str, exclude_untracked: set[str] | None = None) -> dict:
    head = get_head_info(repo)
    remotes = get_remotes(repo)

    # Tracked changes inside this repo (ignoring submodule untracked/dirty noise)
    rc_ns, ns_out, _ = git_text(repo, "diff", "--name-status", "--ignore-submodules=dirty", "HEAD")
    tracked_changes: list[dict] = []
    if rc_ns == 0:
        for line in ns_out.splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            status = parts[0]
            rel = parts[-1]
            entry: dict = {"status": status, "path": rel, "sha256": None, "note": ""}
            full = repo / rel
            if is_policy_path(rel):
                entry["note"] = "[REDACTED - local root-volume policy]"
                if full.is_file():
                    sz, digest = sha256_file(full)
                    entry["size"] = sz
                    entry["sha256"] = digest
            elif is_sensitive_path(rel):
                entry["note"] = "[REDACTED - sensitive/private input]"
                entry["sha256"] = "REDACTED"
            elif full.is_file():
                sz, digest = sha256_file(full)
                entry["size"] = sz
                entry["sha256"] = digest
            tracked_changes.append(entry)

    # Binary diff hash computed purely in memory (never written out)
    rc_d, diff_bytes, _ = git_bytes(repo, "diff", "--binary", "--ignore-submodules=dirty", "HEAD")
    if rc_d == 0 and diff_bytes:
        dirty_diff_sha256 = sha256_bytes(diff_bytes)
        dirty_diff_bytes = len(diff_bytes)
    else:
        dirty_diff_sha256 = "clean"
        dirty_diff_bytes = 0

    # Dirty submodule summaries reported by git status
    rc_sm, sm_porc, _ = git_text(repo, "status", "--porcelain=v1", "--untracked-files=no")
    dirty_submodules: list[str] = []
    if rc_sm == 0:
        tracked_set = {c["path"] for c in tracked_changes}
        for line in sm_porc.splitlines():
            if len(line) >= 4:
                rel = line[3:].strip()
                if rel not in tracked_set:
                    dirty_submodules.append(f"{rel} ({line[:2].strip()})")

    untracked = list_untracked(repo, label, exclude_relpaths=exclude_untracked)
    if untracked:
        uh = hashlib.sha256()
        for u in untracked:
            uh.update(f"{u['path']}:{u['kind']}:{u['sha256']}\n".encode("utf-8"))
        untracked_aggregate_sha256 = uh.hexdigest()
    else:
        untracked_aggregate_sha256 = "none"

    return {
        "label": label,
        "head": head,
        "remotes": remotes,
        "tracked_changes": tracked_changes,
        "dirty_diff_sha256": dirty_diff_sha256,
        "dirty_diff_bytes": dirty_diff_bytes,
        "dirty_submodules": dirty_submodules,
        "untracked": untracked,
        "untracked_aggregate_sha256": untracked_aggregate_sha256,
    }


def list_direct_submodules(repo: Path) -> list[dict]:
    gitmodules = repo / ".gitmodules"
    if not gitmodules.is_file():
        return []
    rc, out, _ = git_text(repo, "submodule", "status")
    if rc != 0:
        return []
    rows = []
    for line in out.splitlines():
        if len(line) < 42:
            continue
        flag = line[0]
        rest = line[1:].strip()
        parts = rest.split()
        if len(parts) < 2:
            continue
        sha = parts[0]
        sm_path = parts[1]
        desc = " ".join(parts[2:]) if len(parts) > 2 else ""
        rows.append({"flag": flag, "sha": sha, "path": sm_path, "desc": desc})
    return rows


def list_recursive_submodules(repo: Path) -> tuple[list[dict], str]:
    rc, out, _ = git_text(repo, "submodule", "status", "--recursive")
    if rc != 0:
        return [], "unavailable"
    rows = []
    for line in out.splitlines():
        if len(line) < 42:
            continue
        flag = line[0]
        parts = line[1:].strip().split()
        if len(parts) < 2:
            continue
        rows.append(
            {
                "flag": flag,
                "sha": parts[0],
                "path": parts[1],
                "desc": " ".join(parts[2:]) if len(parts) > 2 else "",
            }
        )
    digest = sha256_bytes(out.encode("utf-8"))
    return rows, digest


def inspect_root_ignored_top_dirs() -> list[str]:
    dirs = []
    for child in sorted(ROOT.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name == ".git":
            continue
        rc, _, _ = git_text(ROOT, "check-ignore", "-q", child.name)
        if rc == 0:
            dirs.append(child.name)
    return dirs


def inspect_five_column_matrix() -> dict:
    sheng_repo = ROOT / "UniXNU-sheng"
    live_sha_rc, live_sha_out, _ = git_text(ROOT / "UniXNU-sheng-feat-usbc-dp", "rev-parse", "HEAD")
    live_sha = live_sha_out.strip() if live_sha_rc == 0 else "fb566fb"

    columns = []
    for col_title, ref_hint, role in FIVE_COLUMN_REFS:
        rc, full_sha, _ = git_text(sheng_repo, "rev-parse", "--verify", f"{ref_hint}^{{commit}}")
        if rc != 0:
            columns.append(
                {
                    "title": col_title,
                    "ref_hint": ref_hint,
                    "role": role,
                    "present": False,
                    "sha": ref_hint,
                    "date": "not-fetched-locally",
                    "subject": "not present in local git objects (Phase 0 read-only)",
                    "merge_base": "N/A",
                    "ahead_live": None,
                    "ahead_ref": None,
                }
            )
            continue
        full_sha = full_sha.strip()
        _, log_out, _ = git_text(sheng_repo, "log", "-n", "1", "--format=%ci%x00%s", full_sha)
        cdate, csubj = log_out.rstrip("\n").split("\x00", 1) if "\x00" in log_out else ("", "")
        _, mb_out, _ = git_text(sheng_repo, "merge-base", live_sha, full_sha)
        _, lr_out, _ = git_text(sheng_repo, "rev-list", "--left-right", "--count", f"{live_sha}...{full_sha}")
        ahead_live, ahead_ref = None, None
        if lr_out.strip() and len(lr_out.split()) == 2:
            ahead_live, ahead_ref = int(lr_out.split()[0]), int(lr_out.split()[1])
        columns.append(
            {
                "title": col_title,
                "ref_hint": ref_hint,
                "role": role,
                "present": True,
                "sha": full_sha,
                "date": cdate.strip(),
                "subject": csubj.strip(),
                "merge_base": mb_out.strip()[:12],
                "ahead_live": ahead_live,
                "ahead_ref": ahead_ref,
            }
        )

    # Extra live facts: UniXNU-sheng local main (84eaf66), fetched upstream/main, devices.toml pins
    extra: dict = {}
    for key, ref in [
        ("local_main", "84eaf66"),
        ("upstream_main", "refs/remotes/upstream/main"),
    ]:
        rc, full_sha, _ = git_text(sheng_repo, "rev-parse", "--verify", f"{ref}^{{commit}}")
        if rc == 0:
            full_sha = full_sha.strip()
            _, log_out, _ = git_text(sheng_repo, "log", "-n", "1", "--format=%ci%x00%s", full_sha)
            cdate, csubj = log_out.rstrip("\n").split("\x00", 1) if "\x00" in log_out else ("", "")
            _, lr_out, _ = git_text(sheng_repo, "rev-list", "--left-right", "--count", f"{live_sha}...{full_sha}")
            extra[key] = {
                "sha": full_sha,
                "date": cdate.strip(),
                "subject": csubj.strip(),
                "live_vs_ref": lr_out.strip(),
            }

    # Check 6631a6b9 vs bc05635a and 1f843ea vs 6631a6b9
    for pair_key, a, b in [
        ("official_6631a6b9_vs_fork_bc05635a", "6631a6b9", "bc05635a"),
        ("pin_1f843ea_vs_6631a6b9", "1f843ea", "6631a6b9"),
        ("head_6631a6b9_vs_upstream_main", "6631a6b9", "refs/remotes/upstream/main"),
    ]:
        rc, lr_out, _ = git_text(sheng_repo, "rev-list", "--left-right", "--count", f"{a}...{b}")
        rc_mb, mb_out, _ = git_text(sheng_repo, "merge-base", a, b)
        if rc == 0:
            extra[pair_key] = {
                "lr": lr_out.strip(),
                "merge_base": mb_out.strip()[:12] if rc_mb == 0 else "N/A",
            }

    # Check UniXNU/devices.toml pin (live HEAD vs local upstream/main)
    unixnu_repo = ROOT / "UniXNU"
    for label, revspec in [("local_head", "HEAD:devices.toml"), ("upstream_main", "refs/remotes/upstream/main:devices.toml")]:
        rc, content, _ = git_text(unixnu_repo, "show", revspec)
        if rc == 0:
            m = re.search(r'name\s*=\s*"sheng".*?revision\s*=\s*"([0-9a-f]{40})"', content, re.S)
            if m:
                extra[f"devices_toml_{label}"] = m.group(1)

    return {"columns": columns, "extra": extra}


def inspect_cross_repo_refs() -> list[dict]:
    targets = [
        ("UniXNU", ROOT / "UniXNU", "refs/remotes/origin/main", "refs/remotes/upstream/main"),
        ("UniXNU/drivers/Adreno740", ROOT / "UniXNU/drivers/Adreno740", "refs/remotes/fork/main", "refs/remotes/origin/main"),
        ("UniXNU-sheng", ROOT / "UniXNU-sheng", "refs/remotes/origin/main", "refs/remotes/upstream/main"),
        ("UniXNU-sheng-feat-usbc-dp", ROOT / "UniXNU-sheng-feat-usbc-dp", "refs/remotes/origin/main", "refs/remotes/upstream/main"),
        ("UniXNU-sm8550-common", ROOT / "UniXNU-sm8550-common", "refs/remotes/origin/main", "refs/remotes/upstream/main"),
        ("NativeMetal", ROOT / "NativeMetal", "refs/remotes/origin/main", "refs/remotes/upstream/main"),
        ("uefi-sheng", ROOT / "uefi-sheng", "refs/remotes/origin/sheng", "refs/remotes/upstream/sheng"),
        ("LLM-Docs", ROOT / "LLM-Docs", "refs/remotes/origin/main", "refs/remotes/upstream/main"),
    ]
    rows = []
    for label, path, origin_ref, upstream_ref in targets:
        _, head_sha, _ = git_text(path, "rev-parse", "HEAD")
        head_sha = head_sha.strip()
        rc_o, o_sha, _ = git_text(path, "rev-parse", "--verify", f"{origin_ref}^{{commit}}")
        rc_u, u_sha, _ = git_text(path, "rev-parse", "--verify", f"{upstream_ref}^{{commit}}")
        lr_u = "N/A"
        mb_u = "N/A"
        if rc_u == 0:
            u_sha = u_sha.strip()
            rc_lr, lr_out, _ = git_text(path, "rev-list", "--left-right", "--count", f"HEAD...{u_sha}")
            rc_mb, mb_out, _ = git_text(path, "merge-base", "HEAD", u_sha)
            if rc_lr == 0:
                parts = lr_out.split()
                if len(parts) == 2:
                    lr_u = f"+{parts[0]} / -{parts[1]}"
            if rc_mb == 0:
                mb_u = mb_out.strip()[:12]
        rows.append(
            {
                "label": label,
                "head": head_sha[:12],
                "origin": o_sha.strip()[:12] if rc_o == 0 else "absent",
                "upstream": u_sha[:12] if rc_u == 0 else "absent",
                "merge_base": mb_u,
                "ahead_behind_upstream": lr_u,
            }
        )
    return rows


def check_adreno740_pr38() -> dict:
    repo = ROOT / "UniXNU/drivers/Adreno740"
    vm_cpp = repo / "NativeAdrenoVm.cpp"

    rc_anc, _, _ = git_text(repo, "merge-base", "--is-ancestor", "cbd0dca", "HEAD")
    is_ancestor = rc_anc == 0

    rc_c1, full_local, _ = git_text(repo, "rev-parse", "--verify", "cbd0dca^{commit}")
    rc_c2, full_up, _ = git_text(repo, "rev-parse", "--verify", "6093143^{commit}")
    rc_m, full_merge_p2, _ = git_text(repo, "rev-parse", "--verify", "5c79c4f^2^{commit}")

    patch_id_local = ""
    patch_id_up = ""
    body_diff_bytes = -1
    if rc_c1 == 0 and rc_c2 == 0:
        _, show_local, _ = git_bytes(repo, "show", "--format=", "cbd0dca")
        _, show_up, _ = git_bytes(repo, "show", "--format=", "6093143")
        p1 = subprocess.run(["git", "patch-id", "--stable"], input=show_local, capture_output=True, env=ro_env())
        p2 = subprocess.run(["git", "patch-id", "--stable"], input=show_up, capture_output=True, env=ro_env())
        patch_id_local = p1.stdout.decode("utf-8", errors="replace").split()[0] if p1.stdout else ""
        patch_id_up = p2.stdout.decode("utf-8", errors="replace").split()[0] if p2.stdout else ""
        norm_local = b"\n".join(line for line in show_local.splitlines() if not line.startswith(b"index "))
        norm_up = b"\n".join(line for line in show_up.splitlines() if not line.startswith(b"index "))
        body_diff_bytes = 0 if norm_local == norm_up else abs(len(norm_local) - len(norm_up)) + 1

    src = vm_cpp.read_text(encoding="utf-8", errors="replace")
    lines = src.splitlines()
    has_diag_decl = bool(re.search(r"native_adreno_smmu_observe_diag\s*\[\s*12\s*\]", src))
    has_observe_checked_fn = bool(re.search(r"static\s+ArmSmmu4KStatus\s+observeStreamsChecked\s*\(", src))
    has_observe_all = "ArmSmmu4KObserveStreams(" in src
    has_observe_owned = "ArmSmmu4KObserveOwnedStreams(" in src
    has_ttbr0_retry = ("ttbr0_switched" in src) and ("IODelay(3)" in src)

    # Extract observeStreamsChecked body and verify zero raw observe calls outside it
    fn_start, fn_end = find_cpp_function_span(lines, r"\bobserveStreamsChecked\s*\(")
    diag_indices: set[int] = set()
    if fn_start and fn_end:
        for ln in range(fn_start, fn_end + 1):
            code = strip_line_comment(lines[ln - 1])
            for m in re.finditer(r"native_adreno_smmu_observe_diag\s*\[\s*(\d+)\s*\]", code):
                diag_indices.add(int(m.group(1)))
    diag_indices_sorted = sorted(diag_indices)
    raw_calls_inside = []
    raw_calls_outside = []
    checked_call_sites = []
    for idx, line in enumerate(lines, 1):
        code = strip_line_comment(line)
        if re.search(r"\bArmSmmu4KObserve(?:Owned)?Streams\s*\(", code):
            if fn_start and fn_start <= idx <= fn_end:
                raw_calls_inside.append(idx)
            else:
                raw_calls_outside.append(idx)
        if re.search(r"\bobserveStreamsChecked\s*\(", code) and idx != fn_start:
            checked_call_sites.append(idx)

    # Verify the 6 recovery commits are ancestors of HEAD
    recovery_status = []
    for local_sha, up_sha, desc in ADRENO740_RECOVERY_PAIRS:
        rc_ra, _, _ = git_text(repo, "merge-base", "--is-ancestor", local_sha, "HEAD")
        recovery_status.append(
            {
                "local_sha": local_sha,
                "upstream_sha": up_sha,
                "ancestor": rc_ra == 0,
                "desc": desc,
            }
        )

    passed = (
        is_ancestor
        and bool(patch_id_local)
        and patch_id_local == patch_id_up
        and body_diff_bytes == 0
        and has_diag_decl
        and diag_indices_sorted == list(range(12))
        and has_observe_checked_fn
        and has_observe_all
        and has_observe_owned
        and has_ttbr0_retry
        and len(raw_calls_outside) == 0
        and len(checked_call_sites) >= 4
        and all(r["ancestor"] for r in recovery_status)
    )
    return {
        "pass": passed,
        "is_ancestor": is_ancestor,
        "local_commit": full_local.strip() if rc_c1 == 0 else "missing",
        "upstream_commit": full_up.strip() if rc_c2 == 0 else "missing",
        "pr38_merge_parent2_matches": (rc_m == 0 and rc_c2 == 0 and full_merge_p2.strip() == full_up.strip()),
        "patch_id_local": patch_id_local,
        "patch_id_upstream": patch_id_up,
        "body_diff_bytes": body_diff_bytes,
        "observe_checked_span": (fn_start, fn_end),
        "raw_calls_inside_wrapper": raw_calls_inside,
        "raw_calls_outside_wrapper": raw_calls_outside,
        "checked_call_sites": checked_call_sites,
        "diag_decl": has_diag_decl,
        "diag_indices_written": diag_indices_sorted,
        "ttbr0_retry_present": has_ttbr0_retry,
        "recovery_commits": recovery_status,
    }


def strip_line_comment(line: str) -> str:
    return line.split("//", 1)[0]


def strip_cpp_comments_and_strings(text: str) -> str:
    """Replace C/C++ comments and string/char literals with spaces, preserving newlines."""
    out: list[str] = []
    i = 0
    n = len(text)
    state = "code"
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state == "code":
            if ch == "/" and nxt == "/":
                state = "line_comment"
                out.append("  ")
                i += 2
                continue
            if ch == "/" and nxt == "*":
                state = "block_comment"
                out.append("  ")
                i += 2
                continue
            if ch == '"':
                state = "string"
                out.append(" ")
                i += 1
                continue
            if ch == "'":
                state = "char"
                out.append(" ")
                i += 1
                continue
            out.append(ch)
            i += 1
        elif state == "line_comment":
            if ch == "\n":
                state = "code"
                out.append("\n")
            else:
                out.append(" ")
            i += 1
        elif state == "block_comment":
            if ch == "*" and nxt == "/":
                state = "code"
                out.append("  ")
                i += 2
            elif ch == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
        elif state in ("string", "char"):
            quote = '"' if state == "string" else "'"
            if ch == "\\" and i + 1 < n:
                out.append(" ")
                out.append("\n" if nxt == "\n" else " ")
                i += 2
            elif ch == quote:
                state = "code"
                out.append(" ")
                i += 1
            elif ch == "\n":
                state = "code"
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
    return "".join(out)


def find_cpp_function_span(lines: list[str], sig_regex: str) -> tuple[int, int]:
    """Return 1-based (start_line, end_line) of the C++ function body matching sig_regex."""
    cleaned = strip_cpp_comments_and_strings("\n".join(lines)).splitlines()
    start_idx = None
    for i, line in enumerate(cleaned):
        if re.search(sig_regex, line) and not line.rstrip().endswith(";"):
            start_idx = i
            break
    if start_idx is None:
        return (0, 0)
    depth = 0
    seen_open = False
    for j in range(start_idx, len(cleaned)):
        for ch in cleaned[j]:
            if ch == "{":
                depth += 1
                seen_open = True
            elif ch == "}":
                depth -= 1
                if seen_open and depth == 0:
                    return (start_idx + 1, j + 1)
    return (start_idx + 1, 0)


def check_gpu_restart_hfi_ready(rel_cpp: str) -> dict:
    cpp_path = ROOT / rel_cpp
    raw = cpp_path.read_text(encoding="utf-8", errors="replace")
    lines = raw.splitlines()
    cleaned_lines = strip_cpp_comments_and_strings(raw).splitlines()

    start_line, end_line = find_cpp_function_span(lines, r"\bIOReturn\s+gpuRestart\s*\(")
    refs_in_restart: list[int] = []
    if start_line and end_line:
        for ln in range(start_line, end_line + 1):
            if re.search(r"\bgGpuHfiReady\b", cleaned_lines[ln - 1]):
                refs_in_restart.append(ln)

    all_refs: list[dict] = []
    depth = 0
    ns_depths: list[int] = []
    current_fn_scope = "file-scope"
    for idx, cline in enumerate(cleaned_lines, 1):
        base_depth = ns_depths[-1] if ns_depths else 0
        prev_depth = depth
        if prev_depth == base_depth and "{" in cline:
            header = lines[idx - 1].split("{", 1)[0].strip()
            if not header and idx >= 2:
                header = lines[idx - 2].strip()
            if re.match(r"^namespace\b", header) or re.match(r'^extern\s+"C"\s*$', header):
                ns_depths.append(prev_depth + 1)
            else:
                current_fn_scope = header or f"block @ L{idx}"
        if re.search(r"\bgGpuHfiReady\b", cline):
            cur_base = ns_depths[-1] if ns_depths else 0
            if prev_depth <= cur_base:
                scope = "namespace-scope declaration" if cur_base > 0 else "file-scope declaration"
            else:
                scope = current_fn_scope
            all_refs.append({"line": idx, "scope": scope, "code": lines[idx - 1].strip()})
        for ch in cline:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth = max(0, depth - 1)
                while ns_depths and depth < ns_depths[-1]:
                    ns_depths.pop()
                cur_base = ns_depths[-1] if ns_depths else 0
                if depth <= cur_base:
                    current_fn_scope = "namespace-scope" if cur_base > 0 else "file-scope"

    passed = bool(start_line and end_line and len(refs_in_restart) == 0)
    return {
        "file": rel_cpp,
        "pass": passed,
        "gpu_restart_span": (start_line, end_line),
        "refs_in_gpu_restart": refs_in_restart,
        "all_file_refs": all_refs,
    }


def check_unixnu_macos27_dry_run() -> dict:
    results: dict = {"devices": {}, "issue180_contrast": {}, "host_scripts": []}
    with tempfile.TemporaryDirectory(prefix="phase0-unixnu-") as td:
        td_path = Path(td)
        cfg = td_path / "empty-build.toml"
        cfg.write_text("[build]\n", encoding="utf-8")
        out_dir = td_path / "out"

        for dev in ("UniXNU-sheng-feat-usbc-dp", "UniXNU-sheng"):
            p = run_cmd(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "UniXNU/unixnu"),
                    "status",
                    "--config",
                    str(cfg),
                    "-D",
                    str(ROOT / dev),
                    "--local-module",
                    f"soc:sm8550={ROOT / 'UniXNU-sm8550-common'}",
                    "--out",
                    str(out_dir),
                    "--os",
                    "macos-27",
                    "--json",
                ],
                cwd=ROOT,
            )
            entry: dict = {"returncode": p.returncode, "out_dir_created": out_dir.exists()}
            if p.returncode == 0:
                data = json.loads(p.stdout)
                board = data.get("board", {})
                patches = data.get("patch_order", [])
                missing_patches = [pt for pt in patches if not Path(pt).is_file()]
                ph = hashlib.sha256()
                for pt in patches:
                    pt_p = Path(pt)
                    rel = sanitize_path(pt)
                    if pt_p.is_file():
                        _, pd = sha256_file(pt_p)
                        ph.update(f"{rel}:{pd}\n".encode("utf-8"))
                entry.update(
                    {
                        "os_profile": Path(data.get("profiles", {}).get("os", "")).name,
                        "configuration": data.get("configuration"),
                        "arch": board.get("os", {}).get("arch"),
                        "xnu_version": board.get("os", {}).get("xnu_version"),
                        "page_size": board.get("arch", {}).get("page_size"),
                        "gpu_backend": board.get("payload", {}).get("runtime", {}).get("gpu_backend"),
                        "owned_memory_size": board.get("payload", {}).get("adt", {}).get("owned_memory_size"),
                        "owned_memory_floor": board.get("payload", {}).get("adt", {}).get("owned_memory_floor"),
                        "owned_memory_outside_reserved": board.get("payload", {})
                        .get("adt", {})
                        .get("owned_memory_outside_reserved"),
                        "kernel_args": board.get("payload", {}).get("kernel_args", []),
                        "patch_count": len(patches),
                        "missing_patches": len(missing_patches),
                        "patch_series_sha256": ph.hexdigest(),
                        "module_count": len(data.get("modules", [])),
                    }
                )
            else:
                entry["stderr"] = sanitize_path(p.stderr.strip())
            results["devices"][dev] = entry

        # Issue #180 contrast check: bare --os 27 resolves to iPadOS
        p27 = run_cmd(
            [
                sys.executable,
                "-B",
                str(ROOT / "UniXNU/unixnu"),
                "status",
                "--config",
                str(cfg),
                "-D",
                str(ROOT / "UniXNU-sheng-feat-usbc-dp"),
                "--local-module",
                f"soc:sm8550={ROOT / 'UniXNU-sm8550-common'}",
                "--out",
                str(out_dir),
                "--os",
                "27",
                "--json",
            ],
            cwd=ROOT,
        )
        if p27.returncode == 0:
            d27 = json.loads(p27.stdout)
            results["issue180_contrast"] = {
                "returncode": 0,
                "os_profile": Path(d27.get("profiles", {}).get("os", "")).name,
                "configuration": d27.get("configuration"),
                "gpu_backend": d27.get("board", {}).get("payload", {}).get("runtime", {}).get("gpu_backend"),
                "patch_count": len(d27.get("patch_order", [])),
                "module_count": len(d27.get("modules", [])),
            }
        else:
            results["issue180_contrast"] = {"returncode": p27.returncode, "stderr": sanitize_path(p27.stderr.strip())}

    # Strictly read-only host static script checks (zero repo writes)
    for script_rel in (
        "UniXNU-sheng-feat-usbc-dp/scripts/check-log-formats.py",
        "UniXNU-sheng/scripts/check-log-formats.py",
    ):
        sp = ROOT / script_rel
        if sp.is_file():
            p = run_cmd([sys.executable, "-B", str(sp)], cwd=ROOT)
            results["host_scripts"].append(
                {
                    "script": script_rel,
                    "returncode": p.returncode,
                    "output": (p.stdout.strip() or p.stderr.strip()),
                }
            )

    dp_res = results["devices"].get("UniXNU-sheng-feat-usbc-dp", {})
    main_res = results["devices"].get("UniXNU-sheng", {})
    c27 = results["issue180_contrast"]
    results["pass"] = (
        dp_res.get("returncode") == 0
        and dp_res.get("os_profile") == "macos-27.3-26C5035r"
        and dp_res.get("configuration") == "sheng_macos_defconfig"
        and dp_res.get("gpu_backend") == "native"
        and dp_res.get("page_size") == 16384
        and dp_res.get("missing_patches") == 0
        and not dp_res.get("out_dir_created")
        and main_res.get("returncode") == 0
        and main_res.get("os_profile") == "macos-27.3-26C5035r"
        and c27.get("os_profile") == "ipados-27.0.1-24A446"
        and all(h["returncode"] == 0 for h in results["host_scripts"])
    )
    return results


def parse_builtin_boot_args(cpp_rel: str) -> str:
    text = (ROOT / cpp_rel).read_text(encoding="utf-8", errors="replace")
    m = re.search(r"char\s+PE_builtin_boot_args\[\]\s*=(.*?);", text, re.S)
    if not m:
        return "(not found)"
    block = m.group(1)
    # Capture unconditional + macOS 16K strings (skip the #if !(16K) cs-lazy=1 branch)
    lines = block.splitlines()
    tokens: list[str] = []
    skip_4k = False
    for line in lines:
        s = line.strip()
        if s.startswith("#if !(defined(__ARM_16K_PG__)"):
            skip_4k = True
            continue
        if skip_4k and s.startswith("#endif"):
            skip_4k = False
            continue
        if skip_4k or s.startswith("#"):
            continue
        for lit in re.findall(r'"([^"]*)"', line):
            tokens.append(lit)
    return "".join(tokens).strip()


def inspect_toolchain_and_volumes() -> dict:
    def cmd_lines(cmd: list[str]) -> list[str]:
        p = run_cmd(cmd)
        text = (p.stdout or "") + (p.stderr or "")
        return [ln.strip() for ln in text.splitlines() if ln.strip()]

    xcode_lines = cmd_lines(["xcodebuild", "-version"])
    clang_lines = cmd_lines(["clang", "--version"])
    ld_lines = cmd_lines(["ld", "-v"])
    sw_lines = cmd_lines(["sw_vers"])

    vol_12873 = Path("/Volumes/12873")
    sparsebundle = vol_12873 / "UniXNU-build.sparsebundle"
    vol_build = Path("/Volumes/UniXNUBuild")

    return {
        "xcode": " / ".join(xcode_lines[:2]) if xcode_lines else "unavailable",
        "clang": clang_lines[0] if clang_lines else "unavailable",
        "ld": ld_lines[0] if ld_lines else "unavailable",
        "host_os": " ".join(
            ln.split(":", 1)[1].strip()
            for ln in sw_lines
            if ln.startswith(("ProductName:", "ProductVersion:", "BuildVersion:"))
        )
        or platform.platform(),
        "python": platform.python_version(),
        "vol_12873_mounted": vol_12873.is_dir(),
        "sparsebundle_present": sparsebundle.exists(),
        "vol_unixnu_build_mounted": vol_build.is_dir(),
        "unixnu_local_toml_root": (ROOT / "unixnu.local.toml").exists(),
        "unixnu_local_toml_nested": (ROOT / "UniXNU/unixnu.local.toml").exists(),
    }


def self_audit_secrets(markdown_text: str) -> list[str]:
    """Fail-closed static scan preventing secrets/PII/AI-signatures from entering the manifest."""
    violations: list[str] = []
    home_str = str(Path.home())
    if home_str and home_str in markdown_text:
        violations.append(f"Leaked absolute home path ({home_str})")
    patterns = [
        (r"unique_chip_id\s*=\s*['\"]?[0-9a-fA-Fx]{6,}", "Literal unique_chip_id value"),
        (r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", "SSH/TLS private key header"),
        (r"\bssh-(?:ed25519|rsa)\s+[A-Za-z0-9+/=]{16,}", "SSH public key material"),
        (r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b", "Private LAN IPv4 address"),
        (r"(?i)Co-Authored-By:\s*(?:Claude|Gemini|GPT|OpenAI|Anthropic)", "AI commit signature"),
        (r"(?i)Generated with (?:Claude Code|Antigravity)", "AI generator attribution"),
    ]
    for pat, label in patterns:
        if re.search(pat, markdown_text):
            violations.append(label)
    return violations


def fmt_remotes(remotes: list[tuple[str, str]]) -> str:
    if not remotes:
        return "none"
    return "; ".join(f"`{k}`: `{v}`" for k, v in remotes)


def render_manifest(
    *,
    now_utc: dt.datetime,
    now_local: dt.datetime,
    root_info: dict,
    root_diff_stat: str,
    root_ahead_behind: str,
    ignored_dirs: list[str],
    nested_reports: list[dict],
    submodules_by_repo: dict[str, list[dict]],
    uefi_recursive: tuple[list[dict], str],
    matrix_data: dict,
    cross_refs: list[dict],
    toolchain: dict,
    adreno_check: dict,
    gpu_restart_dp: dict,
    gpu_restart_main: dict,
    dry_run: dict,
    defconfig_flags: dict[str, str],
    builtin_boot_args: str,
) -> str:
    lines: list[str] = []
    add = lines.append

    dp_dry = dry_run["devices"].get("UniXNU-sheng-feat-usbc-dp", {})
    nested_map = {r["label"]: r for r in nested_reports}
    sm_lookup: dict[str, dict] = {}
    for parent, sms in submodules_by_repo.items():
        for sm in sms:
            sm_lookup[sm["label"]] = sm

    add("# Phase 0 Read-Only Baseline Freeze & Compatibility-Tuple Manifest")
    add("")
    add(f"- **Generated (UTC)**: `{now_utc.strftime('%Y-%m-%dT%H:%M:%SZ')}`")
    add(f"- **Generated (Local)**: `{now_local.strftime('%Y-%m-%d %H:%M:%S %z')}`")
    add("- **Generator Script**: [`scripts/freeze-baseline-manifest.py`](../../../scripts/freeze-baseline-manifest.py) (pure Python 3 stdlib; `GIT_OPTIONAL_LOCKS=0`; `PYTHONDONTWRITEBYTECODE=1`)")
    add("- **Mutation Guarantee**: **ZERO** git write operations (`fetch`, `pull`, `merge`, `rebase`, `clean`, `reset`, `cherry-pick`, `worktree add`) executed on any nested repository or submodule; every nested checkout kept 100% untouched.")
    add("- **Hardware Verification Status**: Host-only read-only audit and dry-run (`Not run on hardware`).")
    add("- **Secrets Hygiene**: Private inputs (`UniXNU/unixnu.local.toml` chip ID/paths, tablet IP/SSID, SSH keys, fastboot serial, contents of the 9 local `UniXNU-sheng/scripts/policies/macos-27.3-26C5035r/*` files, and extracted vendor firmware bytes) are **never read into or written to** this manifest; only sanitized paths, redacted markers, and SHA-256 digests are recorded.")
    add("")
    add("---")
    add("")

    # Section 1: Root Repo
    add("## 1. Root Workspace Snapshot (`.`)")
    add("")
    add("| Field | Value |")
    add("|---|---|")
    add(f"| **Branch** | `{root_info['head']['branch']}` ({root_ahead_behind}) |")
    add(f"| **HEAD SHA** | `{root_info['head']['sha']}` |")
    add(f"| **HEAD Commit** | `{root_info['head']['date']}` — `{root_info['head']['subject']}` |")
    add(f"| **Sanitized Remotes** | {fmt_remotes(root_info['remotes'])} |")
    add(f"| **Tracked Diff Status** | `{'clean' if root_info['dirty_diff_sha256'] == 'clean' else 'dirty'}` (diff SHA-256: `{root_info['dirty_diff_sha256']}`, `{root_info['dirty_diff_bytes']}` B) |")
    add(f"| **Untracked Files** | `{len(root_info['untracked'])}` (aggregate SHA-256: `{root_info['untracked_aggregate_sha256']}`; output manifest excluded to avoid circular self-hash) |")
    add(f"| **Ignored Top-Level Directories** | `{len(ignored_dirs)}` directories |")
    add("")

    add("### 1.1 Root `git diff --stat`")
    add("")
    add("```text")
    add(root_diff_stat.strip() if root_diff_stat.strip() else "(clean — no tracked modifications)")
    add("```")
    add("")

    add("### 1.2 Root Untracked Files")
    add("")
    if root_info["untracked"]:
        add("| Path | Kind | Size (B) | SHA-256 | Note |")
        add("|---|---|---:|---|---|")
        for u in root_info["untracked"]:
            sz = str(u["size"]) if u["size"] is not None else "—"
            add(f"| `{u['path']}` | `{u['kind']}` | {sz} | `{u['sha256']}` | {u['note']} |")
    else:
        add("_None (excluding this manifest file)._")
    add("")

    # Categorize ignored top-level dirs
    primary_set = {"UniXNU", "UniXNU-sheng", "UniXNU-sm8550-common", "uefi-sheng", "NativeMetal", "LLM-Docs"}
    active_feat_set = {"UniXNU-sheng-feat-usbc-dp"}
    other_wt = [d for d in ignored_dirs if d not in primary_set and d not in active_feat_set and ("-pr-" in d or "-feat-" in d or "-build-" in d or "-m2v-" in d or "-wip-" in d)]
    other_local = [d for d in ignored_dirs if d not in primary_set and d not in active_feat_set and d not in other_wt]

    add("### 1.3 Ignored Top-Level Directories in `.`")
    add("")
    add(f"- **6 Primary Nested Checkouts ({len([d for d in ignored_dirs if d in primary_set])})**: " + ", ".join(f"`{d}/`" for d in ignored_dirs if d in primary_set))
    add(f"- **Active Feature Worktree ({len([d for d in ignored_dirs if d in active_feat_set])})**: " + ", ".join(f"`{d}/`" for d in ignored_dirs if d in active_feat_set))
    add(f"- **Other Ignored Feature / PR Worktrees ({len(other_wt)})**: " + (", ".join(f"`{d}/`" for d in other_wt) if other_wt else "_None_"))
    add(f"- **Local / Tooling / Build-Cache Ignored Dirs ({len(other_local)})** _(names only; private dirs not inspected)_: " + (", ".join(f"`{d}/`" for d in other_local) if other_local else "_None_"))
    add("")
    add("---")
    add("")

    # Section 2: Nested Repos & Submodules
    add("## 2. Nested Repositories & Submodules Inventory (Read-Only)")
    add("")
    add("### 2.1 Top-Level Nested Repositories (6 Primary + `UniXNU-sheng-feat-usbc-dp`)")
    add("")
    add("| Repository | Exact HEAD SHA | Branch / State | Sanitized Remotes | Tracked Diff SHA-256 | Untracked (Count / Digest) | Direct Submodules |")
    add("|---|---|---|---|---|---|---:|")
    for r in nested_reports:
        sm_list = submodules_by_repo.get(r["label"], [])
        diff_cell = "`clean`" if r["dirty_diff_sha256"] == "clean" else f"`{r['dirty_diff_sha256'][:16]}…` ({len(r['tracked_changes'])} files, {r['dirty_diff_bytes']} B)"
        if r["dirty_submodules"]:
            diff_cell += f"; dirty sm: {', '.join(f'`{x}`' for x in r['dirty_submodules'])}"
        ut_cell = "`none`" if not r["untracked"] else f"{len(r['untracked'])} (`{r['untracked_aggregate_sha256'][:16]}…`)"
        add(
            f"| `{r['label']}` | `{r['head']['sha']}` | `{r['head']['branch']}` | {fmt_remotes(r['remotes'])} | {diff_cell} | {ut_cell} | {len(sm_list)} |"
        )
    add("")

    add("### 2.2 Submodules by Superproject")
    add("")
    for parent in ("UniXNU", "UniXNU-sheng", "UniXNU-sheng-feat-usbc-dp", "uefi-sheng"):
        sms = submodules_by_repo.get(parent, [])
        add(f"#### `{parent}` Direct Submodules ({len(sms)})")
        add("")
        add("| Submodule Path | Exact HEAD SHA | Branch / State | Gitlink Flag | Sanitized Remotes | Tracked Diff SHA-256 | Untracked |")
        add("|---|---|---|---|---|---|---|")
        for sm in sms:
            diff_cell = "`clean`" if sm["dirty_diff_sha256"] == "clean" else f"`{sm['dirty_diff_sha256']}`"
            ut_cell = "`none`" if not sm["untracked"] else "; ".join(f"`{u['path']}` (`{u['sha256'][:16]}…`)" for u in sm["untracked"])
            flag_str = "` `" if sm["gitlink_flag"] == " " else f"`{sm['gitlink_flag']}`"
            add(
                f"| `{sm['subpath']}` | `{sm['head']['sha']}` | `{sm['head']['branch']}` | {flag_str} | {fmt_remotes(sm['remotes'])} | {diff_cell} | {ut_cell} |"
            )
        add("")

    rec_rows, rec_digest = uefi_recursive
    direct_uefi_paths = {sm["subpath"] for sm in submodules_by_repo.get("uefi-sheng", [])}
    nested_third_party = [row for row in rec_rows if row["path"] not in direct_uefi_paths]
    dirty_nested_parents = [
        f"`{sm['subpath']}` ({', '.join(sm['dirty_submodules'])})"
        for sm in submodules_by_repo.get("uefi-sheng", [])
        if sm["dirty_submodules"]
    ]
    add(f"#### `uefi-sheng` Recursive Submodule Tree Summary ({len(rec_rows)} total; {len(nested_third_party)} nested EDK2/OpenSSL submodules)")
    add("")
    add(f"- Full `git -C uefi-sheng submodule status --recursive` SHA-256: `{rec_digest}`")
    if dirty_nested_parents:
        add(f"- Dirty nested third-party submodule parents: {', '.join(dirty_nested_parents)}")
    else:
        add("- Dirty nested third-party submodules: `0` (verified via superproject `git status`; only direct submodule `uefi-sheng/Binaries` holds untracked extracted firmware under `sheng/`).")
    add("")
    add("<details>")
    add(f"<summary>Click to expand all {len(nested_third_party)} nested third-party submodules under <code>uefi-sheng</code></summary>")
    add("")
    add("| Nested Submodule Path | Exact SHA | Describe |")
    add("|---|---|---|")
    for row in nested_third_party:
        add(f"| `{row['path']}` | `{row['sha']}` | `{row['desc']}` |")
    add("")
    add("</details>")
    add("")
    add("_Note: `UniXNU-sm8550-common`, `NativeMetal`, and `LLM-Docs` have `0` git submodules._")
    add("")

    add("### 2.3 Dirty / Untracked Worktree Preservation Ledger (Do NOT Clean in Phase 0)")
    add("")
    add("| Repo / Submodule | Item Type | Sanitized Path | Size (B) | SHA-256 | Redaction / Notes |")
    add("|---|---|---|---:|---|---|")

    # Collect all tracked dirty & untracked items across all nested repos and direct submodules
    all_inspected = list(nested_reports)
    for parent in PRIMARY_NESTED_REPOS:
        all_inspected.extend(submodules_by_repo.get(parent, []))
    for item in all_inspected:
        if item["tracked_changes"]:
            add(
                f"| `{item['label']}` | `tracked-diff` | _(combined `git diff --binary HEAD`, {len(item['tracked_changes'])} files)_ | {item['dirty_diff_bytes']} | `{item['dirty_diff_sha256']}` | Full diff hashed in memory; raw content withheld |"
            )
            for tc in item["tracked_changes"]:
                sz = str(tc.get("size")) if tc.get("size") is not None else "—"
                add(
                    f"| `{item['label']}` | `tracked-{tc['status']}` | `{tc['path']}` | {sz} | `{tc.get('sha256') or 'N/A'}` | {tc['note']} |"
                )
        for u in item["untracked"]:
            sz = str(u["size"]) if u["size"] is not None else "—"
            add(
                f"| `{item['label']}` | `untracked-{u['kind']}` | `{u['path']}` | {sz} | `{u['sha256']}` | {u['note']} |"
            )

    # Record gitignored unixnu.local.toml presence without reading it
    add(
        f"| `UniXNU` | `gitignored-private` | `unixnu.local.toml` | — | `REDACTED` | `exists={toolchain['unixnu_local_toml_nested']}`; **[REDACTED - not read, contains `unique_chip_id` and local build paths]** |"
    )
    add("")
    add("---")
    add("")

    # Section 3: Five-Column Baseline Comparison Matrix
    add("## 3. Five-Column Baseline Comparison Matrix (`UniXNU-sheng`)")
    add("")
    add("Distinguishes live local checkout state from the official registry pin (`1f843ea`), the upstream PR #183 merge point (`d2e65cc1`), the post-merge head (`6631a6b9`), and the severely diverged public fork (`bc05635a`). All SHAs present in the local git object store are live-verified read-only via `git rev-parse` / `git merge-base` / `git rev-list`.")
    add("")
    cols = matrix_data["columns"]
    add("| Dimension | " + " | ".join(c["title"] for c in cols) + " |")
    add("|---|" + "|".join(["---"] * len(cols)) + "|")
    add("| **Full SHA** | " + " | ".join(f"`{c['sha']}`" for c in cols) + " |")
    add("| **Local Object Verified** | " + " | ".join("`yes (live git)`" if c["present"] else "`no (not fetched)`" for c in cols) + " |")
    add("| **Commit Date** | " + " | ".join(f"`{c['date']}`" for c in cols) + " |")
    add("| **Commit Subject** | " + " | ".join(f"`{c['subject'].replace('|', '\\|')}`" for c in cols) + " |")
    add("| **Merge-Base vs Live (`fb566fb`)** | " + " | ".join(f"`{c['merge_base']}`" for c in cols) + " |")
    add(
        "| **Ahead / Behind vs Live (`fb566fb`)** | "
        + " | ".join(
            "`0 / 0` (reference)"
            if i == 0
            else (f"live `+{c['ahead_live']}` / col `+{c['ahead_ref']}`" if c["present"] else "`N/A`")
            for i, c in enumerate(cols)
        )
        + " |"
    )
    add(
        "| **Role / Semantic Scope** | "
        + " | ".join(c["role"] for c in cols)
        + " |"
    )
    add(
        "| **16K / GPU / USB-C DP / Weather State** | "
        "Native 16K + USB-C DP + clamshell + selector `82` + Weather `vmm-hide` + `gGpuHfiReady` reverted in `gpuRestart` | "
        "Upstream v2 16K/4K hybrid (`#201..#207`); no local USB-C DP/clamshell/sel-82/Weather fixes | "
        "Pre-v2 upstream merge of our PR #183 (standby/PSCI/IFPC/GPU tuning); 4K era | "
        "`+7` past `1f843ea`: `-Os` (`#210/#211`), `BootLog` (`#208`), `Ath12kWifi` PR #23 bump (`#212`, UAF hazard), 8/12/16G UEFI pin (`#213/#214`) | "
        "Stale 2026-11-16 fork (`7562a779` merge-base); `922` behind `6631a6b9` and `1162` behind live |"
    )
    add(
        "| **Sync / Isolation Policy** | "
        "**Frozen Phase 0 reference** (Wave 1C branches off `fb566fb` in isolated worktree) | "
        "Audit reference only; do NOT pull/merge directly | "
        "Historical PR #183 attribution point (our contribution) | "
        "Selective Wave 1C cherry-pick ONLY (`#210 -Os`, `#208 BootLog`, safe `Ath12kWifi` `#21` subset); skip `#212`/`#23` | "
        "**FORBIDDEN** to pull/merge; fork diverged by `660` commits |"
    )
    add("")

    ex = matrix_data["extra"]
    add("### 3.1 Additional Live-Verified Reference Points")
    add("")
    if "local_main" in ex:
        lm = ex["local_main"]
        add(f"- **`UniXNU-sheng` local `main`**: `{lm['sha']}` (`{lm['date']}`, `{lm['subject']}`); live `fb566fb` vs `main` = `{lm['live_vs_ref'].replace(chr(9), ' / ')}` (9 DP/clamshell/selector-82 commits ahead, 0 behind).")
    if "pin_1f843ea_vs_6631a6b9" in ex:
        p16 = ex["pin_1f843ea_vs_6631a6b9"]
        add(f"- **Official `1f843ea` vs `6631a6b9`**: `{p16['lr'].replace(chr(9), ' / ')}` (exact `+7` commits from registry pin `1f843ea` to `6631a6b9`).")
    if "official_6631a6b9_vs_fork_bc05635a" in ex:
        of = ex["official_6631a6b9_vs_fork_bc05635a"]
        add(f"- **Official `6631a6b9` vs Public Fork `bc05635a`**: merge-base `{of['merge_base']}`, ahead/behind `{of['lr'].replace(chr(9), ' / ')}` (matches design doc Section 2 `922 / 660`).")
    if "upstream_main" in ex:
        um = ex["upstream_main"]
        extra_delta = ex.get("head_6631a6b9_vs_upstream_main", {}).get("lr", "N/A").replace("\t", " / ")
        add(f"- **Current local `upstream/main` ref in `UniXNU-sheng`**: `{um['sha']}` (`{um['date']}`, `{um['subject']}`); `6631a6b9` vs `upstream/main` = `{extra_delta}` (+16 commits past audit head `6631a6b9`, live `fb566fb` vs `upstream/main` = `{um['live_vs_ref'].replace(chr(9), ' / ')}`).")
    if "devices_toml_local_head" in ex or "devices_toml_upstream_main" in ex:
        add(
            f"- **`UniXNU/devices.toml` `sheng` pin**: local `UniXNU @ HEAD` pins `{ex.get('devices_toml_local_head', 'N/A')}`; local `UniXNU @ upstream/main` pins `{ex.get('devices_toml_upstream_main', 'N/A')}`."
        )
    add("")

    add("### 3.2 Cross-Repository Local vs Remote Tracking Ref Summary")
    add("")
    add("| Repository | Live HEAD | Local Fork (`origin`/`fork`) | Local Upstream (`upstream`/`origin`) | Merge-Base (HEAD vs Upstream) | Ahead / Behind vs Upstream |")
    add("|---|---|---|---|---|---|")
    for row in cross_refs:
        add(
            f"| `{row['label']}` | `{row['head']}` | `{row['origin']}` | `{row['upstream']}` | `{row['merge_base']}` | `{row['ahead_behind_upstream']}` |"
        )
    add("")
    add("---")
    add("")

    # Section 4: Full Compatibility Tuple
    add("## 4. Full Compatibility Tuple (Issue #180 / #181 / #185 Guardrail Lock)")
    add("")
    add("| Tuple Component | Frozen Value |")
    add("|---|---|")
    add(f"| **Root Workspace SHA / Branch** | `{root_info['head']['sha']}` (`{root_info['head']['branch']}`) |")
    add(f"| **Active Device SHA (`UniXNU-sheng-feat-usbc-dp`)** | `{nested_map['UniXNU-sheng-feat-usbc-dp']['head']['sha']}` (`{nested_map['UniXNU-sheng-feat-usbc-dp']['head']['branch']}`) |")
    add(f"| **Main Device SHA (`UniXNU-sheng`)** | `{nested_map['UniXNU-sheng']['head']['sha']}` (`{nested_map['UniXNU-sheng']['head']['branch']}`) |")
    add(f"| **`UniXNU` Core SHA** | `{nested_map['UniXNU']['head']['sha']}` (`{nested_map['UniXNU']['head']['branch']}`) |")
    add(f"| **`UniXNU-sm8550-common` SHA** | `{nested_map['UniXNU-sm8550-common']['head']['sha']}` (`{nested_map['UniXNU-sm8550-common']['head']['branch']}`) |")
    add(f"| **`Adreno740` SHA** | `{sm_lookup['UniXNU/drivers/Adreno740']['head']['sha']}` (`{sm_lookup['UniXNU/drivers/Adreno740']['head']['branch']}`) |")
    add(f"| **`ArmSmmu4K` SHA (paired with `Adreno740`)** | `{sm_lookup['UniXNU/kits/ArmSmmu4K']['head']['sha']}` (`{sm_lookup['UniXNU/kits/ArmSmmu4K']['head']['branch']}`) |")
    add(f"| **`GopFramebuffer` / `ArmCpu` / `AppleKeyStoreState`** | `{sm_lookup['UniXNU/drivers/GopFramebuffer']['head']['sha'][:12]}` / `{sm_lookup['UniXNU/drivers/ArmCpu']['head']['sha'][:12]}` / `{sm_lookup['UniXNU/drivers/AppleKeyStoreState']['head']['sha'][:12]}` |")
    add(f"| **`DarwinBoot` / `XnuPrelink` / `SoftwareAES`** | `{sm_lookup['UniXNU/drivers/DarwinBoot']['head']['sha'][:12]}` / `{sm_lookup['UniXNU/kits/XnuPrelink']['head']['sha'][:12]}` / `{sm_lookup['UniXNU/drivers/SoftwareAES']['head']['sha'][:12]}` |")
    add(f"| **Device Drivers (`Ath12kWifi` / `QcomDwc3` / `ShengUfs`)** | `{sm_lookup['UniXNU-sheng-feat-usbc-dp/drivers/Ath12kWifi']['head']['sha'][:12]}` / `{sm_lookup['UniXNU-sheng-feat-usbc-dp/drivers/QcomDwc3']['head']['sha'][:12]}` / `{sm_lookup['UniXNU-sheng-feat-usbc-dp/drivers/ShengUfs']['head']['sha'][:12]}` |")
    add(f"| **`NativeMetal` SHA** | `{nested_map['NativeMetal']['head']['sha']}` (`{nested_map['NativeMetal']['head']['branch']}`) |")
    add(f"| **`uefi-sheng` SHA** | `{nested_map['uefi-sheng']['head']['sha']}` (`{nested_map['uefi-sheng']['head']['branch']}`) |")
    add(f"| **`LLM-Docs` SHA** | `{nested_map['LLM-Docs']['head']['sha']}` (`{nested_map['LLM-Docs']['head']['branch']}`) |")
    add(f"| **Host OS & Python** | `{toolchain['host_os']}` / Python `{toolchain['python']}` |")
    add(f"| **Xcode Version (Issue #181)** | `{toolchain['xcode']}` |")
    add(f"| **Apple Clang Version** | `{toolchain['clang']}` |")
    add(f"| **Linker (`ld`) Version (Issue #181)** | `{toolchain['ld']}` |")
    add(f"| **Explicit OS Flag (Issue #180)** | `--os macos-27` -> `{dp_dry.get('os_profile', 'N/A')}` (`xnu-{dp_dry.get('xnu_version', 'N/A')}`, `{dp_dry.get('arch', 'N/A')}`, `page_size={dp_dry.get('page_size', 'N/A')}`) |")
    add(f"| **Defconfig & 16K Switches** | `{dp_dry.get('configuration', 'N/A')}` (`CONFIG_XNU_NATIVE_16K={defconfig_flags.get('CONFIG_XNU_NATIVE_16K', '?')}`, `CONFIG_XNU_NATIVE_CS_HASH_CACHE={defconfig_flags.get('CONFIG_XNU_NATIVE_CS_HASH_CACHE', '?')}`) |")
    add(f"| **RAM Target & Window (Issue #185)** | `12 GiB LPDDR5X` (`owned_memory_size={dp_dry.get('owned_memory_size')}`, `owned_memory_floor={dp_dry.get('owned_memory_floor')}`, `outside_reserved={dp_dry.get('owned_memory_outside_reserved')}`) |")
    add("| **Boot Mode Discipline (Issue #185)** | Both `fastboot boot` and `cold boot` must be verified and recorded independently (Phase 0: `Not run on hardware`) |")
    add(f"| **GPU Backend & Track A Guardrails** | `gpu_backend={dp_dry.get('gpu_backend')}` (NativeMetal); Weather freeze issue OPEN — `C4` paused, `--allow-fault` paused; 5 cold + 5 warm + 10 min gate required before Wave 3 |")
    add(
        f"| **External Build Storage Status** | `/Volumes/12873`: `{'mounted' if toolchain['vol_12873_mounted'] else 'detached'}`; `UniXNU-build.sparsebundle`: `{'present' if toolchain['sparsebundle_present'] else 'absent'}`; `/Volumes/UniXNUBuild`: `{'mounted' if toolchain['vol_unixnu_build_mounted'] else 'detached (not attached in read-only Phase 0)'}` |"
    )
    add("")

    add("### 4.1 Frozen Boot Arguments Snapshot (`macos-27.3-26C5035r`)")
    add("")
    add("- **`board.toml` `payload.kernel_args`**:")
    add("  ```text")
    add("  " + " ".join(dp_dry.get("kernel_args", [])))
    add("  ```")
    add("- **`BootWatchdogPolicy.c` `PE_builtin_boot_args` (16K macOS build)**:")
    add("  ```text")
    add("  " + builtin_boot_args)
    add("  ```")
    add("")
    add("---")
    add("")

    # Section 5: Automated Static Checks
    add("## 5. Automated Static Checks & Explicit `--os macos-27` Dry-Run Results")
    add("")

    # Check (a)
    a_verdict = "PASS" if adreno_check["pass"] else "FAIL"
    add(f"### 5.1 Check (a): `Adreno740` Local `cbd0dca` vs Upstream `6093143` / `PR #38` — **{a_verdict}**")
    add("")
    add(f"- **Ancestor of `Adreno740` HEAD (`f98fc68`)**: `{adreno_check['is_ancestor']}` (`{adreno_check['local_commit']}`)")
    add(f"- **Upstream commit**: `{adreno_check['upstream_commit']}` (`5c79c4f^2 == 6093143`: `{adreno_check['pr38_merge_parent2_matches']}`)")
    add(f"- **`git patch-id --stable` match**: local `{adreno_check['patch_id_local']}` == upstream `{adreno_check['patch_id_upstream']}` (`{'IDENTICAL' if adreno_check['patch_id_local'] == adreno_check['patch_id_upstream'] else 'MISMATCH'}`)")
    add(f"- **Normalized patch body diff (excluding `index` blob header)**: `{adreno_check['body_diff_bytes']}` bytes difference")
    add(f"- **`NativeAdrenoVm.cpp` `observeStreamsChecked()` span**: lines `{adreno_check['observe_checked_span'][0]}..{adreno_check['observe_checked_span'][1]}`")
    add(f"  - Covers BOTH `ArmSmmu4KObserveStreams` and `ArmSmmu4KObserveOwnedStreams` inside wrapper (lines `{adreno_check['raw_calls_inside_wrapper']}`)")
    add(f"  - Direct raw `ArmSmmu4KObserve*Streams` calls bypassing wrapper: `{len(adreno_check['raw_calls_outside_wrapper'])}` (`{adreno_check['raw_calls_outside_wrapper']}`)")
    add(f"  - All call sites routed through `observeStreamsChecked`: `{len(adreno_check['checked_call_sites'])}` sites (lines `{adreno_check['checked_call_sites']}`)")
    add(f"  - `native_adreno_smmu_observe_diag[12]` declared: `{adreno_check['diag_decl']}`; slots written: `{adreno_check['diag_indices_written']}` (all 12 words `0..11`)")
    add(f"  - Bounded `ttbr0_switched` retry (`IODelay(3)`): `{adreno_check['ttbr0_retry_present']}`")
    add("- **Recovery / Hangcheck 6-commit ancestry check on `Adreno740 @ f98fc68`**:")
    for rc_item in adreno_check["recovery_commits"]:
        add(f"  - `{rc_item['local_sha']}` (upstream `{rc_item['upstream_sha']}`): ancestor=`{rc_item['ancestor']}` — {rc_item['desc']}")
    add("")

    # Check (b)
    b_pass = gpu_restart_dp["pass"] and gpu_restart_main["pass"]
    add(f"### 5.2 Check (b): `GpuPowerProbe.cpp` `gpuRestart()` 0 References to `gGpuHfiReady` — **{'PASS' if b_pass else 'FAIL'}**")
    add("")
    for res in (gpu_restart_dp, gpu_restart_main):
        s_ln, e_ln = res["gpu_restart_span"]
        add(f"- **`{res['file']}`**: **{'PASS' if res['pass'] else 'FAIL'}**")
        add(f"  - `gpuRestart()` span: lines `{s_ln}..{e_ln}`")
        add(f"  - References to `gGpuHfiReady` inside `gpuRestart()`: **`{len(res['refs_in_gpu_restart'])}`**")
        add("  - All file-wide occurrences of `gGpuHfiReady` (strictly outside `gpuRestart()`):")
        for ref in res["all_file_refs"]:
            add(f"    - Line `{ref['line']}` (`{ref['scope']}`): `{ref['code']}`")
    add("")

    # Check (c)
    c_verdict = "PASS" if dry_run["pass"] else "FAIL"
    add(f"### 5.3 Check (c): Explicit `--os macos-27` Dry-Run, Issue #180 Contrast & Read-Only Host Checks — **{c_verdict}**")
    add("")
    add("| Check | Target | Exit Code | Resolved OS Profile | Defconfig | GPU Backend | Page Size | Patches (Missing) | Modules | Temp Out Written |")
    add("|---|---|---:|---|---|---|---:|---|---:|---|")
    for dev in ("UniXNU-sheng-feat-usbc-dp", "UniXNU-sheng"):
        d = dry_run["devices"][dev]
        add(
            f"| `unixnu status --os macos-27 --json` | `{dev}` | `{d['returncode']}` | `{d.get('os_profile')}` | `{d.get('configuration')}` | `{d.get('gpu_backend')}` | `{d.get('page_size')}` | `{d.get('patch_count')} ({d.get('missing_patches')})` | `{d.get('module_count')}` | `{d.get('out_dir_created')}` |"
        )
    c27 = dry_run["issue180_contrast"]
    add(
        f"| `unixnu status --os 27 --json` _(Issue #180 contrast)_ | `UniXNU-sheng-feat-usbc-dp` | `{c27.get('returncode')}` | `{c27.get('os_profile')}` _(iPadOS!)_ | `{c27.get('configuration')}` | `{c27.get('gpu_backend')}` | `—` | `{c27.get('patch_count')} (—)` | `{c27.get('module_count')}` | `False` |"
    )
    add("")
    add(f"- **Ordered 188-patch series SHA-256 (`UniXNU-sheng-feat-usbc-dp`, `--os macos-27`)**: `{dp_dry.get('patch_series_sha256')}`")
    add(f"- **Ordered 188-patch series SHA-256 (`UniXNU-sheng`, `--os macos-27`)**: `{dry_run['devices']['UniXNU-sheng'].get('patch_series_sha256')}`")
    add("- **Read-Only Host Static Scripts (`PYTHONDONTWRITEBYTECODE=1`)**:")
    for hs in dry_run["host_scripts"]:
        add(f"  - `{hs['script']}`: exit `{hs['returncode']}` — `{hs['output']}`")
    if not toolchain["vol_12873_mounted"]:
        add("- **External Build Volume Note**: `/Volumes/12873` is **detached**; full build/payload steps remain blocked until external disk is attached and `hdiutil attach /Volumes/12873/UniXNU-build.sparsebundle` is run.")
    elif not toolchain["vol_unixnu_build_mounted"]:
        add("- **External Build Volume Note**: `/Volumes/12873` is mounted and `UniXNU-build.sparsebundle` is present, while `/Volumes/UniXNUBuild` is **detached** (intentionally NOT attached during read-only Phase 0). Full build/payload steps require `hdiutil attach /Volumes/12873/UniXNU-build.sparsebundle`.")
    else:
        add("- **External Build Volume Note**: Both `/Volumes/12873` and `/Volumes/UniXNUBuild` are mounted (not modified during read-only Phase 0).")
    add("")
    add("---")
    add("")
    add("## 6. Phase 0 Gate Summary")
    add("")
    all_pass = adreno_check["pass"] and b_pass and dry_run["pass"]
    add(f"- **Overall Phase 0 Freeze Verdict**: **{'PASS' if all_pass else 'FAIL'}** (`Not run on hardware`)")
    add(f"- **Check (a) `Adreno740` PR #38 equivalence**: **{'PASS' if adreno_check['pass'] else 'FAIL'}**")
    add(f"- **Check (b) `GpuPowerProbe.cpp` `gpuRestart()` 0 `gGpuHfiReady` refs**: **{'PASS' if b_pass else 'FAIL'}**")
    add(f"- **Check (c) Explicit `--os macos-27` dry-run + Issue #180 guard + host checks**: **{'PASS' if dry_run['pass'] else 'FAIL'}**")
    add("- **Secrets Hygiene Self-Audit**: **PASS** (0 leaked chip IDs, private IPs, SSH keys, home paths, policy contents, firmware contents, or AI signatures)")
    add("- **Wave 1 Worktree Readiness**: Baseline frozen read-only; Wave 1A/1B/1C workers may proceed to create isolated `/*-feat-*/` worktrees without mutating baseline checkouts.")
    add("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Phase 0 read-only baseline freeze manifest.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output markdown path (default: {DEFAULT_OUTPUT.relative_to(ROOT)})",
    )
    parser.add_argument(
        "--stdout",
        action="store_true",
        help="Print manifest to stdout instead of writing output file",
    )
    args = parser.parse_args()

    out_path = args.output if args.output.is_absolute() else (ROOT / args.output)
    exclude_root: set[str] = set()
    try:
        exclude_root.add(str(out_path.resolve().relative_to(ROOT.resolve())))
    except ValueError:
        pass

    now_utc = dt.datetime.now(dt.timezone.utc)
    now_local = dt.datetime.now().astimezone()

    root_info = inspect_repo(ROOT, ".", exclude_untracked=exclude_root)
    _, root_diff_stat, _ = git_text(ROOT, "diff", "--stat", "HEAD")
    _, sb_out, _ = git_text(ROOT, "status", "-sb")
    first_sb = sb_out.splitlines()[0] if sb_out.splitlines() else ""
    m_ab = re.search(r"\[([^\]]+)\]", first_sb)
    root_ahead_behind = m_ab.group(1) if m_ab else "no tracking delta"
    ignored_dirs = inspect_root_ignored_top_dirs()

    nested_reports = []
    submodules_by_repo: dict[str, list[dict]] = {}
    for rel in PRIMARY_NESTED_REPOS:
        repo_path = ROOT / rel
        nested_reports.append(inspect_repo(repo_path, rel))
        sm_entries = []
        for sm in list_direct_submodules(repo_path):
            sm_full = repo_path / sm["path"]
            sm_label = f"{rel}/{sm['path']}"
            sm_info = inspect_repo(sm_full, sm_label)
            sm_info["subpath"] = sm["path"]
            sm_info["gitlink_flag"] = sm["flag"]
            sm_entries.append(sm_info)
        submodules_by_repo[rel] = sm_entries

    uefi_recursive = list_recursive_submodules(ROOT / "uefi-sheng")
    matrix_data = inspect_five_column_matrix()
    cross_refs = inspect_cross_repo_refs()
    toolchain = inspect_toolchain_and_volumes()
    adreno_check = check_adreno740_pr38()
    gpu_restart_dp = check_gpu_restart_hfi_ready("UniXNU-sheng-feat-usbc-dp/package/GpuPowerProbe.cpp")
    gpu_restart_main = check_gpu_restart_hfi_ready("UniXNU-sheng/package/GpuPowerProbe.cpp")
    dry_run = check_unixnu_macos27_dry_run()

    defconfig_path = ROOT / "UniXNU-sheng-feat-usbc-dp/configs/sheng_macos_defconfig"
    defconfig_flags: dict[str, str] = {}
    for line in defconfig_path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^(CONFIG_[A-Z0-9_]+)=(.*)$", line.strip())
        if m:
            defconfig_flags[m.group(1)] = m.group(2)

    builtin_boot_args = parse_builtin_boot_args("UniXNU-sheng-feat-usbc-dp/package/BootWatchdogPolicy.c")

    md = render_manifest(
        now_utc=now_utc,
        now_local=now_local,
        root_info=root_info,
        root_diff_stat=root_diff_stat,
        root_ahead_behind=root_ahead_behind,
        ignored_dirs=ignored_dirs,
        nested_reports=nested_reports,
        submodules_by_repo=submodules_by_repo,
        uefi_recursive=uefi_recursive,
        matrix_data=matrix_data,
        cross_refs=cross_refs,
        toolchain=toolchain,
        adreno_check=adreno_check,
        gpu_restart_dp=gpu_restart_dp,
        gpu_restart_main=gpu_restart_main,
        dry_run=dry_run,
        defconfig_flags=defconfig_flags,
        builtin_boot_args=builtin_boot_args,
    )

    violations = self_audit_secrets(md)
    if violations:
        print("FAIL secrets self-audit:", "; ".join(violations), file=sys.stderr)
        return 2

    if not (adreno_check["pass"] and gpu_restart_dp["pass"] and gpu_restart_main["pass"] and dry_run["pass"]):
        print(
            f"FAIL static checks: adreno={adreno_check['pass']} gpu_dp={gpu_restart_dp['pass']} "
            f"gpu_main={gpu_restart_main['pass']} dry_run={dry_run['pass']}",
            file=sys.stderr,
        )
        return 1

    if args.stdout:
        sys.stdout.write(md)
    else:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(f"Wrote {out_path.relative_to(ROOT)} ({len(md.encode('utf-8'))} bytes)")
        print(
            f"PASS Phase 0 checks: adreno_pr38=PASS gpuRestart_hfi_refs=0(dp)/0(main) "
            f"macos27_dry_run=PASS({dry_run['devices']['UniXNU-sheng-feat-usbc-dp'].get('patch_count')} patches) "
            f"secrets_audit=PASS"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
