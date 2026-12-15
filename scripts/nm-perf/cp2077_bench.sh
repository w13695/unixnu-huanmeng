#!/bin/zsh
# cp2077_bench.sh <label> [--cool <gpu_c>] [--prof-at <seconds>]... [--sample <seconds>] [--ambient <c>]
#                 [--pre <command>] [VAR=VALUE ...]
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
# given NATIVE_METAL_* variables; record MID telemetry (with the busiest processes and the code hash of the Metal driver the
# game loaded) at 85 s; wait for
# the new benchmarkResults directory; record POST telemetry; stop the game with SIGINT, then SIGTERM after 10 s (a plain
# SIGTERM made its GameModWorker thread abort and leave a crash report); restore UserSettings.json from
# UserSettings.json.bak-cd88bm and check it with cmp (the run itself uses UserSettings.json.bench-1024: the
# user's 1524x1016 settings with only Resolution set to 1024x768, the setting every earlier HANDOFF run used); copy the results, the game log and any P0-1 dump
# to UniXNU/out/bench/<label>/ (git-ignored: raw tablet data never goes into a repository); print the
# parse_cp2077_frames.py summary (metrics.json holds it for scripts). A run that is interrupted or fails still stops the game and
# restores the settings.
#
# --prof-at <s>: at that many seconds after the game starts, write 100 into /tmp/nm_prof_trigger_<pid> for a 100-submit P0-1
# capture. May be given several times (bar, crowd): the next capture starts only once the one before has been collected, as
# p01-<s>s.txt with its parse_nm_prof.py report beside it. A run with captures is not a score.
#
# --sample <s>: while the game runs, sample the CPU and GPU clocks, LMh, mem_bcm votes, temperatures and battery every <s>
# seconds into samples.txt, and summarise them with parse_cp2077_samples.py.
#
# --ambient <c>: the room temperature, only noted in telemetry.txt.
#
# --pre <command>: run this on the tablet before the game starts; the run is given up if it fails.
#
# Every command goes over one SSH connection: a handshake per command raises the CPU clocks of what is being measured.
# The SSH key, account and address come from UniXNU/out/ssh/ (see UniXNU/local-tools/tablet-ssh.py) of the main checkout, also when
# this script runs from a worktree; UNIXNU_WORKSPACE names another checkout.
set -u
HERE=${0:A:h}
ROOT=${UNIXNU_WORKSPACE:-${"$(git -C $HERE rev-parse --path-format=absolute --git-common-dir)":h}}
SSHDIR=$ROOT/UniXNU/out/ssh
LABEL=${1:?usage: cp2077_bench.sh <label> [--cool <gpu_c>] [--prof-at <s>]... [--sample <s>] [--ambient <c>] [--pre <command>] [VAR=VALUE ...]}
shift
PROF_ATS=()
COOL=0
SAMPLE=0
AMBIENT=
PRE=
ENVS=()
while (( $# )); do
  case $1 in
    --prof-at) PROF_ATS+=($2); shift 2 ;;
    --cool) COOL=$2; shift 2 ;;
    --sample) SAMPLE=$2; shift 2 ;;
    --ambient) AMBIENT=$2; shift 2 ;;
    --pre) PRE=$2; shift 2 ;;
    *=*) ENVS+=("$1"); shift ;;
    *) print -u2 "unknown argument: $1"; exit 2 ;;
  esac
done
PROF_ATS=(${(on)PROF_ATS})
for f in tablet_ed25519 known_hosts tablet-account tablet-address; do
  [[ -r $SSHDIR/$f ]] || { print -u2 "$SSHDIR/$f is missing; set UNIXNU_WORKSPACE to the checkout that has UniXNU/out/ssh"; exit 2 }
done
OUT=$ROOT/UniXNU/out/bench/$LABEL
[[ -e $OUT ]] && { print -u2 "$OUT exists; pick another label"; exit 2 }
mkdir -p $OUT

CTL=$(mktemp -d ${TMPDIR:-/tmp}/cp2077-ssh.XXXXXX) || exit 1
ADDR=$(<$SSHDIR/tablet-address)
REMOTE="$(<$SSHDIR/tablet-account)@${TABLET_ADDR:-$ADDR}"
SSH_OPTS=(-i $SSHDIR/tablet_ed25519 -o IdentitiesOnly=yes -o UserKnownHostsFile=$SSHDIR/known_hosts -o HostKeyAlias=$ADDR
          -o StrictHostKeyChecking=yes -o ConnectTimeout=8 -o BatchMode=yes -o ControlPath=$CTL/s)
