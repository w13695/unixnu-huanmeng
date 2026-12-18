#!/usr/bin/env python3
"""Generate and verify the exact source revisions used by a performance A/B.

The manifest intentionally records commits rather than branch names.  A branch
can move while a commit remains the reproducible build input.  This tool uses
only the Python standard library and never changes any repository checkout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_COMPONENTS = (
    ("UniXNU", "XNU / macOS build tree"),
    ("UniXNU-sheng", "Sheng board and platform layer"),
    ("UniXNU-sm8550-common", "SM8550 shared definitions"),
    ("UniXNU/drivers/Adreno740", "Adreno740 GPU driver"),
    ("UniXNU/drivers/AdrenoMetal", "AdrenoMetal compatibility layer"),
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


def component_record(root: Path, relative_path: str, description: str) -> dict[str, Any]:
    path = root / relative_path
    if not path.is_dir():
        raise ValueError(f"component path is missing: {relative_path}")
    dirty = bool(git(path, "status", "--porcelain", "--untracked-files=no"))
    record = {
        "path": relative_path,
        "description": description,
        "repository_root": relative_path,
        "branch": git(path, "branch", "--show-current") or "(detached)",
        "commit": git(path, "rev-parse", "HEAD"),
        "tracked_worktree_dirty": dirty,
    }
    if dirty:
        record["tracked_diff_sha256"] = hashlib.sha256(git_bytes(path, "diff", "--binary", "HEAD")).hexdigest()
    return record


def build_manifest(root: Path) -> dict[str, Any]:
    root = root.resolve()
    components = [component_record(root, path, description) for path, description in DEFAULT_COMPONENTS]
    root_status = git(root, "status", "--porcelain")
    return {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "workspace": {
            "path": ".",
            "branch": git(root, "branch", "--show-current") or "(detached)",
            "commit": git(root, "rev-parse", "HEAD"),
            "tracked_worktree_dirty": bool(git(root, "status", "--porcelain", "--untracked-files=no")),
            "untracked_or_ignored_status": root_status.splitlines() if root_status else [],
        },
        "target_device": "Xiaomi Pad 6S Pro (sheng, SM8550, 12 GiB DRAM)",
        "target_os": "macOS 27.3 (profile macos-27.3-26C5035r)",
        "components": components,
    }


def compare_commits(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    expected_components = {item["path"]: item for item in expected.get("components", [])}
    actual_components = {item["path"]: item for item in actual.get("components", [])}
    for path in sorted(set(expected_components) | set(actual_components)):
        old = expected_components.get(path)
        new = actual_components.get(path)
        if old is None or new is None:
            errors.append(f"component set differs at {path}")
        elif old.get("commit") != new.get("commit"):
            errors.append(f"{path}: {old.get('commit')} -> {new.get('commit')}")
        elif old.get("tracked_diff_sha256") != new.get("tracked_diff_sha256"):
            errors.append(f"{path}: tracked worktree diff changed")
    # The manifest itself is tracked in the root repository, so committing a
    # refreshed manifest necessarily advances the root commit.  Component
    # commits remain the stable A/B inputs and are the drift gate here.
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--check", action="store_true", help="verify commits against an existing manifest")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    output = (args.output or root / "manifest" / "perf-component-manifest.json").resolve()
    try:
        actual = build_manifest(root)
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
        errors = compare_commits(expected, actual)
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
