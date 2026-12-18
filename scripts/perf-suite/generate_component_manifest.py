#!/usr/bin/env python3
"""Generate and verify the exact source revisions used by a performance A/B.

The manifest intentionally records commits and working-tree fingerprints rather
than mutable branch names.  Schema v3 checks:
- Every listed component's commit, tracked dirty state/diff SHA-256, and
  non-ignored untracked files (+ content digest) including nested submodules.
- Root workspace reproducibility via `workspace.inputs_sha256` (all tracked
  workspace files excluding the manifest itself), `tracked_diff_sha256`
  (excluding the manifest itself), and non-ignored `untracked_files`.
- Optional `--strict-root-commit` enforcement when pinning an exact root SHA.

This tool uses only the Python standard library and never mutates any git state.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


SCHEMA_VERSION = 3
MANIFEST_RELPATH = "manifest/perf-component-manifest.json"

UNTRACKED_POLICY = {
    "ignored_patterns": ["**/__pycache__/**", "*.pyc", "*.pyo", ".DS_Store"],
    "workspace_inputs_hashed": True,
    "component_untracked_checked": True,
}

DEFAULT_COMPONENTS = (
    ("UniXNU", "XNU / macOS build tree"),
    ("UniXNU/drivers/Adreno740", "Adreno740 GPU driver"),
    ("UniXNU/drivers/AdrenoMetal", "AdrenoMetal compatibility layer"),
    ("UniXNU/drivers/DarwinBoot", "DarwinBoot UEFI loader"),
    ("UniXNU-sheng", "Sheng board and platform layer"),
    ("UniXNU-sheng/drivers/ShengUfs", "Sheng UFS / SMMU storage driver"),
    ("UniXNU-sheng/drivers/QcaBluetooth", "Qualcomm Bluetooth driver and tools"),
    ("UniXNU-sheng/drivers/QcomDwc3", "Qualcomm DWC3 USB controller driver"),
    ("UniXNU-sheng/drivers/Ath12kWifi", "Qualcomm Ath12k Wi-Fi driver"),
    ("UniXNU-sm8550-common", "SM8550 shared definitions"),
    ("NativeMetal", "NativeMetal GPU backend"),
    ("uefi-sheng", "Sheng UEFI firmware"),
    ("LLM-Docs", "Build and integration documentation mirror"),
)


def git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return result.stdout.strip()


def git_bytes(path: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return result.stdout


def is_ignored_untracked(relpath: str) -> bool:
    parts = PurePosixPath(relpath).parts
    if "__pycache__" in parts:
        return True
    name = parts[-1] if parts else relpath
    return name == ".DS_Store" or name.endswith((".pyc", ".pyo"))


def collect_untracked(path: Path) -> tuple[list[str], str | None]:
    raw = git_bytes(path, "ls-files", "--others", "--exclude-standard", "-z")
    files = sorted(
        entry.decode("utf-8", errors="surrogateescape")
        for entry in raw.split(b"\0")
        if entry
    )
    kept = [rel for rel in files if not is_ignored_untracked(rel)]
    if not kept:
        return [], None
    h = hashlib.sha256()
    for rel in kept:
        full = path / rel
        h.update(rel.encode("utf-8", errors="surrogateescape"))
        h.update(b"\0")
        if full.is_symlink():
            h.update(b"L")
            h.update(str(full.readlink()).encode("utf-8", errors="surrogateescape"))
        elif full.is_file():
            h.update(b"F")
            with full.open("rb") as fh:
                while chunk := fh.read(65536):
                    h.update(chunk)
        else:
            h.update(b"X")
        h.update(b"\0")
    return kept, h.hexdigest()


def hash_workspace_inputs(root: Path, exclude_relpaths: set[str]) -> str:
    """Hash all tracked workspace files (live working-tree content) except manifest."""
    raw = git_bytes(root, "ls-files", "-z")
    tracked = sorted(
        entry.decode("utf-8", errors="surrogateescape")
        for entry in raw.split(b"\0")
        if entry
    )
    h = hashlib.sha256()
    for rel in tracked:
        if rel in exclude_relpaths:
            continue
        full = root / rel
        h.update(rel.encode("utf-8", errors="surrogateescape"))
        h.update(b"\0")
        if full.is_symlink():
            h.update(b"L")
            h.update(str(full.readlink()).encode("utf-8", errors="surrogateescape"))
        elif full.is_file():
            h.update(b"F")
            with full.open("rb") as fh:
                while chunk := fh.read(65536):
                    h.update(chunk)
        else:
            h.update(b"D")
        h.update(b"\0")
    return h.hexdigest()


def component_record(root: Path, relative_path: str, description: str) -> dict[str, Any]:
    path = (root / relative_path).resolve()
    if not path.is_dir():
        raise ValueError(f"component path is missing: {relative_path}")
    toplevel = Path(git(path, "rev-parse", "--show-toplevel")).resolve()
    if toplevel != path:
        raise ValueError(f"component {relative_path} is not a git repository root (resolved {toplevel})")
    tracked_diff = git_bytes(path, "diff", "--binary", "HEAD")
    dirty = bool(tracked_diff)
    untracked_files, untracked_sha256 = collect_untracked(path)
    record: dict[str, Any] = {
        "path": relative_path,
        "description": description,
        "repository_root": relative_path,
        "branch": git(path, "branch", "--show-current") or "(detached)",
        "commit": git(path, "rev-parse", "HEAD"),
        "tracked_worktree_dirty": dirty,
        "untracked_files": untracked_files,
    }
    if dirty:
        record["tracked_diff_sha256"] = hashlib.sha256(tracked_diff).hexdigest()
    if untracked_sha256 is not None:
        record["untracked_sha256"] = untracked_sha256
    return record


def build_manifest(root: Path, manifest_relpath: str = MANIFEST_RELPATH) -> dict[str, Any]:
    root = root.resolve()
    components = [component_record(root, path, description) for path, description in DEFAULT_COMPONENTS]
    exclude_arg = f":(exclude){manifest_relpath}"
    ws_diff = git_bytes(root, "diff", "--binary", "HEAD", "--", ".", exclude_arg)
    ws_dirty = bool(ws_diff)
    ws_untracked, ws_untracked_sha256 = collect_untracked(root)
    ws_untracked = [p for p in ws_untracked if p != manifest_relpath]
    if not ws_untracked:
        ws_untracked_sha256 = None
    workspace: dict[str, Any] = {
        "path": ".",
        "branch": git(root, "branch", "--show-current") or "(detached)",
        "commit": git(root, "rev-parse", "HEAD"),
        "inputs_sha256": hash_workspace_inputs(root, {manifest_relpath}),
        "tracked_worktree_dirty": ws_dirty,
        "untracked_files": ws_untracked,
    }
    if ws_dirty:
        workspace["tracked_diff_sha256"] = hashlib.sha256(ws_diff).hexdigest()
    if ws_untracked_sha256 is not None:
        workspace["untracked_sha256"] = ws_untracked_sha256
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "untracked_policy": UNTRACKED_POLICY,
        "workspace": workspace,
        "target_device": "Xiaomi Pad 6S Pro (sheng, SM8550, 12 GiB DRAM)",
        "target_os": "macOS 27.3 (profile macos-27.3-26C5035r)",
        "components": components,
    }


def compare_commits(
    expected: dict[str, Any],
    actual: dict[str, Any],
    *,
    strict_root_commit: bool = False,
) -> list[str]:
    errors: list[str] = []

    exp_ws = expected.get("workspace", {})
    act_ws = actual.get("workspace", {})
    if strict_root_commit and exp_ws.get("commit") != act_ws.get("commit"):
        errors.append(f"workspace commit: {exp_ws.get('commit')} -> {act_ws.get('commit')}")
    if exp_ws.get("inputs_sha256") != act_ws.get("inputs_sha256"):
        errors.append(
            f"workspace inputs_sha256: {exp_ws.get('inputs_sha256')} -> {act_ws.get('inputs_sha256')}"
        )
    if bool(exp_ws.get("tracked_worktree_dirty")) != bool(act_ws.get("tracked_worktree_dirty")):
        errors.append(
            f"workspace tracked_worktree_dirty: {exp_ws.get('tracked_worktree_dirty')} -> {act_ws.get('tracked_worktree_dirty')}"
        )
    if exp_ws.get("tracked_diff_sha256") != act_ws.get("tracked_diff_sha256"):
        errors.append("workspace: tracked worktree diff changed")
    if exp_ws.get("untracked_files", []) != act_ws.get("untracked_files", []):
        errors.append(
            f"workspace untracked_files: {exp_ws.get('untracked_files', [])} -> {act_ws.get('untracked_files', [])}"
        )
    elif exp_ws.get("untracked_sha256") != act_ws.get("untracked_sha256"):
        errors.append("workspace: untracked file content changed")

    expected_components = {item["path"]: item for item in expected.get("components", [])}
    actual_components = {item["path"]: item for item in actual.get("components", [])}
    for path in sorted(set(expected_components) | set(actual_components)):
        old = expected_components.get(path)
        new = actual_components.get(path)
        if old is None or new is None:
            errors.append(f"component set differs at {path}")
            continue
        if old.get("commit") != new.get("commit"):
            errors.append(f"{path}: {old.get('commit')} -> {new.get('commit')}")
        if bool(old.get("tracked_worktree_dirty")) != bool(new.get("tracked_worktree_dirty")):
            errors.append(
                f"{path}: tracked_worktree_dirty {old.get('tracked_worktree_dirty')} -> {new.get('tracked_worktree_dirty')}"
            )
        if old.get("tracked_diff_sha256") != new.get("tracked_diff_sha256"):
            errors.append(f"{path}: tracked worktree diff changed")
        if old.get("untracked_files", []) != new.get("untracked_files", []):
            errors.append(
                f"{path}: untracked_files {old.get('untracked_files', [])} -> {new.get('untracked_files', [])}"
            )
        elif old.get("untracked_sha256") != new.get("untracked_sha256"):
            errors.append(f"{path}: untracked file content changed")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--check", action="store_true", help="verify commits and fingerprints against an existing manifest")
    parser.add_argument(
        "--strict-root-commit",
        action="store_true",
        help="also fail --check if workspace HEAD commit differs from the recorded commit",
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    output = (args.output or root / MANIFEST_RELPATH).resolve()
    try:
        manifest_rel = output.relative_to(root).as_posix()
    except ValueError:
        manifest_rel = MANIFEST_RELPATH
    try:
        actual = build_manifest(root, manifest_relpath=manifest_rel)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"manifest error: {exc}", file=sys.stderr)
        return 2
    if args.check:
        if not output.is_file():
            print(f"manifest missing: {output}", file=sys.stderr)
            return 2
        try:
            expected = json.loads(output.read_text())
        except (OSError, ValueError) as exc:
            print(f"manifest unreadable: {exc}", file=sys.stderr)
            return 2
        errors = compare_commits(expected, actual, strict_root_commit=args.strict_root_commit)
        if errors:
            print("manifest drift detected:")
            print("\n".join(f"- {error}" for error in errors))
            return 1
        print(f"manifest OK: {output}")
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(actual, indent=2) + "\n")
    print(f"wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