t() {
  timeout ${TO:-60} ssh $SSH_OPTS $REMOTE "$@"
}
SAMPLER=0
SWAPPED=0
stop_sampler() {
  (( SAMPLER )) || return 0
  t "touch /tmp/cp2077_stop_$LABEL"
  wait $SAMPLER
  SAMPLER=0
  t "rm -f /tmp/cp2077_stop_$LABEL"
}
# Stops the game, if it runs, and puts the user's settings back; only once they were replaced.
stop_game() {
  (( SWAPPED )) || return 0
  SWAPPED=0
  t "pkill -INT -x Cyberpunk2077 2>/dev/null; for i in 1 2 3 4 5 6 7 8 9 10; do pgrep -x Cyberpunk2077 >/dev/null || break; sleep 1; done; pkill -x Cyberpunk2077 2>/dev/null; sleep 2; cd \"$CDPR\" && cp -p UserSettings.json.bak-cd88bm UserSettings.json && cmp UserSettings.json UserSettings.json.bak-cd88bm && echo settings-cmp-OK" \
    | tee -a $OUT/telemetry.txt
}
finish() {
  local rc=$?
  trap - EXIT
  stop_game
  stop_sampler
  ssh $SSH_OPTS -O exit $REMOTE 2>/dev/null
  [[ -d $CTL ]] && rm -rf $CTL
  exit $rc
}
trap finish EXIT
trap 'exit 130' INT TERM
timeout 30 ssh $SSH_OPTS -M -N -f $REMOTE </dev/null >$CTL/log 2>&1 || { print -u2 "no SSH connection to the tablet: $(<$CTL/log)"; rmdir $OUT; exit 1 }
GAME_DIR='$HOME/Library/Application Support/Steam/steamapps/common/Cyberpunk 2077/Cyberpunk2077.app/Contents/MacOS'
CDPR='$HOME/Library/Application Support/CD Projekt Red/Cyberpunk 2077'
# The driver the game has open, by code hash: the image label alone does not say which NativeMetal it holds.
driver() {
  t "P=\$(lsof -p $PID -Fn 2>/dev/null | sed -n 's/^n//p' | grep -m1 NativeAdrenoMetal); [ -n \"\$P\" ] && echo \"driver \$(codesign -dvv \"\$P\" 2>&1 | grep -m1 ^CDHash)\" || echo 'driver missing'"
}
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
t "cd \"$CDPR\" && cmp -s UserSettings.json UserSettings.json.bak-cd88bm && test -s UserSettings.json.bench-1024" \
  || { print -u2 'UserSettings.json differs from .bak-cd88bm or bench-1024 missing; not touching it'; exit 1 }
SWAPPED=1
t "cd \"$CDPR\" && cp -p UserSettings.json.bench-1024 UserSettings.json" || { print -u2 'could not set the benchmark settings'; exit 1 }
t '/usr/bin/caffeinate -u -t 2; sleep 5'
BEFORE=$(t "ls -1 \"$CDPR/benchmarkResults\" | sort | tail -1")
[[ -n $PRE ]] && { t "$PRE" || { print -u2 "the command before the run failed: $PRE"; exit 1 } }
{ print "label=$LABEL envs=${ENVS[*]} prof_at=${PROF_ATS[*]} sample=$SAMPLE ambient=${AMBIENT:-unknown} pre=${PRE:-none}"; print '== PRE'; telemetry
  print '== SETUP'; t 'uname -v; sysctl -n kern.bootargs; sysctl -n kern.unixnu_cpufreq' } > $OUT/telemetry.txt

