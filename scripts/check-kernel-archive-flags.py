#!/usr/bin/env python3
"""Check that driver archives were built from the current XNU compile record.

usage: check-kernel-archive-flags.py <tree>

Reads the XNU compile record of IOPlatformExpert and every <tree>/build/*/compile-command.json
(the xnu subtree is skipped). Exits 1 when any of them carries a debug-tracking macro
(IOTRACKING, IOKITSTATS, LOCK_STATS, CONFIG_IOTRACE) or a -fsanitize* argument, or when the
-D set of an XNU-based driver archive (>= 90% overlap with the record) differs from it.
"""
import json
import sys
from pathlib import Path

BAD_MACROS = {'IOTRACKING', 'IOKITSTATS', 'LOCK_STATS', 'CONFIG_IOTRACE'}
RECORD = 'xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'


def defines(arguments):
    found = set()
    for index, arg in enumerate(arguments):
        if arg == '-D' and index + 1 < len(arguments):
            found.add(arguments[index + 1])
        elif arg.startswith('-D') and len(arg) > 2:
            found.add(arg[2:])
    return found


def problems(name, arguments):
    """One line per file: the offending macros and sanitizer options."""
    found = [m for m in sorted(defines(arguments)) if m.split('=', 1)[0] in BAD_MACROS]
    found += sorted({arg.split('=', 1)[0] for arg in arguments if arg.startswith('-fsanitize')})
    return [f'{name}: {", ".join(found)}'] if found else []


def main(argv):
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    build = Path(argv[1]) / 'build'
    record_path = build / RECORD
    record = json.loads(record_path.read_text().strip().rstrip(','))['arguments']
    reference = defines(record)
    bad = problems(str(record_path), record)
    for path in sorted(build.rglob('compile-command.json')):
        if 'xnu' in path.relative_to(build).parts[:1]:
            continue
        arguments = json.loads(path.read_text())
        bad += problems(str(path), arguments)
        current = defines(arguments)
        if len(current & reference) < 0.9 * len(reference):
            print(f'skip -D comparison (not built on the XNU flag base): {path}')
        elif current != reference:
            extra, missing = sorted(current - reference), sorted(reference - current)
            bad.append(f'{path}: -D set differs from the XNU record (extra {extra[:5]}, missing {missing[:5]})')
    for line in bad:
        print(line)
    if bad:
        print(f'FAIL: {len(bad)} problem(s)')
        return 1
    print('OK: no debug tracking or sanitizer flags; -D sets match the XNU record')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
