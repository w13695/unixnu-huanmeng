#!/bin/zsh
# sheng_power_probe.sh <label> [--seconds <N>] [--interval <S>] [--wakeups]
#
# Read-only power, frequency, thermal, and wakeup sampler for sheng over SSH.
# Records periodic samples from kern.unixnu_charger_diag, kern.unixnu_cpufreq,
# kern.unixnu_disp_diag, pmset, and optional top idle wakeups into
# UniXNU/out/bench/power-<label>/ (git-ignored) and prints a concise summary.
set -u
HERE=${0:A:h}
ROOT=${HERE:h:h}
SSHDIR=$ROOT/UniXNU/out/ssh
LABEL=${1:?usage: sheng_power_probe.sh <label> [--seconds 30] [--interval 5] [--wakeups]}
shift
SECONDS_TOTAL=30
INTERVAL=5
WAKEUPS=0
while (( $# )); do
  case $1 in
    --seconds) SECONDS_TOTAL=$2; shift 2 ;;
    --interval) INTERVAL=$2; shift 2 ;;
    --wakeups) WAKEUPS=1; shift ;;
    *) print -u2 "unknown argument: $1"; exit 2 ;;
  esac
done

OUT=$ROOT/UniXNU/out/bench/power-$LABEL
[[ -e $OUT ]] && { print -u2 "$OUT exists; pick another label"; exit 2 }
mkdir -p "$OUT"

t() {
  timeout ${TO:-30} ssh -i "$SSHDIR/tablet_ed25519" -o IdentitiesOnly=yes \
    -o UserKnownHostsFile="$SSHDIR/known_hosts" -o HostKeyAlias="$(<"$SSHDIR/tablet-address")" -o StrictHostKeyChecking=yes -o ConnectTimeout=8 \
    -o BatchMode=yes "$(<"$SSHDIR/tablet-account")@${TABLET_ADDR:-$(<"$SSHDIR/tablet-address")}" "$@"
}

COUNT=$(( SECONDS_TOTAL / INTERVAL ))
(( COUNT < 1 )) && COUNT=1
LOG="$OUT/samples.txt"
: > "$LOG"

{
  print "== META label=$LABEL seconds=$SECONDS_TOTAL interval=$INTERVAL"
  t 'pmset -g | grep -E "^ (sleep|displaysleep|powernap|tcpkeepalive|lowpowermode|SleepDisabled)" || true; sysctl -n kern.unixnu_pm_settings; ifconfig awdl0 2>/dev/null | head -1 || true'
} >> "$LOG"

# Run the entire sampling loop inside a single persistent SSH session so per-sample
# Ed25519 KEX handshakes do not spike d1 inside the 8-16 ms cpufreq window. The processes each sample starts still do: busy_pm,
# cpu_busy_pm and the votes of one window read high on a still desktop. The gov10s line (10 s means) does not depend on them.
TO=$(( SECONDS_TOTAL + 60 )) t "sh -c '
  i=0
  while [ \$i -le $COUNT ]; do
    echo \"== SAMPLE \$i t=\$(( i * $INTERVAL ))s\"
    sysctl -n kern.unixnu_charger_diag | head -2
    sysctl -n kern.unixnu_cpufreq
    sysctl -n kern.unixnu_disp_diag | grep -E \"^\\[(disp clock|gpu dcvs|gpu ifpc|thermal|thermal lmh|sleep|pen|cpu wake|cpu psci|backlight bl_en|disp standby|disp intf|disp dsi0|disp dsi1|disp pm)\\]\"
    if [ \$i -lt $COUNT ]; then sleep $INTERVAL; fi
    i=\$(( i + 1 ))
  done
'" >> "$LOG"

{
  print "== AWDL_LOG"
  t 'sysctl -n kern.unixnu_wifi_log 2>/dev/null | grep -E "awdl|panel" | tail -12 || true'
} >> "$LOG"

if (( WAKEUPS )); then
  {
    print "== WAKEUPS"
    t 'top -l 2 -s 5 -n 20 -o idlew -stats pid,command,cpu,idlew,power | awk "/^Processes:/{n++} n==2"'
  } >> "$LOG"
fi

python3 - "$LOG" <<'PY'
import re, sys

