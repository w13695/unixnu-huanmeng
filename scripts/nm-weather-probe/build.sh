#!/bin/sh
# Build nm-weather-probe and ad-hoc sign it with configurable code page size.
#   ARCH=arm64e (default; for the tablet)  ARCH=arm64 (for running on an ordinary Mac)
#   MACOSX_MIN=15.0 (default deployment target)
#   UNIXNU_CODESIGN_PAGESIZE=16384 (default for 16K kernels; set 4096 for 4K kernels)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ARCH=${ARCH:-arm64e}
MACOSX_MIN=${MACOSX_MIN:-15.0}
PAGESIZE=${UNIXNU_CODESIGN_PAGESIZE:-16384}
case "$PAGESIZE" in
  4096|16384) ;;
  *) echo "error: UNIXNU_CODESIGN_PAGESIZE must be 4096 or 16384 (got '$PAGESIZE')" >&2; exit 2 ;;
esac
OUT=${OUT_DIR:-"$HERE/out"}
BIN="$OUT/nm-weather-probe"
mkdir -p "$OUT"
clang++ -std=c++20 -fobjc-arc -O2 -Wall -Wextra -Werror \
  -arch "$ARCH" -mmacosx-version-min="$MACOSX_MIN" \
  -framework Foundation -framework Metal \
  "$HERE/nm_weather_probe.mm" -o "$BIN"
codesign --force --sign - --pagesize "$PAGESIZE" --identifier org.unixnu.nmweatherprobe "$BIN"
echo "built $BIN ($ARCH, pagesize=$PAGESIZE)"