ENVSTR=
(( ${#ENVS} )) && ENVSTR=${(j: :)${(q)ENVS}}
PID=$(t "cd \"$GAME_DIR\" && nohup env $ENVSTR /usr/bin/caffeinate -d -i -u ./Cyberpunk2077 -benchmark -skipStartScreen \
  > /tmp/cp2077_$LABEL.log 2>&1 & sleep 3; pgrep -x Cyberpunk2077 | head -1")
[[ -n $PID ]] || { print -u2 'game did not start'; t "tail -20 /tmp/cp2077_$LABEL.log"; exit 1 }
print "started pid=$PID"
START=$SECONDS
if (( SAMPLE > 0 )); then
  TO=1200 t "rm -f /tmp/cp2077_stop_$LABEL; i=0; S=\$(date +%s); while [ ! -e /tmp/cp2077_stop_$LABEL ]; do echo \"== SAMPLE \$i t=\$(( \$(date +%s) - S ))s\"; sysctl -n kern.unixnu_charger_diag | head -1; sysctl -n kern.unixnu_cpufreq; sysctl -n kern.unixnu_disp_diag | grep -E '^\[(gpu dcvs|thermal|thermal lmh)\]'; i=\$(( i + 1 )); sleep $SAMPLE; done" \
    </dev/null > $OUT/samples.txt 2>/dev/null &
  SAMPLER=$!
fi
MID_DONE=0; ARMED=0; CAPTURED=(); RESULT_AT=0
collect_capture() {
  (( ARMED )) || return 0
  t "test -s /tmp/nm_prof_dump_$PID.txt && mv /tmp/nm_prof_dump_$PID.txt /tmp/nm_prof_dump_${PID}_$ARMED.txt" || return 0
  CAPTURED+=($ARMED); print "P0-1 capture of ${ARMED}s collected"; ARMED=0
}
while true; do
  sleep 5
  ELAPSED=$(( SECONDS - START ))
  collect_capture
  if (( !ARMED && ${#PROF_ATS} && ELAPSED >= ${PROF_ATS[1]:-0} )); then
    t "rm -f /tmp/nm_prof_dump_$PID.txt; echo 100 > /tmp/nm_prof_trigger_$PID" && ARMED=$PROF_ATS[1] && shift PROF_ATS && print "P0-1 for ${ARMED}s armed at ${ELAPSED}s"
  fi
  if (( !MID_DONE && ELAPSED >= 85 )); then
    { print "== MID t=${ELAPSED}s"; driver; telemetry procs } >> $OUT/telemetry.txt; MID_DONE=1
  fi
  LATEST=$(t "ls -1 \"$CDPR/benchmarkResults\" | sort | tail -1")
  if [[ -n $LATEST && $LATEST != $BEFORE ]] && t "test -s \"$CDPR/benchmarkResults/$LATEST/frames.csv\""; then
    RESULT_AT=$ELAPSED; break
  fi
  if ! t "kill -0 $PID 2>/dev/null"; then
    print -u2 "game exited after ${ELAPSED}s without a new result"; t "tail -30 /tmp/cp2077_$LABEL.log" > $OUT/game-tail.log
    break
  fi
  (( ELAPSED > 600 )) && { print -u2 'timeout'; break }
done
sleep 5
collect_capture
(( ARMED )) && print "P0-1 for ${ARMED}s was armed but never written"
(( ${#PROF_ATS} )) && print "never armed: P0-1 at ${PROF_ATS[*]}s"
stop_sampler
{ print "== POST t=$(( SECONDS - START ))s"; telemetry procs } >> $OUT/telemetry.txt
stop_game
SCP=(scp -q $SSH_OPTS)
if [[ -n ${LATEST:-} && ${LATEST:-} != $BEFORE ]]; then
  $SCP "$REMOTE:Library/Application\\ Support/CD\\ Projekt\\ Red/Cyberpunk\\ 2077/benchmarkResults/$LATEST/*" $OUT/
  print "result=$LATEST" >> $OUT/telemetry.txt
fi
$SCP "$REMOTE:/tmp/cp2077_$LABEL.log" $OUT/game.log 2>/dev/null
for at in $CAPTURED; do
  $SCP "$REMOTE:/tmp/nm_prof_dump_${PID}_$at.txt" $OUT/p01-${at}s.txt && python3 $HERE/parse_nm_prof.py $OUT/p01-${at}s.txt > $OUT/p01-${at}s.md
done
cat $OUT/telemetry.txt
[[ -s $OUT/frames.csv ]] && python3 $HERE/parse_cp2077_frames.py $OUT | tee $OUT/summary.txt && python3 $HERE/parse_cp2077_frames.py $OUT --json > $OUT/metrics.json
if [[ -s $OUT/samples.txt && -s $OUT/metrics.json ]]; then
  # Only the benchmark itself: the samples also cover loading. The result is noticed up to 5 s after the last frame.
  END=$(( RESULT_AT - 2 )); LENGTH=$(python3 -c 'import json,sys; print(int(json.load(open(sys.argv[1]))["time_s"]))' $OUT/metrics.json)
  python3 $HERE/parse_cp2077_samples.py $OUT/samples.txt --window $(( END > LENGTH ? END - LENGTH : 0 )):$END | tee $OUT/samples-summary.txt
fi
grep -q "render ${EXPECT_RENDER:-1024x768}," $OUT/summary.txt 2>/dev/null || print "RENDER-MISMATCH (expected ${EXPECT_RENDER:-1024x768})"
