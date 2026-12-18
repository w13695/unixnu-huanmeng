#!/bin/zsh
# cp2077_bench.sh <label> [--preset 1024x768|1024x724-q3] [--env-profile unplugged-ambient|cooler-or-ac]
#                 [--manage-agents] [--host <host|user@host>] [--screenshot]
#                 [--cool <gpu_c>] [--prof-at <seconds>]... [--sample <seconds>] [--ambient <c>]
#                 [--power-source input-meter|external-meter|battery-proxy|unknown] [--power-log <path>]
#                 [--expected-driver-cdhash <sha256>]
#                 [--continuous-seconds <seconds> --continuous-command <remote command>]
#                 [--pre <command>] [VAR=VALUE ...]
#
# --preset <name>:
#   1024x768 (alias a-768, default): uses UserSettings.json.bench-1024 (1024x768 / Low / FSR2 Performance),
#                                    expects render 1024x768 unless EXPECT_RENDER overrides.
#   1024x724-q3 (alias b-724):       uses UserSettings.json.bench-1024x724-caihong (1024x724 / Low / FSR2 Quality 3,
#                                    internal 512x362, aligning with caihong A750); auto-derives it from
#                                    UserSettings.json.bench-1024 when absent; expects render 1024x724.
#
# --env-profile <name>:
#   unplugged-ambient (default): battery-powered natural room cooling (comparable with historical data).
#   cooler-or-ac:                external cooler or fixed AC power (strictly isolated by cp2077_compare.py).
#
# --manage-agents:
#   Before cooling/benchmarking, disable + bootout the 11 background user agents from tablet-bench-agents.sh
#   over the single ControlMaster SSH connection; unconditionally re-enable them in the EXIT trap.
#
# --host <host|user@host> (or TABLET_HOST env var):
#   Target tablet host dynamically without hardcoding LAN IPs. Falls back to TABLET_ADDR / UniXNU/out/ssh/tablet-address.
#
# --screenshot:
#   Capture mid-run and post-run desktop screenshots via screencapture -x into UniXNU/out/bench/<label>/.
#
# --cool <gpu_c>: first quit Activity Monitor, then wait (up to 20 min) with the display held on and idle until
# the GPU reads below <gpu_c> °C. The display is not put to sleep: waking it lands on the lock screen, whose
# animated wallpaper kept the GPU ~30-38 % busy at the start of a run (cd88bv/cd88bw, 2026-12-10). In every case
# the run is refused while the session is locked (CGSSessionScreenIsLocked), and the display is woken and given
# 5 s before the game starts.
#
# --prof-at <s>: at that many seconds after the game starts, write 100 into /tmp/nm_prof_trigger_<pid> for a 100-submit P0-1
# capture. May be given several times (bar, crowd): the next capture starts only once the one before has been collected, as
# p01-<s>s.txt with its parse_nm_prof.py report beside it. A run with captures is not a score.
#
# --sample <s>: while the game runs, sample the CPU and GPU clocks, LMh, mem_bcm votes, temperatures and battery every <s>
# seconds into samples.txt, and summarise them with parse_cp2077_samples.py.
#
# --ambient <c>: the room temperature, noted in telemetry.txt and run_meta.json.
# --pre <command>: run this on the tablet before the game starts; the run is given up if it fails.
#
# Every command goes over one SSH connection: a handshake per command raises the CPU clocks of what is being measured.
# The SSH key, account and address come from UniXNU/out/ssh/ (see UniXNU/local-tools/tablet-ssh.py) of the main checkout,
# also when this script runs from a worktree; UNIXNU_WORKSPACE names another checkout.
set -u
HERE=${0:A:h}
ROOT=${UNIXNU_WORKSPACE:-${"$(git -C $HERE rev-parse --path-format=absolute --git-common-dir)":h}}
SSHDIR=$ROOT/UniXNU/out/ssh
USAGE="usage: cp2077_bench.sh <label> [--preset 1024x768|1024x724-q3] [--env-profile unplugged-ambient|cooler-or-ac] [--manage-agents] [--host <host|user@host>] [--screenshot] [--cool <gpu_c>] [--prof-at <s>]... [--sample <s>] [--ambient <c>] [--power-source <source>] [--power-log <path>] [--expected-driver-cdhash <sha256>] [--continuous-seconds <seconds> --continuous-command <remote command>] [--pre <command>] [VAR=VALUE ...]"
LABEL=${1:?$USAGE}
shift
PROF_ATS=()
COOL=0
SAMPLE=0
AMBIENT=
PRE=
PRESET=1024x768
ENV_PROFILE=unplugged-ambient
MANAGE_AGENTS=0
HOST_ARG=${TABLET_HOST:-}
SCREENSHOT=0
POWER_SOURCE=unknown
POWER_LOG=
EXPECTED_DRIVER_CDHASH=
CONTINUOUS_SECONDS=0
CONTINUOUS_COMMAND=
ENVS=()
while (( $# )); do
  case $1 in
    --prof-at) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; PROF_ATS+=($2); shift 2 ;;
    --cool) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; COOL=$2; shift 2 ;;
    --sample) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; SAMPLE=$2; shift 2 ;;
    --ambient) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; AMBIENT=$2; shift 2 ;;
    --pre) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; PRE=$2; shift 2 ;;
    --preset) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; PRESET=$2; shift 2 ;;
    --env-profile) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; ENV_PROFILE=$2; shift 2 ;;
    --host) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; HOST_ARG=$2; shift 2 ;;
    --power-source) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; POWER_SOURCE=$2; shift 2 ;;
    --power-log) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; POWER_LOG=$2; shift 2 ;;
    --expected-driver-cdhash) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; EXPECTED_DRIVER_CDHASH=$2; shift 2 ;;
    --continuous-seconds) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; CONTINUOUS_SECONDS=$2; shift 2 ;;
    --continuous-command) (( $# > 1 )) || { print -u2 "$1 needs a value"; exit 2 }; CONTINUOUS_COMMAND=$2; shift 2 ;;
    --manage-agents) MANAGE_AGENTS=1; shift ;;
    --screenshot) SCREENSHOT=1; shift ;;
    *=*) ENVS+=("$1"); shift ;;
    *) print -u2 "unknown argument: $1"; exit 2 ;;
  esac
