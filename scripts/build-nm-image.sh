#!/bin/zsh
# build-nm-image.sh <label> <NativeMetal tree>
# Build a RAM-boot image whose only change is the NativeMetal driver: payload with that driver (the build
# tree's current kernel and Data seed are reused), the awdl=1 variant whose args line must equal
# scripts/baselines/awdl-on.args, v4 boot image, contents check, trustcache check for the driver CDHash,
# and provenance records. REUSE_BASE=1 skips the payload build and reuses payload.<label>-base.img.
# Before running: attach the build disk image (hdiutil attach /Volumes/12873/UniXNU-build.sparsebundle) and
# mount the OS image read-only at /tmp/unixnu-os-26C5035r (the runtime builder reuses that mount).
set -u
N=$1; NM=$2
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE/../UniXNU" || exit 1
S=/Volumes/UniXNUBuild/unixnu-out/sheng/macos-27.3-26C5035r/sheng_macos; O=$S/payload
L=out/build-logs/$N-payload-build.log
# UEFI part of the boot image. boot-bigwin-m60-12g-v2.img (UEFI kernel 472370e2..., 2026-12-02) carries the Tier 2 memory
# unlock (hw.memsize 10.32 GiB); the older boot-bigwin.img (e8c690a1..., 2026-11-18) gives 9.45 GiB. From cd88az to cd88bw this
# script hard-coded the older one by mistake.
UEFI_IMG=${UEFI_IMG:-$S/boot/boot-bigwin-m60-12g-v2.img}
[ -f "$UEFI_IMG" ] || { echo "missing $UEFI_IMG"; exit 1; }
if [ "${REUSE_BASE:-0}" != 1 ]; then
  UNIXNU_BOOT_MENU_THEME=oc-like NATIVE_METAL_DIR=$NM ./unixnu build payload --os macos-27 > $L 2>&1; rc=$?; echo "exit=$rc" >> $L
  [ $rc -eq 0 ] || { echo "payload build failed rc=$rc (log $L)"; tail -5 $L; exit 1; }
fi
R=$S/tree/build/native-metal-plugin-macos27/bundle-receipt.json
CDH=$(python3 -c "import json;print(json.load(open('$R'))['cdhash'])")
REV=$(python3 -c "import json;print(json.load(open('$R'))['driver_rev'])")
echo "driver_rev $REV cdhash $CDH"
if [ "${REUSE_BASE:-0}" != 1 ]; then
  cp -p $O/payload.img $O/payload.$N-base.img && chmod a-w $O/payload.$N-base.img && cp -p $O/payload.json $O/payload.$N-base.json
fi
python3 -I local-tools/make-payload-variant.py $O/payload.$N-base.img $O/payload.$N.img --arg awdl=1 2>&1 | tail -1 | cut -c1-200
T=$(mktemp -d "${TMPDIR:-/tmp}/tc.XXXX")
mcopy -i $O/payload.$N.img ::/EFI/UniXNU/unixnu.toml $T/unixnu.toml && grep '^args = ' $T/unixnu.toml | sort -u > $T/args.txt
cmp -s $T/args.txt $HERE/baselines/awdl-on.args && echo "args match baselines/awdl-on.args" || { echo "args differ from baselines/awdl-on.args:"; diff $T/args.txt $HERE/baselines/awdl-on.args | cut -c1-200; exit 1; }
mcopy -i $O/payload.$N.img ::/EFI/UniXNU/Payloads/kernel.macho.trustcache $T/tc.bin && python3 -c "b=open('$T/tc.bin','rb').read(); print('driver cdhash in trustcache:', bytes.fromhex('$CDH') in b)"
python3 -I local-tools/make-bootimg-v4.py $UEFI_IMG ../uefi-sheng/Resources/Scripts/mkbootimg.py out/flash/boot-v4-payload.bigwin-$N.img $O/payload.$N.img 2>&1 | tail -1
python3 -I local-tools/bootimg-contents.py out/flash/boot-v4-payload.bigwin-$N.img --payload $O/payload.$N.img 2>&1 | tail -1
python3 -I local-tools/record-build-provenance.py $N 2>&1 | tail -1
python3 -I local-tools/record-build-provenance.py $N-images --artifact out/flash/boot-v4-payload.bigwin-$N.img 2>&1 | tail -1
shasum -a 256 out/flash/boot-v4-payload.bigwin-$N.img; stat -f%z out/flash/boot-v4-payload.bigwin-$N.img
