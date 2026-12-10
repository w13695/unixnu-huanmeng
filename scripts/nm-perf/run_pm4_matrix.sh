#!/bin/bash
# Build NativeMetal pm4_a740_test once (ASan/UBSan) and run it once per kill-switch mode.
# Usage: scripts/nm-perf/run_pm4_matrix.sh [extra-mode ...]
#   extra-mode: additional NATIVE_METAL_* env var names to run as VAR=1 modes.
# Exit code 0 only when every mode passes.
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
NM="$ROOT/NativeMetal"
PM4="$NM/cpp/pm4-a740"

REV="$(git -C "$NM" rev-parse --short HEAD 2>/dev/null || echo norev)"
BASE="${TMPDIR:-/tmp}"
OUT="${BASE%/}/pm4-matrix-$REV"
mkdir -p "$OUT" || exit 2
BIN="$OUT/pm4_a740_test"

echo "== build -> $BIN"
clang++ -std=c++20 -Wall -Wextra -Wno-missing-field-initializers -Werror \
    -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$NM/schema/include" -I"$PM4/include" -I"$PM4/third_party/mesa-registers/generated" \
    "$PM4/src/ib_writer.cpp" "$PM4/src/emitter.cpp" "$PM4/src/sysmem_3d.cpp" \
    "$PM4/src/gmem_a740.cpp" "$PM4/src/ubwc_a740.cpp" "$PM4/src/descriptors_a740.cpp" \
    "$PM4/tests/pm4_a740_test.cpp" -o "$BIN" || { echo "FAIL build"; exit 1; }

RD=()
for n in full split 3d gmem ubwc msaa_vp16 layer67 layer8a phase5a_fusion p0_1_linkage_sysvals; do
    RD+=("$OUT/$n.rd")
done

MODES=(
    ""
    NATIVE_METAL_DISABLE_FAST_SYNC
    NATIVE_METAL_DISABLE_B2T_UNALIGNED_A2D
    NATIVE_METAL_DISABLE_SYSMEM_CLEAR_CLIP
    NATIVE_METAL_DISABLE_SHADER_UCHE_FAST_SYNC
    NATIVE_METAL_DISABLE_BLIT_COALESCE
    NATIVE_METAL_DISABLE_A740_3D_SYSMEM_1X
    NATIVE_METAL_DISABLE_UBWC_UCHE_COHERENT
    NATIVE_METAL_DISABLE_INDIRECT_CLEAN_ONLY
    NATIVE_METAL_DISABLE_HAZARD_SP_FAST_SYNC
    NATIVE_METAL_DISABLE_FAST_SUBMIT_END
    NATIVE_METAL_DISABLE_FAST_STATIC_INIT
    NATIVE_METAL_DISABLE_SCOPED_FENCE_SYNC
    NATIVE_METAL_DISABLE_A740_CACHE_CLEAN_ONLY
    NATIVE_METAL_DISABLE_SCOPED_EVENT_SIGNAL
    NATIVE_METAL_PREFER_SYSMEM_1X=0
    NATIVE_METAL_LOG_FAST_SYNC
)
for extra in "$@"; do MODES+=("$extra"); done

fails=0
for m in "${MODES[@]}"; do
    name="${m:-default}"
    log="$OUT/log-$name.txt"
    if [ -z "$m" ]; then
        "$BIN" "${RD[@]}" >"$log" 2>&1
    elif [[ "$m" == *=* ]]; then
        env "$m" "$BIN" "${RD[@]}" >"$log" 2>&1
    else
        env "$m=1" "$BIN" "${RD[@]}" >"$log" 2>&1
    fi
    rc=$?
    if [ $rc -eq 0 ]; then
        echo "PASS $name"
    else
        echo "FAIL $name (rc=$rc, log $log)"
        tail -n 5 "$log"
        fails=$((fails + 1))
    fi
done

echo "== ${#MODES[@]} modes, $fails failed"
[ $fails -eq 0 ]