done

case $PRESET in
  1024x768|a-768)
    PRESET=1024x768
    PRESET_FILE=UserSettings.json.bench-1024
    DEFAULT_EXPECT_RENDER=1024x768
    ;;
  1024x724-q3|b-724|1024x724)
    PRESET=1024x724-q3
    PRESET_FILE=UserSettings.json.bench-1024x724-caihong
    DEFAULT_EXPECT_RENDER=1024x724
    ;;
  *)
    print -u2 "unknown --preset: $PRESET (expected 1024x768 or 1024x724-q3)"; exit 2
    ;;
esac

case $ENV_PROFILE in
  unplugged-ambient|cooler-or-ac) ;;
  *)
    print -u2 "unknown --env-profile: $ENV_PROFILE (expected unplugged-ambient or cooler-or-ac)"; exit 2
    ;;
esac
case $POWER_SOURCE in
  input-meter|external-meter|battery-proxy|unknown) ;;
  *) print -u2 "unknown --power-source: $POWER_SOURCE (expected input-meter, external-meter, battery-proxy, or unknown)"; exit 2 ;;
esac
if [[ -n $POWER_LOG && ! -s $POWER_LOG ]]; then
  print -u2 "--power-log is missing or empty: $POWER_LOG"
  exit 2
fi
CONTINUOUS=0
if [[ -n $CONTINUOUS_COMMAND || $CONTINUOUS_SECONDS != 0 ]]; then
  [[ -n $CONTINUOUS_COMMAND && $CONTINUOUS_SECONDS == <-> && $CONTINUOUS_SECONDS -gt 0 ]] || {
    print -u2 '--continuous-seconds and --continuous-command must be supplied together'; exit 2
  }
  CONTINUOUS=1
fi

EXPECT_RENDER_EFFECTIVE=${EXPECT_RENDER:-$DEFAULT_EXPECT_RENDER}
PROF_ATS=(${(on)PROF_ATS})

