#!/bin/zsh
# build-image-variants.sh <label> <NativeMetal tree> <variant>=<"arg1 arg2 ..."> ...
#
# One payload build of the current kernel and drivers, then one RAM-boot image per variant: the payload with the variant's boot
# arguments put in front of every args line (make-payload-variant.py --arg, command-line order kept), a v4 boot image on the
# reclaim UEFI, the contents check, the NativeMetal CDHash in the trust cache, provenance and SHA-256. make-payload-variant.py refuses
# an args line past 1000 bytes (XNU itself keeps 1023, BOOT_LINE_LENGTH 1024 in pexpert/arm64/boot.h); the cd88ce5 line is 985, so a
# feature with a runtime sysctl is better switched with it than with another boot argument.
#   REUSE_BASE=1                skip the payload build and reuse payload.<label>-base.img
#   UEFI_IMG=...                another UEFI image (default: the 10.46 GiB reclaim UEFI)
#   UNIXNU_INCLUDE_COREFP=0|1   0: omit CoreFP .so even if .cache/corefp/ exists; 1: require libCoreFP.so (fail if missing);
#                               unset (default): bundle .cache/corefp/ automatically when libCoreFP.so is present, warn if missing
#   UNIXNU_COREFP_LOCAL_DIR=... explicit directory containing libCoreFP.so (overrides default .cache/corefp/ unless opt-out)
# Before running: attach the build disk (hdiutil attach /Volumes/12873/UniXNU-build.sparsebundle) and mount the OS image read-only at
# /tmp/unixnu-os-26C5035r. Images land in UniXNU/out/flash/boot-v4-payload.bigwin-<label>-<variant>-12g.img.
set -u
LABEL=${1:?usage: build-image-variants.sh <label> <NativeMetal tree> <variant>=<args> ...}
NM=${2:?NativeMetal tree}
shift 2
(( $# >= 1 )) || { print -u2 "give at least one <variant>=<args>"; exit 2 }
if [[ -n ${UNIXNU_COREFP_LOCAL_DIR:-} ]]; then
  UNIXNU_COREFP_LOCAL_DIR=${UNIXNU_COREFP_LOCAL_DIR:A}
fi
HERE=${0:A:h}
UNIXNU_DIR=${UNIXNU_DIR:-$HERE/../UniXNU}
cd "$UNIXNU_DIR" || exit 1
S=${BUILD_ROOT:-/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos}; O=$S/payload
UEFI_IMG=${UEFI_IMG:-$S/boot/boot-bigwin-cd88cd-reclaim-12g.img}
[[ -f $UEFI_IMG ]] || { print -u2 "missing $UEFI_IMG"; exit 1 }
L=out/build-logs/$LABEL-payload-build.log
if [[ ${REUSE_BASE:-0} != 1 ]]; then
  case ${UNIXNU_INCLUDE_COREFP:-} in
    ''|0|1) ;;
    *) print -u2 "error: UNIXNU_INCLUDE_COREFP must be 0 or 1 (got '$UNIXNU_INCLUDE_COREFP')"; exit 2 ;;
  esac
  if [[ ${UNIXNU_INCLUDE_COREFP:-} == 0 ]]; then
    unset UNIXNU_COREFP_LOCAL_DIR
    print "CoreFP .so: omitted (UNIXNU_INCLUDE_COREFP=0)"
  elif [[ -n ${UNIXNU_COREFP_LOCAL_DIR:-} ]]; then
    if [[ -f "$UNIXNU_COREFP_LOCAL_DIR/libCoreFP.so" ]]; then
      export UNIXNU_COREFP_LOCAL_DIR
      print "CoreFP .so: bundling from $UNIXNU_COREFP_LOCAL_DIR (override)"
    elif [[ ${UNIXNU_INCLUDE_COREFP:-} == 1 ]]; then
      print -u2 "error: UNIXNU_INCLUDE_COREFP=1 but missing $UNIXNU_COREFP_LOCAL_DIR/libCoreFP.so"
      exit 1
    else
      print -u2 "warning: UNIXNU_COREFP_LOCAL_DIR=$UNIXNU_COREFP_LOCAL_DIR missing libCoreFP.so; CoreFP .so will NOT be bundled"
      unset UNIXNU_COREFP_LOCAL_DIR
    fi
  elif [[ -f "$PWD/.cache/corefp/libCoreFP.so" ]]; then
    export UNIXNU_COREFP_LOCAL_DIR="$PWD/.cache/corefp"
    print "CoreFP .so: bundling from $UNIXNU_COREFP_LOCAL_DIR"
  elif [[ ${UNIXNU_INCLUDE_COREFP:-} == 1 ]]; then
    print -u2 "error: UNIXNU_INCLUDE_COREFP=1 but missing $PWD/.cache/corefp/libCoreFP.so"
    exit 1
  else
    print -u2 "warning: $PWD/.cache/corefp/libCoreFP.so not found; CoreFP .so will NOT be bundled"
  fi
  mkdir -p "${L:h}"
  UNIXNU_BOOT_MENU_THEME=oc-like NATIVE_METAL_DIR=$NM ./unixnu build payload --os macos-27 > $L 2>&1; rc=$?; print "exit=$rc" >> $L
  (( rc == 0 )) || { print -u2 "payload build failed rc=$rc (log $L)"; tail -5 $L; exit 1 }
  rm -f $O/payload.$LABEL-base.img $O/payload.$LABEL-base.json
  { cp -p $O/payload.img $O/payload.$LABEL-base.img && chmod a-w $O/payload.$LABEL-base.img &&
    cp -p $O/payload.json $O/payload.$LABEL-base.json } || { print -u2 "could not save payload.$LABEL-base.img"; exit 1 }
