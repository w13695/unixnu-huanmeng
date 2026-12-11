#!/bin/zsh
# sheng_sleep_power_test.sh — Track 2A platform-sleep battery drain & wake continuity harness
#
# Usage:
#   sheng_sleep_power_test.sh start <label>
#       Capture pre-sleep battery/gauge/diag/WindowServer snapshot into
#       UniXNU/out/bench/sleep-<label>/pre.txt (read-only on tablet).
#   sheng_sleep_power_test.sh finish <label>
#       After waking the tablet (lid/power key), capture post.txt, verify sleep count
#       incremented and WindowServer PID survived, and compute average sleep wattage.
#   sheng_sleep_power_test.sh watch <label> [--sleepnow] [--max-wait <S>]
#       Capture pre.txt, wait for SSH to drop (optionally triggering `pmset sleepnow` if
#       --sleepnow is passed), then poll until the tablet wakes, measure Wi-Fi/SSH
#       reconnect latency, capture post.txt, and print the sleep drain report.
#   sheng_sleep_power_test.sh parse <pre.txt> <post.txt>
#       Offline parser verification mode (no SSH / no tablet access).
set -u
HERE=${0:A:h}
ROOT=${HERE:h:h}
SSHDIR=$ROOT/UniXNU/out/ssh

usage() {
  print -u2 "usage:"
  print -u2 "  $0 start <label>"
  print -u2 "  $0 finish <label>"
  print -u2 "  $0 watch <label> [--sleepnow] [--max-wait 3600]"
  print -u2 "  $0 parse <pre.txt> <post.txt>"
  exit 2
}

