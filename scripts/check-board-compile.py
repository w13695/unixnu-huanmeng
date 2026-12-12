#!/usr/bin/env python3
"""Compile board sources from a worktree with the kernel's own recorded flags, without producing objects (-fsyntax-only).

The board builder (UniXNU-sheng scripts/build-gop-legacy-display-27.py) compiles each board .cpp with the flags XNU's build recorded
for iokit/IOPlatformExpert.cpo and each .c with those of osfmk/startup.o, plus -Wall -Wextra -Werror. This does the same for files
of a feature worktree, so that a change can be checked before an image is built. The files UniXNU-sheng scripts/build-boot-progress.py
compiles on the BSD side (they read files through the VFS) get bsd/kern_exec.o's flags and -mgeneral-regs-only, as there.

usage: check-board-compile.py [--tree BUILD_TREE] FILE... [-- EXTRA_CLANG_ARGS...]
"""
import json
import subprocess
import sys
from pathlib import Path

DEFAULT_TREE = Path('/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos/tree')
CPP_RECIPE = 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'
C_RECIPE = 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/osfmk/DEVELOPMENT/startup.o.json'
BSD_RECIPE = 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/bsd/DEVELOPMENT/kern_exec.o.json'
BSD_FILES = ('BootDiagExport.c', 'BootWatchdogPolicy.c', 'AdspFirmware.c')
EXTRA_WARNINGS = ['-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', '-Wno-unnecessary-virtual-specifier', '-Wno-c99-designator',
                  '-Wno-reorder-init-list', '-Wno-deprecated-enum-enum-conversion']


def recipe(tree, name):
    return json.loads((tree / name).read_text().strip().rstrip(','))


def command(r, src, tree, extra, bsd=False):
    """The recorded command with src as its input, no output or dependency files, and its own warnings replaced by the board's."""
    cmd, args, i = [], r['arguments'], 0
    while i < len(args):
        value = args[i]
        if value == r['file']:
            cmd.append(str(src))
        elif value in ('-o', '-MF', '-MT', '-MJ'):
            i += 1
        elif value in ('-c', '-MD', '-MMD'):
            pass
        elif value == '-Xclang' and args[i + 1].startswith('-W'):
            i += 1
        elif not value.startswith('-W'):
            cmd.append(value)
        i += 1
    if bsd:
        return cmd + ['-fsyntax-only', '-mgeneral-regs-only', '-Wall', '-Wextra', '-Werror', *extra]
    return cmd + ['-fsyntax-only', *EXTRA_WARNINGS, '-I', str(tree / '.cache/xnu-work/osfmk'), *extra]


def main(argv):
    tree = DEFAULT_TREE
    if argv[:1] == ['--tree']:
        tree, argv = Path(argv[1]), argv[2:]
    extra = []
    if '--' in argv:
        cut = argv.index('--')
        argv, extra = argv[:cut], argv[cut + 1:]
    if not argv:
        raise SystemExit(__doc__)
    if not (tree / CPP_RECIPE).exists():
        raise SystemExit(f'no kernel build recipe under {tree} (attach the build disk image first)')
    failed = 0
    for name in argv:
        src = Path(name).resolve()
        bsd = src.name in BSD_FILES
        r = recipe(tree, BSD_RECIPE if bsd else CPP_RECIPE if src.suffix in ('.cpp', '.cc') else C_RECIPE)
        result = subprocess.run(command(r, src, tree, extra, bsd), cwd=r['directory'], capture_output=True, text=True)
        status = 'OK' if result.returncode == 0 else 'FAIL'
        print(f'{status} {src.name}')
        if result.returncode:
            sys.stderr.write(result.stderr[-6000:])
            failed += 1
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
