#!/bin/zsh
# cp2077_bench.sh <label> [--cool <gpu_c>] [--prof-at <seconds>] [VAR=VALUE ...]
#
# --cool <gpu_c>: first quit Activity Monitor, then wait (up to 20 min) with the display held on and idle until
# the GPU reads below <gpu_c> °C. The display is not put to sleep: waking it lands on the lock screen, whose
# animated wallpaper kept the GPU ~30-38 % busy at the start of a run (cd88bv/cd88bw, 2026-12-10). In every case
# the run is refused while the session is locked (CGSSessionScreenIsLocked), and the display is woken and given
# 5 s before the game starts. The render size is checked against EXPECT_RENDER
# (default 1024x768) and a mismatch is printed as RENDER-MISMATCH.
#
# Runs one Cyberpunk 2077 built-in benchmark (-benchmark -skipStartScreen) on the tablet over SSH and
# summarises it here. Steps: refuse if the game is already running; record PRE telemetry (thermal and
# gpu dcvs lines of kern.unixnu_disp_diag, battery); start the game under `caffeinate -d -i -u` with the
# given NATIVE_METAL_* variables; optionally write 100 into /tmp/nm_prof_trigger_<pid> at --prof-at
# seconds (100-submit P0-1 dump to /tmp/nm_prof_dump_<pid>.txt); record MID telemetry (with the busiest processes) at 35 s; wait for
# the new benchmarkResults directory; record POST telemetry; stop the game with SIGINT, then SIGTERM after 10 s (a plain
# SIGTERM made its GameModWorker thread abort and leave a crash report); restore UserSettings.json from
# UserSettings.json.bak-cd88bm and check it with cmp (the run itself uses UserSettings.json.bench-1024: the
# user's 1524x1016 settings with only Resolution set to 1024x768, the setting every earlier HANDOFF run used); copy the results, the game log and any P0-1 dump
# to UniXNU/out/bench/<label>/ (git-ignored: raw tablet data never goes into a repository); print the
# parse_cp2077_frames.py summary.
#
# The SSH key, account and address come from UniXNU/out/ssh/ (see UniXNU/local-tools/tablet-ssh.py).
set -u
HERE=${0:A:h}
ROOT=${HERE:h:h}
SSHDIR=$ROOT/UniXNU/out/ssh
LABEL=${1:?usage: cp2077_bench.sh <label> [--prof-at <s>] [VAR=VALUE ...]}
shift
PROF_AT=0
COOL=0
ENVS=()
while (( $# )); do
  case $1 in
    --prof-at) PROF_AT=$2; shift 2 ;;
    --cool) COOL=$2; shift 2 ;;
    *=*) ENVS+=("$1"); shift ;;
    *) print -u2 "unknown argument: $1"; exit 2 ;;
  esac
done
OUT=$ROOT/UniXNU/out/bench/$LABEL
[[ -e $OUT ]] && { print -u2 "$OUT exists; pick another label"; exit 2 }
mkdir -p $OUT

t() {
  timeout ${TO:-60} ssh -i $SSHDIR/tablet_ed25519 -o IdentitiesOnly=yes \
    -o UserKnownHostsFile=$SSHDIR/known_hosts -o StrictHostKeyChecking=yes -o ConnectTimeout=8 \
    -o BatchMode=yes "$(<$SSHDIR/tablet-account)@$(<$SSHDIR/tablet-address)" "$@"
}
GAME_DIR='$HOME/Library/Application Support/Steam/steamapps/common/Cyberpunk 2077/Cyberpunk2077.app/Contents/MacOS'
CDPR='$HOME/Library/Application Support/CD Projekt Red/Cyberpunk 2077'
telemetry() {
  t "sysctl -n kern.unixnu_disp_diag 2>/dev/null | grep -E '^\[(thermal|thermal lmh|gpu dcvs)\]'; sysctl -n kern.unixnu_charger_diag 2>/dev/null | head -2; pmset -g batt | tail -1${1:+; ps -axo pcpu,comm -r | head -9 | cut -c1-110}"
}

if t 'pgrep -x Cyberpunk2077 >/dev/null'; then
  print -u2 'Cyberpunk2077 is already running on the tablet'; exit 1
fi
t 'osascript -e "tell application \"Activity Monitor\" to quit" >/dev/null 2>&1; true'
if (( COOL > 0 )); then
  t 'nohup /usr/bin/caffeinate -d -t 1200 >/dev/null 2>&1 & echo $! > /tmp/cp2077_cool_caffeinate.pid'
  for i in {1..40}; do
    G=$(t "sysctl -n kern.unixnu_disp_diag | grep -E '^\[thermal\]'" | sed -E 's/.* gpu ([0-9.]+)\/.*/\1/')
    print "cooling: gpu=$G"
    [[ -n $G ]] && (( G < COOL )) && break
    sleep 30
  done
  t 'kill $(cat /tmp/cp2077_cool_caffeinate.pid) 2>/dev/null; rm -f /tmp/cp2077_cool_caffeinate.pid'