(( $# >= 2 )) || usage
CMD=$1
shift

t() {
  timeout ${TO:-15} ssh -i "$SSHDIR/tablet_ed25519" -o IdentitiesOnly=yes \
    -o UserKnownHostsFile="$SSHDIR/known_hosts" -o HostKeyAlias="$(<"$SSHDIR/tablet-address")" -o StrictHostKeyChecking=yes -o ConnectTimeout=5 \
    -o BatchMode=yes "$(<"$SSHDIR/tablet-account")@${TABLET_ADDR:-$(<"$SSHDIR/tablet-address")}" "$@"
}

capture_snapshot() {
  local phase=$1 out_file=$2
  local host_epoch=$(date +%s)
  {
    print "== PHASE $phase host_epoch=$host_epoch"
    t '
      echo "tablet_epoch=$(date +%s)"
      echo "ws_pid=$(pgrep -x WindowServer 2>/dev/null | head -1 || echo 0)"
      echo "== CHARGER"
      sysctl -n kern.unixnu_charger_diag
      echo "== DISP_DIAG"
      sysctl -n kern.unixnu_disp_diag | grep -E "^\[(disp clock|sleep|cpu wake|cpu psci|gpu ifpc|thermal|backlight bl_en|disp standby|disp intf|disp dsi0|disp dsi1|disp pm)\]" || true
      echo "== PMSET_STATS"
      pmset -g stats 2>/dev/null || true
      echo "== PMSET_CUSTOM"
      pmset -g custom 2>/dev/null || true
      echo "== PMSET_ASSERTIONS"
      pmset -g assertions 2>/dev/null | head -40 || true
      echo "== PM_SETTINGS"
      sysctl -n kern.unixnu_pm_settings 2>/dev/null || true
    '
  } > "$out_file"
}

parse_report() {
  local pre_file=$1 post_file=$2 reconnect_ms=${3:-0}
  python3 - "$pre_file" "$post_file" "$reconnect_ms" <<'PY'
import re, sys

def parse_file(path):
    text = open(path).read()
    d = {}
    m = re.search(r"host_epoch=(\d+)", text)
    if m: d["host_epoch"] = int(m.group(1))
    m = re.search(r"tablet_epoch=(\d+)", text)
    if m: d["tablet_epoch"] = int(m.group(1))
    m = re.search(r"ws_pid=(\d+)", text)
    if m: d["ws_pid"] = int(m.group(1))
    m = re.search(r"battery:.*?soc=(\d+).*?mv=(\d+)\s+ma=(-?\d+)\s+temp=(\d+).*?cyc=(\d+)", text)
    if not m:
        # Fallback if field order differs slightly
        m_mv = re.search(r"battery:.*?mv=(\d+)\s+ma=(-?\d+)\s+temp=(\d+)", text)
        m_soc = re.search(r"battery:.*?(?:soc|cap)=(\d+)", text)
        if m_mv:
            d["mv"] = int(m_mv.group(1))
            d["ma"] = int(m_mv.group(2))
            d["temp_c"] = int(m_mv.group(3)) / 100.0
        if m_soc:
            d["soc"] = int(m_soc.group(1))
    else:
        d["soc"] = int(m.group(1))
        d["mv"] = int(m.group(2))
        d["ma"] = int(m.group(3))
        d["temp_c"] = int(m.group(4)) / 100.0
        d["cyc"] = int(m.group(5))
    m = re.search(r"battery-raw:.*?g1=(\d+)/(\d+)\s+g2=(\d+)/(\d+)", text)
    if m:
        d["g1_mah"] = int(m.group(1)) / 1000.0
        d["g1_full_mah"] = int(m.group(2)) / 1000.0
        d["g2_mah"] = int(m.group(3)) / 1000.0
        d["g2_full_mah"] = int(m.group(4)) / 1000.0
        d["total_mah"] = d["g1_mah"] + d["g2_mah"]
    m = re.search(r"\[sleep\] stage=(-?\d+) sleeps=(\d+) lid=(\d+) pwr=(\d+) will=(\d+) woke=(\d+)", text)
    if m:
        d["sleep_stage"] = int(m.group(1))
        d["sleeps"] = int(m.group(2))
        d["lid_wakes"] = int(m.group(3))
        d["pwr_wakes"] = int(m.group(4))
        d["will"] = int(m.group(5))
        d["woke"] = int(m.group(6))
    m = re.search(r"\[disp clock\] uptime_us=(\d+)", text)
    if m: d["uptime_us"] = int(m.group(1))
    m = re.search(r"(\[backlight bl_en\] [^\n]+)", text)
    if m: d["bl_en"] = m.group(1)
    m = re.search(r"(\[disp standby\] [^\n]+)", text)
    if m: d["disp_standby"] = m.group(1)
    m = re.search(r"PreventUserIdleSystemSleep\s+(\d+)", text)
    if m: d["prevent_sys_sleep"] = int(m.group(1))
    return d

pre = parse_file(sys.argv[1])
post = parse_file(sys.argv[2])
reconnect_ms = int(sys.argv[3])

dt_s = post.get("host_epoch", 0) - pre.get("host_epoch", 0)
if dt_s <= 0:
    dt_s = post.get("tablet_epoch", 0) - pre.get("tablet_epoch", 0)
if dt_s <= 0:
    print("FAIL: non-positive elapsed duration between pre and post snapshots", file=sys.stderr)
    sys.exit(1)

avg_mv = 0.5 * (pre.get("mv", 0) + post.get("mv", 0))
delta_mah = pre.get("total_mah", 0.0) - post.get("total_mah", 0.0)
p_sleep_w = (delta_mah * avg_mv) / (1000000.0 * (dt_s / 3600.0)) if (avg_mv > 0 and dt_s > 0) else 0.0
drain_pct_hr = ((pre.get("soc", 0) - post.get("soc", 0)) / (dt_s / 3600.0)) if ("soc" in pre and "soc" in post) else 0.0
dsleeps = post.get("sleeps", 0) - pre.get("sleeps", 0)
dlid = post.get("lid_wakes", 0) - pre.get("lid_wakes", 0)
dpwr = post.get("pwr_wakes", 0) - pre.get("pwr_wakes", 0)
dwoke = post.get("woke", 0) - pre.get("woke", 0)
ws_ok = (pre.get("ws_pid", 0) > 0 and pre.get("ws_pid") == post.get("ws_pid"))

print(f"Platform-sleep summary (elapsed {dt_s}s = {dt_s/60.0:.2f} min):")
print(f"  SleepCnt : +sleeps={dsleeps} (+lid={dlid} +pwr={dpwr} +woke={dwoke}) | WindowServer PID {pre.get('ws_pid')} -> {post.get('ws_pid')} ({'OK' if ws_ok else 'CHANGED!'})")
if "total_mah" in pre and "total_mah" in post:
    print(f"  Battery  : {pre['total_mah']:.1f} -> {post['total_mah']:.1f} mAh (delta {delta_mah:+.2f} mAh) | avg {avg_mv:.0f} mV | P_sleep = {p_sleep_w:.3f} W")
if "soc" in pre and "soc" in post:
    print(f"  SOC/Temp : {pre['soc']}% -> {post['soc']}% ({drain_pct_hr:.2f}%/hr) | temp {pre.get('temp_c', 0.0):.1f} -> {post.get('temp_c', 0.0):.1f} C")
if reconnect_ms > 0:
    print(f"  Reconnect: Wi-Fi/SSH ready in {reconnect_ms} ms")
if "bl_en" in post:
    print(f"  Backlight: {post['bl_en']}")
if "disp_standby" in post:
    print(f"  DispStb  : {post['disp_standby']}")
if dsleeps <= 0:
    print("  WARNING  : [sleep] sleeps count did NOT increment — tablet may not have entered platform-sleep!", file=sys.stderr)
PY
}

case "$CMD" in
  parse)
    (( $# == 2 )) || usage
    parse_report "$1" "$2" 0
    ;;
  start)
    LABEL=$1
    OUT=$ROOT/UniXNU/out/bench/sleep-$LABEL
    [[ -e $OUT ]] && { print -u2 "$OUT exists; pick another label"; exit 2 }
    mkdir -p "$OUT"
    capture_snapshot pre "$OUT/pre.txt" || { print -u2 "failed to capture pre-sleep snapshot"; exit 1 }
    print "Captured pre-sleep snapshot: $OUT/pre.txt"
    grep -E "(battery:|battery-raw:|\[sleep\]|ws_pid=|PreventUserIdleSystemSleep)" "$OUT/pre.txt" || true
    print "Now put the tablet into platform-sleep (lid / power button / pmset sleepnow), wait 15-30 min, wake it, then run:"
    print "  $0 finish $LABEL"
    ;;
  finish)
    LABEL=$1
    OUT=$ROOT/UniXNU/out/bench/sleep-$LABEL
    [[ -f $OUT/pre.txt ]] || { print -u2 "missing $OUT/pre.txt; run '$0 start $LABEL' first"; exit 2 }
    capture_snapshot post "$OUT/post.txt" || { print -u2 "failed to capture post-sleep snapshot"; exit 1 }
    parse_report "$OUT/pre.txt" "$OUT/post.txt" 0 | tee "$OUT/summary.txt"
    ;;
  watch)
    LABEL=$1
    shift
    SLEEPNOW=0
    MAX_WAIT=3600
    while (( $# )); do
      case $1 in
        --sleepnow) SLEEPNOW=1; shift ;;
        --max-wait) MAX_WAIT=$2; shift 2 ;;
        *) print -u2 "unknown argument: $1"; exit 2 ;;
      esac
    done
    OUT=$ROOT/UniXNU/out/bench/sleep-$LABEL
    [[ -e $OUT ]] && { print -u2 "$OUT exists; pick another label"; exit 2 }
    mkdir -p "$OUT"
    capture_snapshot pre "$OUT/pre.txt" || { print -u2 "failed to capture pre-sleep snapshot"; exit 1 }
    print "Captured pre-sleep snapshot: $OUT/pre.txt"
    if (( SLEEPNOW )); then
      print "Triggering detached 'pmset sleepnow' in 2s..."
      t "nohup sh -c 'sleep 2; pmset sleepnow' >/dev/null 2>&1 &" || true
    else
      print "Waiting for tablet to enter platform-sleep (SSH drop)..."
    fi
    slept=0
    for (( i = 0; i < 60; i++ )); do
      if ! TO=4 t 'true' >/dev/null 2>&1; then
        slept=1
        print "SSH dropped at $(date +%H:%M:%S) — tablet asleep. Waiting for wake (up to ${MAX_WAIT}s)..."
        break
      fi
      sleep 2
    done
    if (( ! slept )); then
      print -u2 "WARNING: SSH never dropped within 120s (sleep may have been blocked by an assertion)"
    fi
    elapsed=0
    while (( elapsed < MAX_WAIT )); do
      t0_ms=$(python3 -c 'import time; print(int(time.time()*1000))')
      if TO=4 t 'true' >/dev/null 2>&1; then
        t1_ms=$(python3 -c 'import time; print(int(time.time()*1000))')
        recon_ms=$(( t1_ms - t0_ms ))
        print "Tablet reachable at $(date +%H:%M:%S); capturing post-sleep snapshot..."
        capture_snapshot post "$OUT/post.txt" || { print -u2 "failed to capture post-sleep snapshot"; exit 1 }
        parse_report "$OUT/pre.txt" "$OUT/post.txt" "$recon_ms" | tee "$OUT/summary.txt"
        exit 0
      fi
      sleep 2
      elapsed=$(( elapsed + 2 ))
    done
    print -u2 "Timed out waiting for tablet wake after ${MAX_WAIT}s"
    exit 1
    ;;
  *)
    usage
    ;;
esac