fi
R=$S/tree/build/native-metal-plugin-macos27/bundle-receipt.json
CDH=$(python3 -I -c "import json,sys;print(json.load(open(sys.argv[1]))['cdhash'])" $R)
print "NativeMetal cdhash $CDH"
for spec in "$@"; do
  V=${spec%%=*}; ARGS=${spec#*=}
  N=$LABEL-$V-12g
  OUTP=$O/payload.$N.img
  rm -f $OUTP
  argv=(); for a in ${=ARGS}; do argv+=(--arg $a); done
  python3 -I local-tools/make-payload-variant.py $O/payload.$LABEL-base.img $OUTP "${argv[@]}" > $O/variant-$N.log 2>&1
  rc=$?; tail -1 $O/variant-$N.log | cut -c1-200
  (( rc == 0 )) || { print -u2 "$V: make-payload-variant failed ($rc)"; exit 1 }
  T=$(mktemp -d "${TMPDIR:-/tmp}/variant.XXXX")
  mcopy -i $OUTP ::/EFI/UniXNU/unixnu.toml $T/unixnu.toml || exit 1
  longest=$(python3 -I -c "import re,sys;print(max(len(m) for m in re.findall(r'^args = \"(.*)\"\$', open(sys.argv[1]).read(), re.M)))" $T/unixnu.toml)
  print "$V: args line $longest characters"
  (( longest <= 1000 )) || { print -u2 "$V: args line too long ($longest > 1000)"; exit 1 }
  mcopy -i $OUTP ::/EFI/UniXNU/Payloads/kernel.macho.trustcache $T/tc.bin &&
    python3 -I -c "import sys;print('driver cdhash in trustcache:', bytes.fromhex(sys.argv[1]) in open(sys.argv[2],'rb').read())" $CDH $T/tc.bin
  IMG=out/flash/boot-v4-payload.bigwin-$N.img
  python3 -I local-tools/make-bootimg-v4.py $UEFI_IMG ../uefi-sheng/Resources/Scripts/mkbootimg.py $IMG $OUTP 2>&1 | tail -1
  python3 -I local-tools/bootimg-contents.py $IMG --payload $OUTP 2>&1 | tail -1
  python3 -I local-tools/record-build-provenance.py $N-images --artifact $IMG 2>&1 | tail -1
  shasum -a 256 $IMG; stat -f%z $IMG
  rm -rf $T
done