text = open(sys.argv[1]).read()
samples = text.split("== SAMPLE ")[1:]
mvs, mas, mws, temps, cycs = [], [], [], [], []
d0s, d1s, d2s, l3s, mems = [], [], [], [], []
seqs, times_s, pens, panel_offs, gpu_lvls, gpu_busys, gpu_ts, cpu36_ts = [], [], [], [], [], [], [], []
ifpc_off, ifpc_on, ifpc_fw, ifpc_fr, ifpc_pauses, ifpc_resumes, ifpc_states = [], [], [], [], [], [], []
psci_pd, psci_att, psci_inl, psci_err, psci_mig, psci_skt, psci_sks = [], [], [], [], [], [], []
psci_meta = ""
rec_masks, panel_parks, spi_masks = [], [], []
bl_en_line, disp_standby_line, disp_pm_line = "", "", ""
gov10s_line = ""
g1s, g2s = [], []

for s in samples:
    m = re.search(r"t=(\d+)s", s)
    if m: times_s.append(int(m.group(1)))
    m = re.search(r"battery:.*?mv=(\d+)\s+ma=(-?\d+)\s+temp=(\d+).*?cyc=(\d+)", s)
    if m:
        mv, ma, temp, cyc = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        mvs.append(mv); mas.append(ma); temps.append(temp / 100.0); cycs.append(cyc)
        mws.append(mv * abs(ma) / 1000.0)
    m = re.search(r"battery-raw:.*?g1=(\d+)/\d+\s+g2=(\d+)/\d+", s)
    if m:
        g1s.append(int(m.group(1)) / 1000.0)
        g2s.append(int(m.group(2)) / 1000.0)
    m = re.search(r"sequence=(\d+).*?panel_off=(\d+)(?:.*?rec_mask=(0x[0-9a-f]+))?(?:.*?panel_park=(\d+))?", s)
    if m:
        seqs.append(int(m.group(1))); panel_offs.append(int(m.group(2)))
        if m.group(3): rec_masks.append(m.group(3))
        if m.group(4): panel_parks.append(int(m.group(4)))
    m = re.search(r"\[cpu wake\].*?spi_mask=(0x[0-9a-f]+)", s)
    if m: spi_masks.append(m.group(1))
    m = re.search(r"^(gov10s [^\n]+)", s, re.M)
    if m: gov10s_line = m.group(1)
    m = re.search(r"(\[backlight bl_en\] [^\n]+)", s)
    if m: bl_en_line = m.group(1)
    m = re.search(r"(\[disp standby\] [^\n]+)", s)
    if m: disp_standby_line = m.group(1)
    m = re.search(r"(\[disp pm\] [^\n]+)", s)
    if m: disp_pm_line = m.group(1)
    for pat, arr in [
        (r"d0 .*?state_khz=(\d+)", d0s),
        (r"d1 .*?state_khz=(\d+)", d1s),
        (r"d2 .*?state_khz=(\d+)", d2s),
        (r"l3 .*?vote_khz=(\d+)", l3s),
    ]:
        m = re.search(pat, s)
        if m: arr.append(int(m.group(1)) / 1000.0)
    m = re.search(r"mem_bcm .*?tier=(\d+)", s)
    if m:
        mems.append(int(m.group(1)))
    m = re.search(r"\[gpu dcvs\] level=(\d+).*?busy=(\d+)%", s)
    if m:
        gpu_lvls.append(int(m.group(1))); gpu_busys.append(int(m.group(2)))
    m = re.search(r"\[gpu ifpc\] en=(\d+) active=(\d+) gx=0x[0-9a-f]+ off=(\d+) on=(\d+) fw=(\d+) fr=(\d+)(?:.*?pauses=(\d+) resumes=(\d+))?", s)
    if m and int(m.group(1)) == 1:
        ifpc_states.append(int(m.group(2)))
        ifpc_off.append(int(m.group(3))); ifpc_on.append(int(m.group(4)))
        ifpc_fw.append(int(m.group(5))); ifpc_fr.append(int(m.group(6)))
        if m.group(7) is not None:
            ifpc_pauses.append(int(m.group(7))); ifpc_resumes.append(int(m.group(8)))
    m = re.search(r"\[cpu psci\] mode=(\d+) ready=(\d+) (?:park=(\S+) )?(?:probe_rc|entry)=(\S+) att=(\d+) pd=(\d+) inl=(\d+) err=(\d+) last=(-?\d+) mig=(\d+) skt=(\d+) sks=(\d+) gicr=(\d+) \| pd_cpu=(\S+)", s)
    if m:
        park_part = f" park={m.group(3)}" if m.group(3) else ""
        psci_meta = f"mode={m.group(1)} ready={m.group(2)}{park_part} entry={m.group(4)} last={m.group(9)} gicr={m.group(13)} pd_cpu={m.group(14)}"
        psci_att.append(int(m.group(5))); psci_pd.append(int(m.group(6))); psci_inl.append(int(m.group(7)))
        psci_err.append(int(m.group(8))); psci_mig.append(int(m.group(10))); psci_skt.append(int(m.group(11))); psci_sks.append(int(m.group(12)))
    m = re.search(r"\[thermal\] .*?cpu3-6 ([0-9.]+)/.*?gpu ([0-9.]+)/", s)
    if m:
        cpu36_ts.append(float(m.group(1))); gpu_ts.append(float(m.group(2)))
    m = re.search(r"\[pen\] .*?other=(\d+)", s)
    if m:
        pens.append(int(m.group(1)))