fi
LOCKED=$(t "/usr/bin/python3 -c 'import ctypes,ctypes.util as u
cf=ctypes.cdll.LoadLibrary(u.find_library(\"CoreFoundation\")); cg=ctypes.cdll.LoadLibrary(u.find_library(\"CoreGraphics\"))
cg.CGSessionCopyCurrentDictionary.restype=ctypes.c_void_p; cf.CFCopyDescription.restype=ctypes.c_void_p
b=ctypes.create_string_buffer(8192); cf.CFStringGetCString(ctypes.c_void_p(cf.CFCopyDescription(ctypes.c_void_p(cg.CGSessionCopyCurrentDictionary()))),b,8192,0x08000100)
print(1 if b\"CGSSessionScreenIsLocked = 1\" in b.value else 0)'")
if [[ $LOCKED != 0 ]]; then
  print -u2 "the tablet session is locked (or the check failed: '$LOCKED'); unlock it and run again"; exit 1
fi
t "cd \"$CDPR\" && cmp -s UserSettings.json UserSettings.json.bak-cd88bm && cp -p UserSettings.json.bench-1024 UserSettings.json" \
  || { print -u2 'UserSettings.json differs from .bak-cd88bm or bench-1024 missing; not touching it'; exit 1 }
t '/usr/bin/caffeinate -u -t 2; sleep 5'
BEFORE=$(t "ls -1 \"$CDPR/benchmarkResults\" | sort | tail -1")
{ print "label=$LABEL envs=${ENVS[*]} prof_at=$PROF_AT"; print '== PRE'; telemetry } > $OUT/telemetry.txt

ENVSTR=
(( ${#ENVS} )) && ENVSTR=${(j: :)${(q)ENVS}}
PID=$(t "cd \"$GAME_DIR\" && nohup env $ENVSTR /usr/bin/caffeinate -d -i -u ./Cyberpunk2077 -benchmark -skipStartScreen \
  > /tmp/cp2077_$LABEL.log 2>&1 & sleep 3; pgrep -x Cyberpunk2077 | head -1")
[[ -n $PID ]] || { print -u2 'game did not start'; t "tail -20 /tmp/cp2077_$LABEL.log"; exit 1 }
print "started pid=$PID"
START=$SECONDS
MID_DONE=0; PROF_DONE=0
while true; do
  sleep 5
  ELAPSED=$(( SECONDS - START ))
  if (( PROF_AT > 0 && !PROF_DONE && ELAPSED >= PROF_AT )); then
    t "echo 100 > /tmp/nm_prof_trigger_$PID" && PROF_DONE=1 && print "P0-1 armed at ${ELAPSED}s"
  fi
  if (( !MID_DONE && ELAPSED >= 85 )); then
    { print "== MID t=${ELAPSED}s"; telemetry procs } >> $OUT/telemetry.txt; MID_DONE=1
  fi
  LATEST=$(t "ls -1 \"$CDPR/benchmarkResults\" | sort | tail -1")
  if [[ -n $LATEST && $LATEST != $BEFORE ]] && t "test -s \"$CDPR/benchmarkResults/$LATEST/frames.csv\""; then
    break
  fi
  if ! t "kill -0 $PID 2>/dev/null"; then
    print -u2 "game exited after ${ELAPSED}s without a new result"; t "tail -30 /tmp/cp2077_$LABEL.log" > $OUT/game-tail.log
    break
  fi
  (( ELAPSED > 600 )) && { print -u2 'timeout'; break }
done
sleep 5
{ print "== POST t=$(( SECONDS - START ))s"; telemetry procs } >> $OUT/telemetry.txt
t "pkill -INT -x Cyberpunk2077 2>/dev/null; for i in 1 2 3 4 5 6 7 8 9 10; do pgrep -x Cyberpunk2077 >/dev/null || break; sleep 1; done; pkill -x Cyberpunk2077 2>/dev/null; sleep 2; cd \"$CDPR\" && cp -p UserSettings.json.bak-cd88bm UserSettings.json && cmp UserSettings.json UserSettings.json.bak-cd88bm && echo settings-cmp-OK" \
  | tee -a $OUT/telemetry.txt
SCP=(scp -q -i $SSHDIR/tablet_ed25519 -o IdentitiesOnly=yes -o UserKnownHostsFile=$SSHDIR/known_hosts
     -o StrictHostKeyChecking=yes -o BatchMode=yes)
REMOTE="$(<$SSHDIR/tablet-account)@$(<$SSHDIR/tablet-address)"
if [[ -n ${LATEST:-} && ${LATEST:-} != $BEFORE ]]; then
  $SCP "$REMOTE:Library/Application\\ Support/CD\\ Projekt\\ Red/Cyberpunk\\ 2077/benchmarkResults/$LATEST/*" $OUT/
  print "result=$LATEST" >> $OUT/telemetry.txt
fi
$SCP "$REMOTE:/tmp/cp2077_$LABEL.log" $OUT/game.log 2>/dev/null
(( PROF_DONE )) && $SCP "$REMOTE:/tmp/nm_prof_dump_$PID.txt" $OUT/p01.txt 2>/dev/null
cat $OUT/telemetry.txt
[[ -s $OUT/frames.csv ]] && python3 $HERE/parse_cp2077_frames.py $OUT | tee $OUT/summary.txt
grep -q "render ${EXPECT_RENDER:-1024x768}," $OUT/summary.txt 2>/dev/null || print "RENDER-MISMATCH (expected ${EXPECT_RENDER:-1024x768})"
