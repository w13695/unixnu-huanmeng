#!/bin/sh
# Build nm-hang-probe and ad-hoc sign it with 4 KiB code pages (needed on the tablet).
#   ARCH=arm64e (default; for the tablet)  ARCH=arm64 (for running on an ordinary Mac)
#   MACOSX_MIN=15.0 (default deployment target)
# Output: scripts/nm-hang-probe/out/nm-hang-probe (git-ignored build product).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ARCH=${ARCH:-arm64e}
MACOSX_MIN=${MACOSX_MIN:-15.0}
OUT="$HERE/out"
BIN="$OUT/nm-hang-probe"
mkdir -p "$OUT"
clang++ -std=c++20 -fobjc-arc -O2 -Wall -Wextra -Werror \
  -arch "$ARCH" -mmacosx-version-min="$MACOSX_MIN" \
  -framework Foundation -framework Metal \
  "$HERE/nm_hang_probe.mm" -o "$BIN"
codesign --force --sign - --pagesize 4096 --identifier org.unixnu.nmhangprobe "$BIN"
echo "built $BIN ($ARCH)"
