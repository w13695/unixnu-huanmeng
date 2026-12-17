#!/usr/bin/env python3
"""Multi-source telemetry analyzer, strict A/B guard, and bottleneck classifier for sheng perf-suite.

Pure Python 3 standard library only. Parses and correlates:
  - CP2077 frames.csv + summary.json (via scripts/nm-perf/parse_cp2077_frames.py)
  - samples.txt (CPU/GPU clocks, gov10s, LMh clipping, mem_bcm want/cap/clamps/fails, battery W, temps)
  - p01-*.txt (NativeMetal P0-1 pass breakdown, deferred flag, queueing vs exec latency, W64 heavy passes)
  - p1disp01.bin (GopFramebuffer P1DISP01 binary latch ring: 120 Hz hit rate, >8.3 / >16.7 / >33.3 ms)
  - disp_diag (t0/t1_disp_diag.txt or disp_diag.txt: [mfb lag], waits>=8ms, Method 21 publish(), faults)
  - cpufreq (kern.unixnu_cpufreq standalone or in telemetry/samples)
  - ps -M thread priority snapshots (detecting PRI 48R non-WS submit executor & PRI 79R WS offload)
  - WindowServer logs / process snapshots (errors, GPU faults, ReportCrashService noise)
  - nm-gpubench JSON and desktop_interaction_bench.js JSON

Strict A/B guard rejects mismatched env_profile, preset/render, or driver_cdhash (unless --allow-driver-change).
Reports contain labels and figures only (zero absolute local paths, zero LAN IPs).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import re
import struct
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
NM_PERF_DIR = SCRIPT_DIR.parent / 'nm-perf'


def _load_nm_perf(module_name: str):
    path = NM_PERF_DIR / f'{module_name}.py'
    spec = importlib.util.spec_from_file_location(f'_nm_perf_{module_name}', path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'Unable to load {path}')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_frames_mod = _load_nm_perf('parse_cp2077_frames')
_samples_mod = _load_nm_perf('parse_cp2077_samples')
_prof_mod = _load_nm_perf('parse_nm_prof')
_nm120_mod = _load_nm_perf('parse_nm_120hz')
_compare_mod = _load_nm_perf('cp2077_compare')

P1DISP_HDR = struct.Struct('<8sIIQII')
P1DISP_REC = struct.Struct('<QQQQIIIHBB')


def parse_p1disp01_extended(blob: bytes, t0_us: int = 0, t1_us: int = 0) -> dict[str, Any]:
    """Extend parse_nm_120hz.parse_p1disp01 with 120 Hz hit rate and >8.3 / >16.7 / >33.3 ms buckets."""
    base = _nm120_mod.parse_p1disp01(blob, t0_us=t0_us, t1_us=t1_us)
    if not base.get('present'):
        return base

    _, _, rec_size, _, rec_count, _ = P1DISP_HDR.unpack_from(blob, 0)
    avail = min(rec_count, (len(blob) - P1DISP_HDR.size) // P1DISP_REC.size)
    timestamps = []
    offset = P1DISP_HDR.size
    for _ in range(avail):
        latch_us = P1DISP_REC.unpack_from(blob, offset)[0]
        offset += rec_size
        if latch_us == 0:
            continue
        if t0_us and latch_us < t0_us:
            continue
        if t1_us and latch_us > t1_us:
            continue
        timestamps.append(latch_us)
    timestamps.sort()
    all_dt = [(timestamps[i] - timestamps[i - 1]) / 1000.0 for i in range(1, len(timestamps))
              if timestamps[i] > timestamps[i - 1]]
    active_dt = [dt for dt in all_dt if dt < 250.0]
    sample = active_dt if active_dt else all_dt
    denom = len(sample)
    if denom == 0:
        base.update({
            'hit_120hz_pct': 0.0,
            'over_8p3ms_pct': 0.0,
            'over_16p7ms_pct': 0.0,
            'over_33p3ms_pct': 0.0,
            'over_16p7ms_count': 0,
            'over_33p3ms_count': 0,
        })
        return base

    # 120 Hz frame slot is 8.333 ms; <= 9.5 ms counts as hitting 120 Hz pacing (allowing jitter <1.2 ms).
    hit_120 = sum(1 for dt in sample if dt <= 9.5)
    over_8p3 = sum(1 for dt in sample if dt > 8.333)
    over_16p7 = sum(1 for dt in sample if dt > 16.7)
    over_33p3 = sum(1 for dt in sample if dt > 33.3)
    base.update({
        'hit_120hz_pct': round(100.0 * hit_120 / denom, 2),
        'over_8p3ms_pct': round(100.0 * over_8p3 / denom, 2),
        'over_16p7ms_pct': round(100.0 * over_16p7 / denom, 2),
        'over_33p3ms_pct': round(100.0 * over_33p3 / denom, 2),
        'over_16p7ms_count': over_16p7,
        'over_33p3ms_count': over_33p3,
    })
    return base


def parse_ps_threads(text: str) -> dict[str, Any]:
    """Parse macOS `ps -M` output (USER PID TT %CPU STAT PRI STIME UTIME COMMAND)."""
    threads = []
    pri48r = 0
    pri79r = 0
    rt_count = 0
    max_pri = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('USER ') or line.startswith('PID '):
            continue
        parts = line.split()
        if len(parts) < 6:
            continue
        # Find the PRI token (e.g. '48R', '79R', '31T', '47T', '4')
        pri_tok = None
        cpu_val = 0.0
        for idx, tok in enumerate(parts):
            if idx >= 2 and re.fullmatch(r'\d+[RTFB]?', tok) and (
                idx == 5 or (idx > 0 and re.fullmatch(r'[RSTUIZD][+<NsLl]*', parts[idx - 1]))
            ):
                pri_tok = tok
                break
        if pri_tok is None and len(parts) >= 6 and re.fullmatch(r'\d+[RTFB]?', parts[5]):
            pri_tok = parts[5]
        if pri_tok is None:
            continue
        try:
            cpu_val = float(parts[3])
        except (ValueError, IndexError):
            cpu_val = 0.0
        m_num = re.match(r'^(\d+)([RTFB]?)$', pri_tok)
        pri_num = int(m_num.group(1)) if m_num else 0
        pri_cls = m_num.group(2) if m_num else ''
        max_pri = max(max_pri, pri_num)
        if pri_cls == 'R':
            rt_count += 1
        if pri_tok == '48R':
            pri48r += 1
        if pri_tok == '79R':
            pri79r += 1
        threads.append({'pri': pri_tok, 'pri_num': pri_num, 'is_rt': pri_cls == 'R', 'pcpu': cpu_val})
    return {
        'thread_count': len(threads),
        'rt_threads': rt_count,
        'pri48r_count': pri48r,
        'pri79r_count': pri79r,
        'max_pri': max_pri,
        'top_pcpu': round(max((t['pcpu'] for t in threads), default=0.0), 1),
    }


def parse_windowserver_and_faults(run_dir: Path, disp_texts: list[str], telemetry_text: str) -> dict[str, Any]:
    """Scan WindowServer logs, disp_diag, and telemetry for GPU faults, CB errors, and crash storms."""
    ws_errors = []
    gpu_fault_reset = 0
    context_faults = 0
    smmu_faults = 0
    report_crash_cpu = 0.0
    crash_reports_delta = 0

    for txt in disp_texts + [telemetry_text]:
        if not txt:
            continue
        for m in re.finditer(r'\bgpu_fault_reset[=:\s]+(\d+)', txt):
            gpu_fault_reset = max(gpu_fault_reset, int(m.group(1)))
        for m in re.finditer(r'\bContextFaultCount[=:\s]+(\d+)', txt):
            context_faults = max(context_faults, int(m.group(1)))
        for m in re.finditer(r'\bsmmu[_ ]?fault[s]?[=:\s]+(\d+)', txt, re.I):
            smmu_faults = max(smmu_faults, int(m.group(1)))
        for m in re.finditer(r'^\s*([0-9.]+)\s+.*(?:ReportCrashService|coresymbolicationd)', txt, re.M):
            report_crash_cpu = max(report_crash_cpu, float(m.group(1)))
        m_cd = re.search(r'\bcrash_reports_delta=(\d+)', txt)
        if m_cd:
            crash_reports_delta = max(crash_reports_delta, int(m_cd.group(1)))

    for fname in ('windowserver.log', 'windowserver_errors.txt', 'ws_log.txt', 'game.log'):
        fpath = run_dir / fname
        if not fpath.is_file():
            continue
        text = fpath.read_text(errors='replace')
        for line in text.splitlines():
            low = line.lower()
            if any(k in low for k in (
                'command buffer failed', 'completion failed', 'gpu_fault_reset',
                'contextfault', 'smmu fault', 'mtlcommandbuffererror', 'gpu hang',
                'execution of the command buffer was aborted',
            )):
                ws_errors.append(f'{fname}: {line.strip()[:160]}')

    return {
        'windowserver_error_count': len(ws_errors),
        'windowserver_errors_sample': ws_errors[:10],
        'gpu_fault_reset': gpu_fault_reset,
        'context_fault_count': context_faults,
        'smmu_fault_count': smmu_faults,
        'report_crash_max_pcpu': round(report_crash_cpu, 1),
        'crash_reports_delta': crash_reports_delta,
    }


def parse_cpufreq_snapshot(text: str) -> dict[str, Any]:
    """Parse standalone `kern.unixnu_cpufreq` output."""
    if not text.strip():
        return {}
    out: dict[str, Any] = {'domains': {}}
    for dom in ('d0', 'd1', 'd2'):
        m = re.search(rf'^{dom}\b.*?state_khz=(\d+).*?vote_khz=(\d+)(?:.*?busy_pm=(\d+))?', text, re.M)
        if m:
            out['domains'][dom] = {
                'state_mhz': round(int(m.group(1)) / 1000.0, 1),
                'vote_mhz': round(int(m.group(2)) / 1000.0, 1),
                'busy_pct': round(int(m.group(3)) / 10.0, 1) if m.group(3) else None,
            }
    m_bcm = re.search(r'^mem_bcm\b.*?tier=(\d+)(?:.*?want=(\d+)\s+cap=(\d+)\s+clamps=(\d+)\s+fails=(\d+))?', text, re.M)
    if m_bcm:
        out['mem_bcm'] = {'tier': int(m_bcm.group(1))}
        if m_bcm.group(2) is not None:
            out['mem_bcm'].update({
                'want': int(m_bcm.group(2)),
                'cap': int(m_bcm.group(3)),
                'clamps': int(m_bcm.group(4)),
                'fails': int(m_bcm.group(5)),
            })
    m_gov = re.search(r'^gov10s mhz=([\d/]+) top_pct=([\d/]+) cpu_mean_pm=([\d,]+)', text, re.M)
    if m_gov:
        mhz = [int(x) for x in m_gov.group(1).split('/')]
        top = [int(x) for x in m_gov.group(2).split('/')]
        busy = [round(int(x) / 10.0, 1) for x in m_gov.group(3).split(',')]
        out['gov10s'] = {'mhz': mhz, 'top_pct': top, 'cpu_busy_pct': busy}
    return out


def parse_run_directory(run_dir: Path) -> dict[str, Any]:
    """Parse every available telemetry artifact inside a run directory."""
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise FileNotFoundError(f'Run directory not found: {run_dir.name}')

    telem_text = (run_dir / 'telemetry.txt').read_text(errors='replace') if (run_dir / 'telemetry.txt').is_file() else ''
    meta_doc: dict[str, Any] = {}
    for mf in ('run_meta.json', 'meta.json'):
        mp = run_dir / mf
        if mp.is_file():
            try:
                loaded = json.loads(mp.read_text(errors='replace'))
                if isinstance(loaded, dict):
                    meta_doc.update(loaded)
            except (OSError, ValueError):
                pass

    cp_meta = _compare_mod.read_run_meta(run_dir)
    env_profile = meta_doc.get('env_profile') or cp_meta.get('env_profile')
    preset = meta_doc.get('preset') or cp_meta.get('preset')
    driver_cdhash = meta_doc.get('driver_cdhash') or cp_meta.get('driver_cdhash')
    label = meta_doc.get('label') or run_dir.name

    # 1. CP2077 frames.csv + summary.json
    cp2077_frames = None
    if (run_dir / 'frames.csv').is_file() and (run_dir / 'summary.json').is_file():
        try:
            cp2077_frames = _frames_mod.summarise(run_dir)
        except (OSError, ValueError, KeyError):
            cp2077_frames = None
    render_size = cp2077_frames['render'] if cp2077_frames else meta_doc.get('expect_render')

    # 2. samples.txt
    samples_summary = None
    samples_path = run_dir / 'samples.txt'
    if samples_path.is_file():
        try:
            samples_summary = _samples_mod.summarise_samples(samples_path.read_text(errors='replace'))
        except (OSError, ValueError):
            samples_summary = None

    # 3. P0-1 profiler captures (p01-*.txt or p01.txt)
    p01_captures = {}
    for p01_path in sorted(list(run_dir.glob('p01-*.txt')) + ([run_dir / 'p01.txt'] if (run_dir / 'p01.txt').is_file() else [])):
        try:
            cap = _prof_mod.parse_dump(p01_path.read_text(errors='replace'))
            attr = _prof_mod.attribute(cap)
            p01_captures[p01_path.stem] = attr
        except (OSError, ValueError):
            continue

    # 4. disp_diag & P1DISP01 binary latch ring
    disp_texts = []
    t0_path, t1_path, single_disp = run_dir / 't0_disp_diag.txt', run_dir / 't1_disp_diag.txt', run_dir / 'disp_diag.txt'
    t0_diag = _nm120_mod.parse_disp_diag(t0_path.read_text(errors='replace')) if t0_path.is_file() else None
    t1_diag = _nm120_mod.parse_disp_diag(t1_path.read_text(errors='replace')) if t1_path.is_file() else None
    if t0_path.is_file():
        disp_texts.append(t0_path.read_text(errors='replace'))
    if t1_path.is_file():
        disp_texts.append(t1_path.read_text(errors='replace'))
    if single_disp.is_file():
        s_txt = single_disp.read_text(errors='replace')
        disp_texts.append(s_txt)
        if t1_diag is None:
            t1_diag = _nm120_mod.parse_disp_diag(s_txt)

    disp_deltas = None
    if t0_diag is not None and t1_diag is not None:
        wall_dt = float(meta_doc.get('wall_dt_s') or meta_doc.get('duration_s') or 15.0)
        disp_deltas = _nm120_mod.compute_deltas(t0_diag, t1_diag, wall_dt)
        # Also extract waits>=8ms delta & publish share %
        w0 = t0_diag.get('direct_scanout', {}).get('waits>=8ms', 0)
        w1 = t1_diag.get('direct_scanout', {}).get('waits>=8ms', 0)
        disp_deltas['waits_ge_8ms_delta'] = max(0, w1 - w0)
        tot_us = disp_deltas.get('adreno_submit_lock_mean_us', 0.0)
        pub_us = disp_deltas.get('adreno_submit_publish_mean_us', 0.0)
        disp_deltas['publish_share_pct'] = round(100.0 * pub_us / tot_us, 1) if tot_us > 0 else 0.0
    elif t1_diag is not None:
        su = t1_diag.get('submit_us', {})
        su_tot = su.get('total', 0)
        su_pub = su.get('publish', su.get('maint', 0))
        lag = t1_diag.get('mfb_lag', {})
        lag_known = sum(v for k, v in lag.items() if k != 'unk')
        bin0_pct = round(100.0 * lag.get('0', 0) / lag_known, 2) if lag_known else 0.0
        disp_deltas = {
            'mfb_lag_delta': lag,
            'mfb_lag_bin0_pct': bin0_pct,
            'waits_ge_8ms_delta': t1_diag.get('direct_scanout', {}).get('waits>=8ms', 0),
            'adreno_submit_lock_mean_us': round(su_tot / su['n'], 2) if su.get('n') else 0.0,
            'adreno_submit_publish_mean_us': round(su_pub / su['n'], 2) if su.get('n') else 0.0,
            'publish_share_pct': round(100.0 * su_pub / su_tot, 1) if su_tot else 0.0,
            'gpu_dcvs_t1': t1_diag.get('gpu_dcvs', {}),
        }

    p1disp = None
    for p1_name in ('p1disp01.bin', 'kernel.phase1.display.bin'):
        p1_path = run_dir / p1_name
        if p1_path.is_file():
            t0_u = t0_diag.get('uptime_us', 0) if t0_diag else 0
            t1_u = t1_diag.get('uptime_us', 0) if t1_diag else 0
            p1disp = parse_p1disp01_extended(p1_path.read_bytes(), t0_us=t0_u, t1_us=t1_u)
            break

    # 5. WindowServer CPU% (t0_ps.txt + t1_ps.txt)
    ws_cpu_pct = None
    if (run_dir / 't0_ps.txt').is_file() and (run_dir / 't1_ps.txt').is_file():
        ws0 = _nm120_mod.parse_windowserver_ps((run_dir / 't0_ps.txt').read_text(errors='replace'))
        ws1 = _nm120_mod.parse_windowserver_ps((run_dir / 't1_ps.txt').read_text(errors='replace'))
        dt_s = (disp_deltas or {}).get('window_dt_s', 0.0)
        if ws0 and ws1 and ws0.get('pid') == ws1.get('pid') and dt_s > 0:
            ws_cpu_pct = round(100.0 * max(0.0, ws1['cpu_time_s'] - ws0['cpu_time_s']) / dt_s, 2)
        elif ws1:
            ws_cpu_pct = round(float(ws1.get('snapshot_pcpu', 0.0)), 2)

    # 6. ps -M thread priority captures
    threads: dict[str, Any] = {}
    for ps_path in sorted(run_dir.glob('ps_*threads*.txt')):
        threads[ps_path.stem] = parse_ps_threads(ps_path.read_text(errors='replace'))
    if (run_dir / 'ps_m.txt').is_file():
        threads['ps_m'] = parse_ps_threads((run_dir / 'ps_m.txt').read_text(errors='replace'))

    # 7. cpufreq snapshot
    cpufreq = None
    if (run_dir / 'cpufreq.txt').is_file():
        cpufreq = parse_cpufreq_snapshot((run_dir / 'cpufreq.txt').read_text(errors='replace'))
    elif telem_text:
        setup_sec = telem_text.partition('== SETUP')[2].partition('\n== ')[0]
        parsed_cf = parse_cpufreq_snapshot(setup_sec)
        if parsed_cf.get('domains') or parsed_cf.get('mem_bcm'):
            cpufreq = parsed_cf

    # 8. Faults / WindowServer errors / crash storms
    health = parse_windowserver_and_faults(run_dir, disp_texts, telem_text)
    if meta_doc.get('crash_reports_delta'):
        health['crash_reports_delta'] = max(health['crash_reports_delta'], int(meta_doc['crash_reports_delta']))

    # 9. Optional gpubench / desktop bench JSON
    gpubench = None
    for gp in ('gpubench.json', 'nm_gpubench.json', 'round_1.json'):
        if (run_dir / gp).is_file():
            try:
                gpubench = json.loads((run_dir / gp).read_text(errors='replace'))
                break
            except (OSError, ValueError):
                pass
    desktop_bench = None
    if (run_dir / 'desktop_bench.json').is_file():
        try:
            desktop_bench = json.loads((run_dir / 'desktop_bench.json').read_text(errors='replace'))
        except (OSError, ValueError):
            pass

    start_temps = _compare_mod.read_start_temps(run_dir)
    parsed: dict[str, Any] = {
        'label': label,
        'meta': {
            'env_profile': env_profile,
            'preset': preset,
            'render': render_size,
            'driver_cdhash': driver_cdhash,
            'pri48r_threads': cp_meta.get('pri48r_threads'),
            'suite': meta_doc.get('suite'),
            'scene': meta_doc.get('scene'),
        },
        'start_temps': start_temps,
        'cp2077': cp2077_frames,
        'samples': samples_summary,
        'p01': p01_captures,
        'p1disp01': p1disp,
        'disp_diag': disp_deltas,
        'windowserver_cpu_pct': ws_cpu_pct,
        'threads': threads,
        'cpufreq': cpufreq,
        'health': health,
        'gpubench': gpubench,
        'desktop_bench': desktop_bench,
    }
    parsed['bottlenecks'] = classify_bottlenecks(parsed)
    return parsed


def classify_bottlenecks(parsed: dict[str, Any]) -> list[dict[str, str]]:
    """Classify dominant bottlenecks & gate blockers from multi-source telemetry."""
    findings: list[dict[str, str]] = []
    health = parsed.get('health') or {}
    if (
        health.get('gpu_fault_reset', 0) > 0
        or health.get('context_fault_count', 0) > 0
        or health.get('smmu_fault_count', 0) > 0
        or health.get('windowserver_error_count', 0) > 0
    ):
        findings.append({
            'category': 'FAULT_OR_ERROR_GATE',
            'severity': 'CRITICAL',
            'evidence': (
                f"gpu_fault_reset={health.get('gpu_fault_reset', 0)}, "
                f"ContextFaultCount={health.get('context_fault_count', 0)}, "
                f"smmu_faults={health.get('smmu_fault_count', 0)}, "
                f"ws_errors={health.get('windowserver_error_count', 0)}"
            ),
            'recommendation': 'BLOCK MERGE: resolve GPU/SMMU fault or WindowServer CB error before performance tuning.',
        })

    if health.get('crash_reports_delta', 0) > 0 or health.get('report_crash_max_pcpu', 0.0) >= 25.0:
        findings.append({
            'category': 'CRASH_NOISE_STORM',
            'severity': 'HIGH',
            'evidence': (
                f"crash_reports_delta={health.get('crash_reports_delta', 0)}, "
                f"ReportCrash/coresymbolicationd max %CPU={health.get('report_crash_max_pcpu', 0.0)}"
            ),
            'recommendation': 'Verify clean SIGINT/SIGKILL exit path in cp2077_bench.sh and check disabled.plist background agents.',
        })

    # Desktop / Display pacing diagnostics
    p1 = parsed.get('p1disp01') or {}
    dd = parsed.get('disp_diag') or {}
    if p1.get('present') and p1.get('window_records', 0) >= 2:
        hit120 = p1.get('hit_120hz_pct', 0.0)
        over16 = p1.get('over_16p7ms_pct', 0.0)
        over33_cnt = p1.get('over_33p3ms_count', 0)
        if over33_cnt > 0 or hit120 < 80.0 or over16 > 5.0:
            ws_cpu = parsed.get('windowserver_cpu_pct')
            pub_pct = dd.get('publish_share_pct', 0.0)
            ws_threads = next((v for k, v in (parsed.get('threads') or {}).items() if 'ws' in k.lower()), None)
            missing_79r = ws_threads is not None and ws_threads.get('pri79r_count', 0) == 0
            if (dd.get('mfb_lag_bin0_pct', 100.0) < 85.0) or pub_pct >= 60.0 or missing_79r or (ws_cpu is not None and ws_cpu >= 50.0):
                findings.append({
                    'category': 'DESKTOP_WS_SUBMIT_BOTTLENECK',
                    'severity': 'HIGH',
                    'evidence': (
                        f"120Hz hit={hit120}%, >16.7ms={over16}%, >33.3ms_cnt={over33_cnt}, "
                        f"mfb_bin0={dd.get('mfb_lag_bin0_pct', 'n/a')}%, publish_share={pub_pct}%, "
                        f"WS_CPU={ws_cpu if ws_cpu is not None else 'n/a'}%"
                    ),
                    'recommendation': 'Verify NativeMetal PR #75 (PRI 79R finishExternalUpdate async offload + <32K px TILE6_3) and Adreno740 publish() overhead.',
                })
            else:
                findings.append({
                    'category': 'GPU_COLD_WAKE_OR_DCVS_LAG',
                    'severity': 'HIGH',
                    'evidence': (
                        f"120Hz hit={hit120}%, >16.7ms={over16}%, >33.3ms_cnt={over33_cnt}, "
                        f"interval_p99={p1.get('interval_p99_ms', 0.0)}ms"
                    ),
                    'recommendation': 'Enable UniXNU-sheng Wave 1B GPU highRateAnim + IFPC pause + 50us cold-wake jump and CPU uiDeadlineBoost.',
                })

    # Thermal / LMh & mem_bcm diagnostics
    samp = parsed.get('samples') or {}
    lmh_pct = samp.get('lmh_clipped_pct')
    cpu7_max = samp.get('cpu7_c_max')
    gpu_max = samp.get('gpu_c_max')
    therm_cap = samp.get('therm_cap_delta')
    if (
        (isinstance(lmh_pct, (int, float)) and lmh_pct >= 20.0)
        or (isinstance(cpu7_max, (int, float)) and cpu7_max >= 90.0)
        or (isinstance(gpu_max, (int, float)) and gpu_max >= 86.0)
        or (isinstance(therm_cap, (int, float)) and therm_cap >= 20)
    ):
        findings.append({
            'category': 'THERMAL_LMH_CLIFF',
            'severity': 'HIGH',
            'evidence': f"lmh_clipped={lmh_pct}%, cpu7_max={cpu7_max}C, gpu_max={gpu_max}C, therm_cap_delta={therm_cap}",
            'recommendation': 'Apply Wave 3 CPU-GPU joint thermal budget (smooth d1/d2 ceiling before 94C LMh cliff) and verify env_profile.',
        })

    bcm_votes = samp.get('mem_bcm_votes')
    if isinstance(bcm_votes, dict) and (bcm_votes.get('clamps_delta', 0) > 0 or bcm_votes.get('fails_delta', 0) > 0):
        findings.append({
            'category': 'MEM_BCM_BANDWIDTH_CLAMP',
            'severity': 'MEDIUM',
            'evidence': f"mem_bcm clamps_delta={bcm_votes.get('clamps_delta')}, fails_delta={bcm_votes.get('fails_delta')}, want={bcm_votes.get('want')}, cap={bcm_votes.get('cap')}",
            'recommendation': 'Investigate Wave 3 mem_bcm Tier 2 clamping/failure to preserve DDR/LLCC bandwidth.',
        })

    # CP2077 CPU submit / thread priority / GPU busy diagnostics
    cp = parsed.get('cp2077') or {}
    pri48r = parsed.get('meta', {}).get('pri48r_threads')
    for tinfo in (parsed.get('threads') or {}).values():
        if pri48r is None:
            pri48r = tinfo.get('pri48r_count')
        else:
            pri48r = max(pri48r, tinfo.get('pri48r_count', 0))
    gpu_busy = samp.get('gpu_busy')
    if cp:
        if pri48r == 0 or (isinstance(gpu_busy, (int, float)) and gpu_busy < 80.0 and cp.get('avg_fps', 0.0) < 30.0):
            findings.append({
                'category': 'CPU_SUBMIT_OR_PRIORITY_STARVATION',
                'severity': 'HIGH',
                'evidence': f"avg_fps={cp.get('avg_fps')}, pri48r_threads={pri48r}, gpu_busy={gpu_busy}%",
                'recommendation': 'Verify NativeMetal PR #74 non-WindowServer PRI 48R submit executor, lock-free prepare_batch_impl, and -O3 PM4.',
            })

    # P0-1 GPU pass attribution diagnostics
    for cap_name, attr in (parsed.get('p01') or {}).items():
        tot_us = float(attr.get('total_us') or 0.0)
        if tot_us <= 0.0:
            continue
        kinds = attr.get('kinds') or {}
        sys_share = 100.0 * (kinds.get('SYS+LRZ', 0.0) + kinds.get('SYSMEM', 0.0)) / tot_us
        cs_share = 100.0 * (kinds.get('COMPUTE', 0.0) + kinds.get('CS_IND', 0.0)) / tot_us
        w64_top = [row['sig'] for row in (attr.get('top') or [])[:5] if 'W64' in row.get('sig', '')]
        if sys_share >= 40.0:
            findings.append({
                'category': 'GPU_SYS_LRZ_DOMINANT',
                'severity': 'MEDIUM',
                'evidence': f"{cap_name}: SYS+LRZ/SYSMEM={sys_share:.1f}% of GPU time; top W64 passes={len(w64_top)}",
                'recommendation': 'Target Wave 1/2 wave128 conversion, 12-slot LRZ preservation, gl_FragDepth LRZ keep-alive, and A740 preamble/predication.',
            })
        if cs_share >= 30.0:
            findings.append({
                'category': 'GPU_COMPUTE_INDIRECT_DOMINANT',
                'severity': 'MEDIUM',
                'evidence': f"{cap_name}: COMPUTE+CS_IND={cs_share:.1f}% of GPU time",
                'recommendation': 'Target Wave 1/2 ARGBUF_TP_PTR, _gpuUboStageBo, and CS_IND barrier / INDIRECT_READ tuning.',
            })
        if not attr.get('deferred', False):
            findings.append({
                'category': 'P01_SERIALIZED_CAPTURE',
                'severity': 'INFO',
                'evidence': f"{cap_name}: deferred=0 (blocking wait per submit distorts GPU idle gap)",
                'recommendation': 'Recapture P0-1 on 1c59d40+ build with deferred non-serialized frame correlation.',
            })

    if not findings:
        ev = []
        if cp:
            ev.append(f"CP2077 avg_fps={cp.get('avg_fps')} (target >=30.0)")
        if p1.get('present'):
            ev.append(f"120Hz hit={p1.get('hit_120hz_pct')}%, >33.3ms_cnt={p1.get('over_33p3ms_count', 0)}")
        findings.append({
            'category': 'HEALTHY_NO_BLOCKERS',
            'severity': 'INFO',
            'evidence': '; '.join(ev) if ev else 'No faults or bottleneck triggers fired.',
            'recommendation': 'Proceed to next planned wave or expand coverage.',
        })
    return findings


def check_ab_guard(parsed_a: dict[str, Any], parsed_b: dict[str, Any], allow_driver_change: bool = False) -> dict[str, Any]:
    """Strict A/B guard enforcing env_profile, preset/render, and driver_cdhash consistency."""
    ma, mb = parsed_a.get('meta') or {}, parsed_b.get('meta') or {}
    reasons = []

    ep_a, ep_b = ma.get('env_profile'), mb.get('env_profile')
    if ep_a != ep_b and (ep_a is not None or ep_b is not None):
        reasons.append(f"env_profile mismatch: {ep_a or 'unspecified'} vs {ep_b or 'unspecified'}")
        return {'passed': False, 'verdict': 'refused (env_profile)', 'reasons': reasons}

    pr_a, pr_b = ma.get('preset'), mb.get('preset')
    if pr_a != pr_b and (pr_a is not None or pr_b is not None):
        reasons.append(f"preset mismatch: {pr_a or 'unspecified'} vs {pr_b or 'unspecified'}")
        return {'passed': False, 'verdict': 'refused (preset)', 'reasons': reasons}

    rn_a, rn_b = ma.get('render'), mb.get('render')
    if rn_a != rn_b and rn_a is not None and rn_b is not None:
        reasons.append(f"render mismatch: {rn_a} vs {rn_b}")
        return {'passed': False, 'verdict': 'refused (render)', 'reasons': reasons}

    cd_a, cd_b = ma.get('driver_cdhash'), mb.get('driver_cdhash')
    if not allow_driver_change and cd_a != cd_b and (cd_a is not None or cd_b is not None):
        reasons.append(
            f"driver_cdhash mismatch: {cd_a or 'unspecified'} vs {cd_b or 'unspecified'} "
            "(pass --allow-driver-change for cross-build A/B)"
        )
        return {'passed': False, 'verdict': 'refused (driver_cdhash)', 'reasons': reasons}

    return {'passed': True, 'verdict': 'compatible', 'reasons': []}


def compare_two_runs(dir_a: Path, dir_b: Path, allow_driver_change: bool = False) -> dict[str, Any]:
    """Compare two run directories with strict A/B guards and structured deltas."""
    pa = parse_run_directory(dir_a)
    pb = parse_run_directory(dir_b)
    guard = check_ab_guard(pa, pb, allow_driver_change=allow_driver_change)
    deltas: dict[str, Any] = {}

    if guard['passed']:
        if pa.get('cp2077') and pb.get('cp2077'):
            ca, cb = pa['cp2077'], pb['cp2077']
            deltas['cp2077'] = {}
            for k in ('avg_fps', 'low1_fps', 'tail_fps', 'p50_ms', 'p95_ms', 'p99_ms', 'over33_pct', 'over50_pct'):
                va, vb = float(ca[k]), float(cb[k])
                diff = round(vb - va, 2)
                pct = round(100.0 * diff / va, 2) if abs(va) > 1e-6 else None
                deltas['cp2077'][k] = {'a': va, 'b': vb, 'delta': diff, 'pct': pct}
        if (pa.get('p1disp01') or {}).get('present') and (pb.get('p1disp01') or {}).get('present'):
            da, db = pa['p1disp01'], pb['p1disp01']
            deltas['p1disp01'] = {}
            for k in ('confirmed_fps', 'hit_120hz_pct', 'interval_p50_ms', 'interval_p95_ms', 'interval_p99_ms',
                      'over_16p7ms_pct', 'over_33p3ms_count'):
                va, vb = float(da.get(k, 0.0)), float(db.get(k, 0.0))
                deltas['p1disp01'][k] = {'a': va, 'b': vb, 'delta': round(vb - va, 3)}
        if pa.get('windowserver_cpu_pct') is not None and pb.get('windowserver_cpu_pct') is not None:
            va, vb = float(pa['windowserver_cpu_pct']), float(pb['windowserver_cpu_pct'])
            deltas['windowserver_cpu_pct'] = {'a': va, 'b': vb, 'delta': round(vb - va, 2)}

    return {
        'run_a': pa,
        'run_b': pb,
        'guard': guard,
        'deltas': deltas,
    }


def render_single_markdown(parsed: dict[str, Any]) -> str:
    m = parsed['meta']
    lines = [
        f"# Performance Run Attribution — `{parsed['label']}`",
        '',
        f"- **env_profile**: `{m.get('env_profile') or 'unspecified'}` | "
        f"**preset**: `{m.get('preset') or 'unspecified'}` | "
        f"**render**: `{m.get('render') or 'unspecified'}` | "
        f"**driver_cdhash**: `{m.get('driver_cdhash') or 'unspecified'}`",
    ]
    st = parsed.get('start_temps') or {}
    if any(v is not None for v in st.values()):
        lines.append(
            f"- **Start temps**: GPU `{st.get('gpu')} C`, CPU7 `{st.get('cpu7')} C`, Battery `{st.get('battery')} C`"
        )
    lines.append('')

    cp = parsed.get('cp2077')
    if cp:
        lines += [
            '## Cyberpunk 2077 Frame Metrics',
            '',
            '| Metric | Value |',
            '|---|---:|',
            f"| Avg / Min / Max FPS | `{cp['avg_fps']}` / `{cp['min_fps']}` / `{cp['max_fps']}` |",
            f"| 1% Low / Tail FPS | `{cp['low1_fps']}` / `{cp['tail_fps']}` |",
            f"| P50 / P95 / P99 (ms) | `{cp['p50_ms']}` / `{cp['p95_ms']}` / `{cp['p99_ms']}` |",
            f"| >33.3 ms / >50 ms (%) | `{cp['over33_pct']}%` / `{cp['over50_pct']}%` |",
            f"| 8-Slice FPS | `{cp['slices']}` |",
            '',
        ]

    p1 = parsed.get('p1disp01')
    if p1 and p1.get('present'):
        lines += [
            '## Display & 120 Hz Pacing (`P1DISP01`)',
            '',
            '| Metric | Value |',
            '|---|---:|',
            f"| Confirmed FPS / 1% Low | `{p1.get('confirmed_fps')}` / `{p1.get('fps_1pct_low')}` |",
            f"| 120 Hz Hit Rate (<=9.5 ms) | `{p1.get('hit_120hz_pct')}%` |",
            f"| Interval P50 / P95 / P99 (ms) | `{p1.get('interval_p50_ms')}` / `{p1.get('interval_p95_ms')}` / `{p1.get('interval_p99_ms')}` |",
            f"| >8.3 ms / >16.7 ms / >33.3 ms | `{p1.get('over_8p3ms_pct')}%` / `{p1.get('over_16p7ms_pct')}%` / `{p1.get('over_33p3ms_pct')}%` (`{p1.get('over_33p3ms_count')}` frames) |",
            '',
        ]

    dd = parsed.get('disp_diag')
    if dd:
        lines += [
            '## Display & Adreno KMD Telemetry',
            '',
            f"- `[mfb lag] bin0`: `{dd.get('mfb_lag_bin0_pct', 'n/a')}%` | `waits>=8ms`: `{dd.get('waits_ge_8ms_delta', 'n/a')}` | "
            f"`submit_lock_mean`: `{dd.get('adreno_submit_lock_mean_us', 'n/a')} us` (`publish()` share `{dd.get('publish_share_pct', 'n/a')}%`)",
        ]
        if parsed.get('windowserver_cpu_pct') is not None:
            lines.append(f"- `WindowServer` CPU: `{parsed['windowserver_cpu_pct']}%`")
        lines.append('')

    samp = parsed.get('samples')
    if samp:
        lines += [
            '## Thermal, Frequency & `mem_bcm` Samples',
            '',
            f"- Samples: `{samp.get('samples')}` | `d1_mhz`: `{samp.get('d1_mhz')}` | `d2_mhz`: `{samp.get('d2_mhz')}`",
            f"- `lmh_clipped_pct`: `{samp.get('lmh_clipped_pct')}` | `gpu_busy`: `{samp.get('gpu_busy')}%` | "
            f"`gpu_c_max`: `{samp.get('gpu_c_max')} C` | `cpu7_c_max`: `{samp.get('cpu7_c_max')} C` | `battery_w`: `{samp.get('battery_w')} W`",
            f"- `mem_bcm_tier`: `{samp.get('mem_bcm_tier')}` | `mem_bcm_votes`: `{samp.get('mem_bcm_votes')}`",
            '',
        ]

    if parsed.get('threads'):
        lines += ['## Thread Priorities (`ps -M`)', '']
        for name, tinfo in parsed['threads'].items():
            lines.append(
                f"- `{name}`: threads=`{tinfo['thread_count']}`, RT=`{tinfo['rt_threads']}`, "
                f"PRI 48R=`{tinfo['pri48r_count']}`, PRI 79R=`{tinfo['pri79r_count']}`, max_pri=`{tinfo['max_pri']}`"
            )
        lines.append('')

    if parsed.get('p01'):
        lines += ['## NativeMetal P0-1 Pass Attribution', '']
        for cap_name, attr in parsed['p01'].items():
            lines.append(
                f"- `{cap_name}`: `{attr['submits']}` submits, `{attr['frames']}` frames, "
                f"deferred=`{attr['deferred']}`, total=`{attr['total_us'] / 1000.0:.2f} ms`, kinds=`{attr['kinds']}`"
            )
        lines.append('')

    h = parsed['health']
    lines += [
        '## Stability & Fault Health',
        '',
        f"- `gpu_fault_reset={h['gpu_fault_reset']}` | `ContextFaultCount={h['context_fault_count']}` | "
        f"`smmu_faults={h['smmu_fault_count']}` | `ws_errors={h['windowserver_error_count']}` | "
        f"`crash_reports_delta={h['crash_reports_delta']}`",
        '',
        '## Bottleneck Classification',
        '',
        '| Severity | Category | Evidence | Recommendation |',
        '|---|---|---|---|',
    ]
    for b in parsed['bottlenecks']:
        lines.append(f"| `{b['severity']}` | `{b['category']}` | {b['evidence']} | {b['recommendation']} |")
    lines.append('')
    return '\n'.join(lines)


def render_compare_markdown(comp: dict[str, Any]) -> str:
    pa, pb, guard = comp['run_a'], comp['run_b'], comp['guard']
    lines = [
        f"# Performance A/B Report — `{pa['label']}` vs `{pb['label']}`",
        '',
        f"- **Guard status**: `{guard['verdict']}`" + (f" ({'; '.join(guard['reasons'])})" if guard['reasons'] else ''),
        f"- **Run A**: env_profile=`{pa['meta'].get('env_profile') or 'unspecified'}`, "
        f"preset=`{pa['meta'].get('preset') or 'unspecified'}`, cdhash=`{pa['meta'].get('driver_cdhash') or 'unspecified'}`",
        f"- **Run B**: env_profile=`{pb['meta'].get('env_profile') or 'unspecified'}`, "
        f"preset=`{pb['meta'].get('preset') or 'unspecified'}`, cdhash=`{pb['meta'].get('driver_cdhash') or 'unspecified'}`",
        '',
    ]
    if not guard['passed']:
        lines.append('**Comparison REFUSED by strict A/B guard.** Fix metadata alignment before comparing metrics.')
        return '\n'.join(lines) + '\n'

    deltas = comp['deltas']
    if 'cp2077' in deltas:
        lines += [
            '## Cyberpunk 2077 A/B Delta',
            '',
            f"| Metric | `{pa['label']}` (A) | `{pb['label']}` (B) | Delta (B - A) |",
            '|---|---:|---:|---:|',
        ]
        for k, row in deltas['cp2077'].items():
            pct_s = f" ({row['pct']:+.1f}%)" if row['pct'] is not None else ''
            lines.append(f"| `{k}` | `{row['a']}` | `{row['b']}` | `{row['delta']:+.2f}`{pct_s} |")
        lines.append('')

    if 'p1disp01' in deltas:
        lines += [
            '## Display Pacing A/B Delta (`P1DISP01`)',
            '',
            f"| Metric | `{pa['label']}` (A) | `{pb['label']}` (B) | Delta (B - A) |",
            '|---|---:|---:|---:|',
        ]
        for k, row in deltas['p1disp01'].items():
            lines.append(f"| `{k}` | `{row['a']}` | `{row['b']}` | `{row['delta']:+.3f}` |")
        lines.append('')

    lines += ['## Bottlenecks (Candidate B)', '']
    for b in pb['bottlenecks']:
        lines.append(f"- **`[{b['severity']}] {b['category']}`**: {b['evidence']} -> {b['recommendation']}")
    lines.append('')
    return '\n'.join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('run_dir', nargs='?', type=Path, help='Single run directory to analyze')
    ap.add_argument('--compare', nargs=2, type=Path, metavar=('RUN_A', 'RUN_B'),
                    help='Compare two run directories with strict A/B metadata guards')
    ap.add_argument('--allow-driver-change', action='store_true',
                    help='Permit cross-build comparison when NativeMetal driver CDHash differs')
    ap.add_argument('--json', action='store_true', help='Print JSON to stdout instead of Markdown')
    ap.add_argument('--out-md', type=Path, help='Optional path to write Markdown report')
    ap.add_argument('--out-json', type=Path, help='Optional path to write JSON report')
    args = ap.parse_args(argv)

    if args.compare:
        comp = compare_two_runs(args.compare[0], args.compare[1], allow_driver_change=args.allow_driver_change)
        md = render_compare_markdown(comp)
        payload = comp
        exit_code = 0 if comp['guard']['passed'] else 3
    elif args.run_dir:
        parsed = parse_run_directory(args.run_dir)
        md = render_single_markdown(parsed)
        payload = parsed
        has_crit = any(b['severity'] == 'CRITICAL' for b in parsed['bottlenecks'])
        exit_code = 1 if has_crit else 0
    else:
        ap.error('Provide either RUN_DIR or --compare RUN_A RUN_B')
        return 2

    if args.out_md:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(payload, indent=2) + '\n')

    if args.json:
        sys.stdout.write(json.dumps(payload, indent=2) + '\n')
    else:
        sys.stdout.write(md)
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
