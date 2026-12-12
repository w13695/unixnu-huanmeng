#!/usr/bin/env python3
"""Bytes left in the kernel's __TEXT and __DATA before the prelinker refuses the build (macOS 27.3 26C5035r on sheng).

Usage: kernel-segment-slack.py <mach.development.bcm2837 | kernel.macho>...

The prelinker (UniXNU kits/XnuPrelink/fileset_layout.py) puts the native kernel's __DATA at the collection's __DATA root, below
the retained kexts' data, and maps at most the free whole pages of __PRELINK_TEXT for its __TEXT. In 26C5035r that leaves
0x284000 bytes for __DATA and 0x1db000 for __TEXT. What counts is where the last section ends, Mach-O header and load commands
included: kernel-text-budget.py counts only the non-code sections and reported ~15 KB of __TEXT margin while __DATA had 320 bytes.
A native kernel (no LC_FILESET_ENTRY) is read as is; a prelinked kernel.macho through its com.apple.kernel entry.
Exits 1 when a segment is over its limit.
"""
import struct
import sys

LIMITS = {'__TEXT': 0x1db000, '__DATA': 0x284000}


def segments(data, offset):
    ncmds = struct.unpack_from('<I', data, offset + 16)[0]
    cursor = offset + 32
    found, entry = {}, None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from('<II', data, cursor)
        if cmd == 0x19:  # LC_SEGMENT_64
            name = data[cursor + 8:cursor + 24].rstrip(b'\0').decode()
            vmaddr = struct.unpack_from('<Q', data, cursor + 24)[0]
            nsects = struct.unpack_from('<I', data, cursor + 64)[0]
            last = vmaddr
            for i in range(nsects):
                addr, length = struct.unpack_from('<QQ', data, cursor + 72 + 80 * i + 32)
                last = max(last, addr + length)
            found[name] = last - vmaddr
        elif cmd == 0x80000035:  # LC_FILESET_ENTRY
            fileoff, nameoff = struct.unpack_from('<QI', data, cursor + 16)
            if data[cursor + nameoff:data.index(b'\0', cursor + nameoff)] == b'com.apple.kernel':
                entry = fileoff
        cursor += size
    return found, entry


def main(paths):
    status = 0
    for path in paths:
        data = open(path, 'rb').read()
        found, entry = segments(data, 0)
        if entry is not None:
            found, _ = segments(data, entry)
        for name, limit in LIMITS.items():
            used = found.get(name)
            if used is None:
                print(f'{path}: no {name}')
                status = 1
                continue
            slack = limit - used
            print(f'{path}: {name} used {used} of {limit} ({slack:+d} bytes)')
            if slack < 0:
                status = 1
    return status


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1:]))