if [[ -z $HOST_ARG ]]; then
  for f in tablet_ed25519 known_hosts tablet-account tablet-address; do
    [[ -r $SSHDIR/$f ]] || { print -u2 "$SSHDIR/$f is missing; set UNIXNU_WORKSPACE to the checkout that has UniXNU/out/ssh"; exit 2 }
  done
  ADDR=$(<$SSHDIR/tablet-address)
  REMOTE="$(<$SSHDIR/tablet-account)@${TABLET_ADDR:-$ADDR}"
  HOST_KEY_ALIAS=$ADDR
else
  if [[ $HOST_ARG == *@* ]]; then
    REMOTE=$HOST_ARG
    HOST_PART=${HOST_ARG#*@}
  else
    if [[ -n ${TABLET_USER:-} ]]; then
      REMOTE="${TABLET_USER}@${HOST_ARG}"
    elif [[ -r $SSHDIR/tablet-account ]]; then
      REMOTE="$(<$SSHDIR/tablet-account)@${HOST_ARG}"
    else
      print -u2 "$SSHDIR/tablet-account is missing and TABLET_USER is unset; pass user@host to --host or set UNIXNU_WORKSPACE"; exit 2
    fi
    HOST_PART=$HOST_ARG
  fi
  if [[ -r $SSHDIR/tablet-address ]]; then
    HOST_KEY_ALIAS=$(<$SSHDIR/tablet-address)
  else
    HOST_KEY_ALIAS=$HOST_PART
  fi
fi

OUT=$ROOT/UniXNU/out/bench/$LABEL
[[ -e $OUT ]] && { print -u2 "$OUT exists; pick another label"; exit 2 }
mkdir -p $OUT

CTL=$(mktemp -d ${TMPDIR:-/tmp}/cp2077-ssh.XXXXXX) || exit 1
SSH_OPTS=()
[[ -r $SSHDIR/tablet_ed25519 ]] && SSH_OPTS+=(-i $SSHDIR/tablet_ed25519 -o IdentitiesOnly=yes)
[[ -r $SSHDIR/known_hosts ]] && SSH_OPTS+=(-o UserKnownHostsFile=$SSHDIR/known_hosts -o HostKeyAlias=$HOST_KEY_ALIAS -o StrictHostKeyChecking=yes)
SSH_OPTS+=(-o ConnectTimeout=8 -o BatchMode=yes -o ControlPath=$CTL/s)

t() {
  timeout ${TO:-60} ssh $SSH_OPTS $REMOTE "$@"
}

BENCH_AGENTS=(com.apple.duetexpertd com.apple.photoanalysisd com.apple.mediaanalysisd com.apple.siriinferenced
              com.apple.siriknowledged com.apple.siriactionsd com.apple.biomesyncd com.apple.ndoagent
              com.apple.amsengagementd com.apple.financed com.apple.triald)

SAMPLER=0
SWAPPED=0
AGENTS_STOPPED=0
CRASH_BEFORE=0
CRASH_DELTA=0
PRI48R_THREADS=0

stop_agents() {
  (( MANAGE_AGENTS )) || return 0
  AGENTS_STOPPED=1
  t "U=\$(id -u); for l in ${BENCH_AGENTS[*]}; do launchctl disable gui/\$U/\$l 2>/dev/null && d=disabled || d=FAIL; launchctl bootout gui/\$U/\$l 2>/dev/null && r=stopped || r=not-running; echo \"\$l \$d \$r\"; done" \
    > $OUT/agents-stop.log 2>&1 || true
  if grep -q 'FAIL' $OUT/agents-stop.log 2>/dev/null; then
    print -u2 'agent stop failed; refusing to start the benchmark'
    return 1
  fi
}

restore_agents() {
  (( AGENTS_STOPPED )) || return 0
  AGENTS_STOPPED=0
  t "U=\$(id -u); for l in ${BENCH_AGENTS[*]}; do launchctl enable gui/\$U/\$l 2>/dev/null && echo \"\$l enabled\" || echo \"\$l FAIL\"; done" \
    > $OUT/agents-restore.log 2>&1 || true
  print "agents-restore-OK" >> $OUT/telemetry.txt
}

stop_sampler() {
  (( SAMPLER )) || return 0
  t "touch /tmp/cp2077_stop_$LABEL"
  wait $SAMPLER
  SAMPLER=0
  t "rm -f /tmp/cp2077_stop_$LABEL"
}

# Cleanly stops Cyberpunk2077 avoiding SIGTERM-induced GameModWorker libc++abi abort
# (which spawns ReportCrashService + coresymbolicationd storms) and restores UserSettings.json.
stop_game() {
  (( SWAPPED )) || return 0
  SWAPPED=0
  local stop_out
  stop_out=$(t "osascript -e 'tell application \"Cyberpunk 2077\" to quit' >/dev/null 2>&1 || true; \
    pkill -INT -x Cyberpunk2077 2>/dev/null || true; \
    for i in 1 2 3 4 5 6 7 8 9 10; do pgrep -x Cyberpunk2077 >/dev/null || break; sleep 1; done; \
    if pgrep -x Cyberpunk2077 >/dev/null; then pkill -KILL -x Cyberpunk2077 2>/dev/null || true; sleep 1; fi; \
    cd \"$CDPR\" && cp -p UserSettings.json.bak-cd88bm UserSettings.json && cmp UserSettings.json UserSettings.json.bak-cd88bm && echo settings-cmp-OK")
  print -r -- "$stop_out" | tee -a $OUT/telemetry.txt
  local crash_after
  crash_after=$(t 'ls -1 "$HOME/Library/Logs/DiagnosticReports"/Cyberpunk2077* 2>/dev/null | wc -l | tr -d " "' 2>/dev/null || echo "$CRASH_BEFORE")
  if [[ $crash_after == <-> && $CRASH_BEFORE == <-> ]]; then
    CRASH_DELTA=$(( crash_after - CRASH_BEFORE ))
    (( CRASH_DELTA < 0 )) && CRASH_DELTA=0
  fi
  print "exit_clean=1 crash_reports_delta=$CRASH_DELTA" >> $OUT/telemetry.txt
}

finish() {
  local rc=$?
  trap - EXIT
  stop_game
  stop_sampler
  restore_agents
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

# Capture the display/compositor evidence required for a combination verdict.
# The binary P1DISP01 snapshot is redirected directly from ssh so command
# substitution cannot corrupt NUL bytes.
capture_display_snapshot() {
  local tag=${1:?snapshot tag}
  t "sysctl -n kern.unixnu_disp_diag 2>/dev/null > /tmp/cp2077_${LABEL}_${tag}_disp_diag.txt || true; \
      ps -axo pid,pcpu,rss,time,comm,args 2>/dev/null > /tmp/cp2077_${LABEL}_${tag}_ps.txt || true; \
      W=\$(pgrep -x WindowServer 2>/dev/null | head -1); \
      if [ -n \"\$W\" ]; then ps -M -p \"\$W\" 2>/dev/null > /tmp/cp2077_${LABEL}_ps_ws_threads.txt || true; fi"
  if [[ $tag == t1 ]]; then
    ssh $SSH_OPTS $REMOTE "sysctl -b kern.unixnu_p1disp01 2>/dev/null" > $OUT/p1disp01.bin 2>/dev/null || true
  fi
}

sample_threads() {
  local tag=${1:-mid}
  local raw
  raw=$(t "ps -M -p $PID 2>/dev/null || true")
  [[ -n $raw ]] || return 0
  print -r -- "$raw" > "$OUT/ps_threads_${tag}.txt"
  local pri48 rt_cnt
  pri48=$(print -r -- "$raw" | awk 'NR>1 && $6 == "48R" {c++} END {print c+0}')
  rt_cnt=$(print -r -- "$raw" | awk 'NR>1 && $6 ~ /^[0-9]+R$/ {c++} END {print c+0}')
  PRI48R_THREADS=$pri48
  print "threads_${tag} pri48r=${pri48} rt_threads=${rt_cnt}" >> $OUT/telemetry.txt
}

provision_preset() {
  t "cd \"$CDPR\" && cmp -s UserSettings.json UserSettings.json.bak-cd88bm" \
    || { print -u2 'UserSettings.json differs from .bak-cd88bm; not touching it'; return 1 }
  if [[ $PRESET == 1024x768 ]]; then
    t "cd \"$CDPR\" && test -s UserSettings.json.bench-1024" \
      || { print -u2 'UserSettings.json differs from .bak-cd88bm or bench-1024 missing; not touching it'; return 1 }
    return 0
  fi
  # Preset 1024x724-q3 (1024x724 / Low / FSR2 Quality 3 -> 512x362 internal)
  if t "cd \"$CDPR\" && test -s \"$PRESET_FILE\""; then
    return 0
  fi
  t "cd \"$CDPR\" && test -s UserSettings.json.bench-1024 && /usr/bin/python3 -c '
import json, pathlib
src = pathlib.Path(\"UserSettings.json.bench-1024\")
dst = pathlib.Path(\"$PRESET_FILE\")
doc = json.loads(src.read_text())
for grp in doc.get(\"data\", []):
    for opt in grp.get(\"options\", []):
        name = opt.get(\"name\", \"\")
        if name == \"Resolution\":
            opt[\"value\"] = \"1024x724\"
        elif name in (\"AMD_FSR2_Quality\", \"FSR2_Quality\", \"FSR_Quality\", \"ResolutionScalingQuality\", \"UpscalingQuality\"):
            opt[\"index\"] = 3
            if \"value\" in opt:
                opt[\"value\"] = \"Performance\"
        elif name in (\"GraphicsPresets\", \"QuickPreset\"):
            opt[\"value\"] = \"Low\"
dst.write_text(json.dumps(doc, indent=2) + \"\\n\")
'" || { print -u2 "preset $PRESET ($PRESET_FILE) missing and could not be derived from bench-1024"; return 1 }
}

if t 'pgrep -x Cyberpunk2077 >/dev/null'; then
  print -u2 'Cyberpunk2077 is already running on the tablet'; exit 1
fi
stop_agents || exit 1
t 'osascript -e "tell application \"Activity Monitor\" to quit" >/dev/null 2>&1; true'
if (( COOL > 0 )); then
  t 'nohup /usr/bin/caffeinate -d -t 1200 >/dev/null 2>&1 & echo $! > /tmp/cp2077_cool_caffeinate.pid'
  COOLED=0
  for i in {1..40}; do
    G=$(t "sysctl -n kern.unixnu_disp_diag | grep -E '^\[thermal\]'" | sed -E 's/.* gpu ([0-9.]+)\/.*/\1/')
    print "cooling: gpu=$G"
    if [[ -n $G ]] && (( G < COOL )); then
      COOLED=1
      break
    fi
    sleep 30
  done
  t 'kill $(cat /tmp/cp2077_cool_caffeinate.pid) 2>/dev/null; rm -f /tmp/cp2077_cool_caffeinate.pid'
  (( COOLED )) || { print -u2 "GPU did not cool below ${COOL} C within 20 minutes; refusing the run"; exit 1; }
fi
LOCKED=$(t "/usr/bin/python3 -c 'import ctypes,ctypes.util as u
cf=ctypes.cdll.LoadLibrary(u.find_library(\"CoreFoundation\")); cg=ctypes.cdll.LoadLibrary(u.find_library(\"CoreGraphics\"))
cg.CGSessionCopyCurrentDictionary.restype=ctypes.c_void_p; cf.CFCopyDescription.restype=ctypes.c_void_p
b=ctypes.create_string_buffer(8192); cf.CFStringGetCString(ctypes.c_void_p(cf.CFCopyDescription(ctypes.c_void_p(cg.CGSessionCopyCurrentDictionary()))),b,8192,0x08000100)
print(1 if b\"CGSSessionScreenIsLocked = 1\" in b.value else 0)'")
if [[ $LOCKED != 0 ]]; then
  print -u2 "the tablet session is locked (or the check failed: '$LOCKED'); unlock it and run again"; exit 1
fi
provision_preset || exit 1
SWAPPED=1
t "cd \"$CDPR\" && cp -p \"$PRESET_FILE\" UserSettings.json" || { print -u2 'could not set the benchmark settings'; exit 1 }
t '/usr/bin/caffeinate -u -t 2; sleep 5'
BEFORE=$(t "ls -1 \"$CDPR/benchmarkResults\" | sort | tail -1")
CRASH_BEFORE=$(t 'ls -1 "$HOME/Library/Logs/DiagnosticReports"/Cyberpunk2077* 2>/dev/null | wc -l | tr -d " "' 2>/dev/null || echo 0)
[[ -n $PRE ]] && { t "$PRE" || { print -u2 "the command before the run failed: $PRE"; exit 1 } }
{
  print "label=$LABEL envs=${ENVS[*]} prof_at=${PROF_ATS[*]} sample=$SAMPLE ambient=${AMBIENT:-unknown} pre=${PRE:-none}"
  print '== PRE'
  telemetry
  print '== SETUP'
  t 'uname -v; sysctl -n kern.bootargs; sysctl -n kern.unixnu_cpufreq'
  print '== META'
  print "preset=$PRESET"
  print "env_profile=$ENV_PROFILE"
  print "power_source=$POWER_SOURCE"
  print "load_mode=$([[ $CONTINUOUS == 1 ]] && print continuous || print benchmark)"
  print "manage_agents=$MANAGE_AGENTS"
  print "expect_render=$EXPECT_RENDER_EFFECTIVE"
} > $OUT/telemetry.txt

capture_display_snapshot t0

ENVSTR=
(( ${#ENVS} )) && ENVSTR=${(j: :)${(q)ENVS}}
GAME_ARGS='-benchmark -skipStartScreen'
(( CONTINUOUS )) && GAME_ARGS=''
PID=$(t "cd \"$GAME_DIR\" && nohup env $ENVSTR /usr/bin/caffeinate -d -i -u ./Cyberpunk2077 $GAME_ARGS \
  > /tmp/cp2077_$LABEL.log 2>&1 & sleep 3; pgrep -x Cyberpunk2077 | head -1")
[[ -n $PID ]] || { print -u2 'game did not start'; t "tail -20 /tmp/cp2077_$LABEL.log"; exit 1 }
print "started pid=$PID"
DRIVER_LINE=$(driver)
print "$DRIVER_LINE" >> $OUT/telemetry.txt
if [[ -n $EXPECTED_DRIVER_CDHASH && $DRIVER_LINE != *"CDHash=$EXPECTED_DRIVER_CDHASH"* ]]; then
  print -u2 "NativeMetal CDHash mismatch: expected $EXPECTED_DRIVER_CDHASH, got $DRIVER_LINE"
  exit 1
fi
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
capture_mid() {
  local elapsed_s=$1
  { print "== MID t=${elapsed_s}s"; driver; telemetry procs } >> $OUT/telemetry.txt
  sample_threads mid
  if (( SCREENSHOT )); then
    t "/usr/sbin/screencapture -x /tmp/cp2077_${LABEL}_mid.png 2>/dev/null || true"
  fi
  MID_DONE=1
}
if (( CONTINUOUS )); then
  print "continuous_seconds=$CONTINUOUS_SECONDS route_command_supplied=1" >> $OUT/telemetry.txt
  TO=$(( CONTINUOUS_SECONDS + 120 )) t "($CONTINUOUS_COMMAND) & route_pid=\$!; sleep $CONTINUOUS_SECONDS; kill -TERM \$route_pid 2>/dev/null || true; wait \$route_pid 2>/dev/null || true"
  RESULT_AT=$CONTINUOUS_SECONDS
  sleep 2
else
while true; do
  sleep 5
  ELAPSED=$(( SECONDS - START ))
  collect_capture
  if (( !ARMED && ${#PROF_ATS} && ELAPSED >= ${PROF_ATS[1]:-0} )); then
    t "rm -f /tmp/nm_prof_dump_$PID.txt; echo 100 > /tmp/nm_prof_trigger_$PID" && ARMED=$PROF_ATS[1] && shift PROF_ATS && print "P0-1 for ${ARMED}s armed at ${ELAPSED}s"
  fi
  if (( !MID_DONE && ELAPSED >= 85 )); then
    capture_mid $ELAPSED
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
fi
sleep 5
collect_capture
(( ARMED )) && print "P0-1 for ${ARMED}s was armed but never written"
(( ${#PROF_ATS} )) && print "never armed: P0-1 at ${PROF_ATS[*]}s"
if (( !MID_DONE )) && t "kill -0 $PID 2>/dev/null"; then
  capture_mid $(( SECONDS - START ))
fi
stop_sampler
{ print "== POST t=$(( SECONDS - START ))s"; telemetry procs } >> $OUT/telemetry.txt
capture_display_snapshot t1
stop_game
if (( SCREENSHOT )); then
  t "/usr/sbin/screencapture -x /tmp/cp2077_${LABEL}_post.png 2>/dev/null || true"
fi
SCP=(scp -q $SSH_OPTS)
if [[ -n ${LATEST:-} && ${LATEST:-} != $BEFORE ]]; then
  $SCP "$REMOTE:Library/Application\\ Support/CD\\ Projekt\\ Red/Cyberpunk\\ 2077/benchmarkResults/$LATEST/*" $OUT/
  print "result=$LATEST" >> $OUT/telemetry.txt
fi
$SCP "$REMOTE:/tmp/cp2077_$LABEL.log" $OUT/game.log 2>/dev/null
for tag in t0 t1; do
  $SCP "$REMOTE:/tmp/cp2077_${LABEL}_${tag}_disp_diag.txt" $OUT/${tag}_disp_diag.txt 2>/dev/null || true
  $SCP "$REMOTE:/tmp/cp2077_${LABEL}_${tag}_ps.txt" $OUT/${tag}_ps.txt 2>/dev/null || true
done
$SCP "$REMOTE:/tmp/cp2077_${LABEL}_ps_ws_threads.txt" $OUT/ps_ws_threads.txt 2>/dev/null || true
if [[ -n $POWER_LOG ]]; then
  cp -p $POWER_LOG $OUT/power.log
fi
if (( SCREENSHOT )); then
  $SCP "$REMOTE:/tmp/cp2077_${LABEL}_mid.png" $OUT/screen-mid.png 2>/dev/null || true
  $SCP "$REMOTE:/tmp/cp2077_${LABEL}_post.png" $OUT/screen-post.png 2>/dev/null || true
  t "rm -f /tmp/cp2077_${LABEL}_mid.png /tmp/cp2077_${LABEL}_post.png" 2>/dev/null || true
fi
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
RENDER_MISMATCH=0
if (( ! CONTINUOUS )) && ! grep -q "render ${EXPECT_RENDER_EFFECTIVE}," $OUT/summary.txt 2>/dev/null; then
  print "RENDER-MISMATCH (expected ${EXPECT_RENDER_EFFECTIVE})"
  RENDER_MISMATCH=1
fi
python3 - "$OUT" "$LABEL" "$PRESET" "$ENV_PROFILE" "$MANAGE_AGENTS" "$EXPECT_RENDER_EFFECTIVE" "${AMBIENT:-}" "$PRI48R_THREADS" "$CRASH_DELTA" "$RENDER_MISMATCH" "${LATEST:-}" "$POWER_SOURCE" "$POWER_LOG" "$CONTINUOUS" "$CONTINUOUS_SECONDS" <<'PY'
import json, re, sys
from pathlib import Path
out = Path(sys.argv[1])
telem = (out / "telemetry.txt").read_text(errors="replace") if (out / "telemetry.txt").is_file() else ""
m = re.search(r"^driver\s+CDHash=([0-9a-fA-F]+)", telem, re.M)
cdhash = m.group(1) if m else None
meta = {
    "label": sys.argv[2],
    "preset": sys.argv[3],
    "env_profile": sys.argv[4],
    "manage_agents": bool(int(sys.argv[5])),
    "expect_render": sys.argv[6],
    "ambient_c": sys.argv[7] or None,
    "driver_cdhash": cdhash,
    "pri48r_threads": int(sys.argv[8]),
    "crash_reports_delta": int(sys.argv[9]),
    "render_mismatch": bool(int(sys.argv[10])),
    "result_dir": sys.argv[11] or None,
    "power_source": sys.argv[12],
    "power_log": "power.log" if (out / "power.log").is_file() else None,
    "load_mode": "continuous" if bool(int(sys.argv[14])) else "benchmark",
    "continuous_seconds": int(sys.argv[15]),
}
(out / "run_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
if meta["load_mode"] == "continuous":
    (out / "meta.json").write_text(json.dumps({"label": meta["label"], "wall_dt_s": meta["continuous_seconds"]}, indent=2) + "\n")
PY