def avg(xs): return sum(xs) / len(xs) if xs else 0.0
dt = (times_s[-1] - times_s[0]) if len(times_s) >= 2 and times_s[-1] > times_s[0] else 1
seq_hz = (seqs[-1] - seqs[0]) / dt if len(seqs) >= 2 else 0.0
pen_hz = (pens[-1] - pens[0]) / dt if len(pens) >= 2 else 0.0
mah_drop = ((g1s[0] + g2s[0]) - (g1s[-1] + g2s[-1])) if len(g1s) >= 2 else 0.0
mem_str = f"mem_tier={min(mems)}..{max(mems)}" if mems else "mem_tier=?"
cyc_str = f"cyc={len(set(cycs))}({cycs[0]}..{cycs[-1]})" if cycs else "cyc=0"

print(f"Power summary ({len(samples)} samples over {dt}s, panel_off={panel_offs}, {cyc_str}):")
if mws:
    print(f"  Battery : avg {avg(mws)/1000:.3f} W (min {min(mws)/1000:.3f} / max {max(mws)/1000:.3f} W) | avg {avg(mas):.0f} mA @ {avg(mvs):.0f} mV | bat {avg(temps):.1f} C | dMah={mah_drop:.1f}")
if d0s:
    park_str = f" | rec={sorted(set(rec_masks))} park={sorted(set(panel_parks))} spi={sorted(set(spi_masks))}" if rec_masks else ""
    print(f"  CPU/L3  : d0={avg(d0s):.0f} MHz, d1={avg(d1s):.0f} MHz, d2={avg(d2s):.0f} MHz, L3={avg(l3s):.0f} MHz, {mem_str} | cpufreq poll={seq_hz:.1f} Hz{park_str}")
if gpu_lvls:
    if gov10s_line: print(f"  10s mean: {gov10s_line[7:]}")
    print(f"  GPU/Thm : level={min(gpu_lvls)}..{max(gpu_lvls)} busy={avg(gpu_busys):.1f}% | gpu={avg(gpu_ts):.1f} C, cpu3-6={avg(cpu36_ts):.1f} C | pen_other={pen_hz:.2f}/s")
if len(ifpc_off) >= 2:
    doff = ifpc_off[-1] - ifpc_off[0]; don = ifpc_on[-1] - ifpc_on[0]
    pct_off = (100.0 * doff / (doff + don)) if (doff + don) > 0 else 0.0
    pstr = f" pauses=+{ifpc_pauses[-1]-ifpc_pauses[0]} resumes=+{ifpc_resumes[-1]-ifpc_resumes[0]}" if len(ifpc_pauses) >= 2 else ""
    print(f"  GPU IFPC: state={ifpc_states} gx_off={pct_off:.1f}% ({doff}/{doff+don} ticks) | fw=+{ifpc_fw[-1]-ifpc_fw[0]} fr=+{ifpc_fr[-1]-ifpc_fr[0]}{pstr}")
if len(psci_att) >= 2:
    print(f"  CPU PSCI: {psci_meta} | +att={psci_att[-1]-psci_att[0]} +pd={psci_pd[-1]-psci_pd[0]} +inl={psci_inl[-1]-psci_inl[0]} +err={psci_err[-1]-psci_err[0]} +mig={psci_mig[-1]-psci_mig[0]} +skt={psci_skt[-1]-psci_skt[0]} +sks={psci_sks[-1]-psci_sks[0]}")
if bl_en_line:
    print(f"  Backlgt : {bl_en_line}")
if disp_standby_line:
    print(f"  DispStb : {disp_standby_line}")
if disp_pm_line:
    print(f"  DispPM  : {disp_pm_line}")
PY
