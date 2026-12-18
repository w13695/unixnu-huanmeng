#!/usr/bin/env python3
"""Compare groups of cp2077_bench.sh runs and apply strict metadata & acceptance gates.

Usage: cp2077_compare.py --group NAME=DIR[,DIR...] [--group NAME=DIR[,DIR...]]
                         [--series NAME=DIR[,DIR...]] [--allow-driver-change] [--require-evidence] [--json]

The first group is the baseline. Strict guard checks run first and refuse comparison (exit code 3 in CLI):
  refused (env_profile)   groups mix or mismatch env_profile (unplugged-ambient vs cooler-or-ac)
  refused (preset)        groups mix or mismatch quality preset (1024x768 vs 1024x724-q3)
  refused (driver_cdhash) runs inside a group disagree on NativeMetal CDHash, or groups disagree without
                          --allow-driver-change

For every metric it prints the median and the range of each group, then one verdict per other group:
  pass          average FPS up by at least 3 %, or P99 frame time down by at least 5 %, in both cases by more than the
                baseline's own spread (max - min), and the other of the two not clearly worse (worse by more than the
                baseline's spread and more than 2 %)
  fail          none of that
  insufficient  fewer than 3 usable runs in one of the groups
  inconclusive  the groups started at different GPU temperatures (medians more than 3 C apart, or not recorded) or did not render
                at one common size

--series prints the runs of a sustained phase one by one, in the order given, with the temperature each started from.

A directory without frames.csv (a run that was cut short) is left out and listed, never counted as 0 FPS. The report
holds labels and figures only, no paths, so it can go into the repository; the run directories cannot.
"""
import argparse
import importlib.util
import json
import re
import statistics
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location('parse_cp2077_frames', Path(__file__).with_name('parse_cp2077_frames.py'))
frames = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(frames)
_nm_spec = importlib.util.spec_from_file_location('parse_nm_120hz', Path(__file__).with_name('parse_nm_120hz.py'))
nm120 = importlib.util.module_from_spec(_nm_spec)
_nm_spec.loader.exec_module(nm120)

METRICS = ('avg_fps', 'low1_fps', 'tail_fps', 'p50_ms', 'p95_ms', 'p99_ms', 'over33_pct', 'over50_pct')
MIN_RUNS = 3
FPS_GAIN = 0.03
P99_GAIN = 0.05
CLEARLY_WORSE = 0.02
START_TEMP_C = 3.0
VALID_ENV_PROFILES = ('unplugged-ambient', 'cooler-or-ac')


def read_start_temps(run_dir):
    """GPU, CPU 7 and battery temperature (C) before the game started: the PRE part of telemetry.txt."""
    temps = {'gpu': None, 'cpu7': None, 'battery': None}
    path = Path(run_dir) / 'telemetry.txt'
    if not path.is_file():
        return temps
    pre = path.read_text(errors='replace').partition('== PRE')[2].partition('\n== ')[0]
    for name in ('gpu', 'cpu7'):
        found = re.search(rf'^\[thermal\].*? {name} (-?[0-9.]+)/', pre, re.M)
        if found:
            temps[name] = float(found.group(1))
    found = re.search(r'^battery: .*?\btemp=(-?\d+)', pre, re.M)
    if found:
        temps['battery'] = int(found.group(1)) / 100.0
    return temps


def read_run_meta(run_dir):
    """Extract env_profile, preset, driver_cdhash, and pri48r_threads from run_meta.json and/or telemetry.txt."""
    run_dir = Path(run_dir)
    meta = {'env_profile': None, 'preset': None, 'driver_cdhash': None, 'pri48r_threads': None,
            'power_source': None, 'power_log': None}
    meta_json = run_dir / 'run_meta.json'
    if meta_json.is_file():
        try:
            doc = json.loads(meta_json.read_text(errors='replace'))
            if isinstance(doc, dict):
                for key in ('env_profile', 'preset', 'driver_cdhash', 'pri48r_threads', 'power_source', 'power_log'):
                    if doc.get(key) not in (None, ''):
                        meta[key] = doc[key]
        except (OSError, ValueError):
            pass
    telem_path = run_dir / 'telemetry.txt'
    if telem_path.is_file():
        text = telem_path.read_text(errors='replace')
        if meta['env_profile'] is None:
            m = re.search(r'^env_profile=(\S+)', text, re.M)
            if m:
                meta['env_profile'] = m.group(1)
        if meta['preset'] is None:
            m = re.search(r'^preset=(\S+)', text, re.M)
            if m:
                meta['preset'] = m.group(1)
        if meta['driver_cdhash'] is None:
            m = re.search(r'^driver\s+CDHash=([0-9a-fA-F]+)', text, re.M)
            if m:
                meta['driver_cdhash'] = m.group(1)
        if meta['pri48r_threads'] is None:
            m = re.search(r'^threads_\w+\s+pri48r=(\d+)', text, re.M)
            if m:
                meta['pri48r_threads'] = int(m.group(1))
    return meta


def evidence_missing(run_dir):
    """Return required display, WindowServer, and power evidence absent from one run."""
    run_dir = Path(run_dir)
    missing = []
    for name in ('p1disp01.bin', 't0_disp_diag.txt', 't1_disp_diag.txt', 't0_ps.txt', 't1_ps.txt', 'ps_ws_threads.txt'):
        if not (run_dir / name).is_file() or not (run_dir / name).stat().st_size:
            missing.append(name)
    meta = read_run_meta(run_dir)
    if meta.get('power_source') not in ('input-meter', 'external-meter'):
        missing.append('power_source=input-meter|external-meter')
    if not (run_dir / 'power.log').is_file() or not (run_dir / 'power.log').stat().st_size:
        missing.append('power.log')
    return missing


def spread_of(values):
    return {'median': round(statistics.median(values), 2), 'min': min(values), 'max': max(values),
            'spread': round(max(values) - min(values), 2)}


def run_result(run):
    """The frame figures of a benchmark or continuous display-capture run."""
    try:
        result = frames.summarise(run)
    except (OSError, ValueError, KeyError):
        result = None
    if result and result['p50_ms']:
        return result
    run = Path(run)
    if (run / 'p1disp01.bin').is_file() and (run / 'meta.json').is_file():
        try:
            display = nm120.summarize_run_dir(run)['p1disp01']
            if display.get('present') and display.get('window_records', 0) >= 2:
                return {
                    'avg_fps': float(display.get('confirmed_fps', 0.0)),
                    'low1_fps': float(display.get('fps_1pct_low', 0.0)),
                    'tail_fps': float(display.get('active_confirmed_fps', display.get('confirmed_fps', 0.0))),
                    'p50_ms': float(display.get('interval_p50_ms', 0.0)),
                    'p95_ms': float(display.get('interval_p95_ms', 0.0)),
                    'p99_ms': float(display.get('interval_p99_ms', 0.0)),
                    'over33_pct': float(display.get('over_33p3ms_pct', 0.0)),
                    'over50_pct': 0.0,
                    'render': 'continuous-display',
                }
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return result if result and result.get('p50_ms') else None


def _distinct_meta(metas, key):
    values = [m[key] for m in metas]
    if all(v is None for v in values):
        return []
    return sorted({v if v is not None else 'unspecified' for v in values})


def group_stats(run_dirs):
    results, temps, metas, skipped = [], [], [], []
    evidence = {}
    for run in run_dirs:
        result = run_result(run)
        if not result:
            skipped.append(str(run))
            continue
        results.append(result)
        temps.append(read_start_temps(run))
        metas.append(read_run_meta(run))
        evidence[str(run)] = evidence_missing(run)
    stats = {
        'runs': len(results),
        'skipped': skipped,
        'render': sorted({r['render'] for r in results}),
        'env_profile': _distinct_meta(metas, 'env_profile'),
        'preset': _distinct_meta(metas, 'preset'),
        'driver_cdhash': _distinct_meta(metas, 'driver_cdhash'),
        'evidence': evidence,
    }
    for metric in METRICS:
        stats[metric] = spread_of([r[metric] for r in results]) if results else None
    for name in ('gpu', 'cpu7', 'battery'):
        known = [t[name] for t in temps if t[name] is not None]
        stats[f'start_{name}_c'] = spread_of(known) if known and len(known) == len(temps) else None
    return stats


def check_guards(base, cand, allow_driver_change=False):
    """Strict metadata consistency guard: returns refusal dict or None if compatible."""
    # 1. env_profile strict isolation (never mix unplugged-ambient and cooler-or-ac)
    bp, cp = base.get('env_profile') or [], cand.get('env_profile') or []
    if len(bp) > 1 or len(cp) > 1:
        return {'result': 'refused (env_profile)', 'reasons': [f'mixed env_profile within group: {bp} vs {cp}']}
    if bp != cp:
        return {'result': 'refused (env_profile)', 'reasons': [f'env_profile mismatch: {bp or ["unspecified"]} against {cp or ["unspecified"]}']}

    # 2. preset strict isolation (never mix 1024x768 and 1024x724-q3)
    bq, cq = base.get('preset') or [], cand.get('preset') or []
    if len(bq) > 1 or len(cq) > 1:
        return {'result': 'refused (preset)', 'reasons': [f'mixed preset within group: {bq} vs {cq}']}
    if bq != cq:
        return {'result': 'refused (preset)', 'reasons': [f'preset mismatch: {bq or ["unspecified"]} against {cq or ["unspecified"]}']}

    # 3. driver_cdhash consistency (always homogeneous within group; across groups unless allow_driver_change)
    bd, cd = base.get('driver_cdhash') or [], cand.get('driver_cdhash') or []
    if len(bd) > 1 or len(cd) > 1:
        return {'result': 'refused (driver_cdhash)', 'reasons': [f'mixed driver CDHash within group: {bd} vs {cd}']}
    if not allow_driver_change and bd != cd:
        return {'result': 'refused (driver_cdhash)', 'reasons': [f'driver CDHash mismatch: {bd or ["unspecified"]} against {cd or ["unspecified"]} (pass --allow-driver-change for cross-build A/B)']}
    return None


def verdict(base, cand, allow_driver_change=False, require_evidence=False):
    guard = check_guards(base, cand, allow_driver_change=allow_driver_change)
    if guard is not None:
        return guard
    if min(base['runs'], cand['runs']) < MIN_RUNS:
        return {'result': 'insufficient', 'reasons': [f"{base['runs']} and {cand['runs']} usable runs, {MIN_RUNS} needed in each"]}
    if require_evidence:
        missing = []
        for label, stats in (('baseline', base), ('candidate', cand)):
            for run, files in stats.get('evidence', {}).items():
                if files:
                    missing.append(f"{label} {Path(run).name}: {', '.join(files)}")
        if missing:
            return {'result': 'inconclusive (evidence)', 'reasons': missing}
    if len(base['render']) != 1 or base['render'] != cand['render']:
        return {'result': 'inconclusive (render size)', 'reasons': [f"{base['render']} against {cand['render']}"]}
    a, b = base['start_gpu_c'], cand['start_gpu_c']
    if a is None or b is None:
        return {'result': 'inconclusive (start temp)', 'reasons': ['start temperature not recorded for every run']}
    if abs(a['median'] - b['median']) > START_TEMP_C:
        return {'result': 'inconclusive (start temp)', 'reasons': [f"GPU {a['median']} C against {b['median']} C at the start"]}

    def change(metric, sign):
        old, new = base[metric], cand[metric]
        gain = sign * (new['median'] - old['median'])
        part = gain / old['median'] if old['median'] else 0.0
        text = f"{'P99' if metric == 'p99_ms' else 'average FPS'} {old['median']} -> {new['median']} ({sign * part:+.1%}, baseline spread {old['spread']})"
        return gain, part, old['spread'], text

    fps_gain, fps_part, fps_noise, fps_text = change('avg_fps', 1)
    p99_gain, p99_part, p99_noise, p99_text = change('p99_ms', -1)
    fps_ok = fps_part >= FPS_GAIN and fps_gain > fps_noise
    p99_ok = p99_part >= P99_GAIN and p99_gain > p99_noise
    fps_worse = -fps_part > CLEARLY_WORSE and -fps_gain > fps_noise
    p99_worse = -p99_part > CLEARLY_WORSE and -p99_gain > p99_noise
    reasons = [fps_text + (' clearly worse' if fps_worse else ''), p99_text + (' clearly worse' if p99_worse else '')]
    passed = (fps_ok and not p99_worse) or (p99_ok and not fps_worse)
    return {'result': 'pass' if passed else 'fail', 'reasons': reasons}


def report(groups, allow_driver_change=False, require_evidence=False):
    lines = ['| metric | ' + ' | '.join(name for name, _ in groups) + ' |', '| --- |' + ' ---: |' * len(groups)]

    def cell(value):
        return f"{value['median']} ({value['min']}–{value['max']})" if value else 'missing'

    def meta_cell(values):
        return ', '.join(values) if values else 'unspecified'

    lines.append('| usable runs | ' + ' | '.join(str(stats['runs']) for _, stats in groups) + ' |')
    for meta_key in ('env_profile', 'preset', 'driver_cdhash'):
        if any(stats.get(meta_key) for _, stats in groups):
            lines.append(f'| {meta_key} | ' + ' | '.join(meta_cell(stats.get(meta_key)) for _, stats in groups) + ' |')
    for metric in METRICS + ('start_gpu_c', 'start_cpu7_c', 'start_battery_c'):
        lines.append(f'| {metric} | ' + ' | '.join(cell(stats[metric]) for _, stats in groups) + ' |')
    lines.append('')
    base_name, base = groups[0]
    for name, stats in groups[1:]:
        outcome = verdict(base, stats, allow_driver_change=allow_driver_change, require_evidence=require_evidence)
        lines.append(f"- **{name} against {base_name}: {outcome['result']}** — " + '; '.join(outcome['reasons']))
    for name, stats in groups:
        if stats['skipped']:
            lines.append(f"- {name}: left out (no frames.csv): " + ', '.join(Path(run).name for run in stats['skipped']))
    return '\n'.join(lines)


def series_report(name, run_dirs):
    metrics = ('avg_fps', 'low1_fps', 'tail_fps', 'p95_ms', 'p99_ms', 'over33_pct', 'over50_pct')
    lines = [f'## {name}', '', '| run | start GPU C | ' + ' | '.join(metrics) + ' |', '| --- |' + ' ---: |' * (len(metrics) + 1)]
    for run in run_dirs:
        result = run_result(run)
        if not result:
            lines.append(f'| {Path(run).name} | no result |' + ' |' * len(metrics))
            continue
        start = read_start_temps(run)['gpu']
        lines.append(f"| {Path(run).name} | {'missing' if start is None else start} | " + ' | '.join(str(result[m]) for m in metrics) + ' |')
    return '\n'.join(lines)


def group_arg(text):
    name, separator, runs = text.partition('=')
    if not separator or not name or not runs:
        raise argparse.ArgumentTypeError(f'expected NAME=DIR[,DIR...], got {text}')
    return name, [run for run in runs.split(',') if run]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--group', type=group_arg, action='append', required=True, metavar='NAME=DIR[,DIR...]')
    parser.add_argument('--series', type=group_arg, metavar='NAME=DIR[,DIR...]')
    parser.add_argument('--allow-driver-change', action='store_true',
                        help='Allow comparing groups captured under different NativeMetal CDHash builds')
    parser.add_argument('--require-evidence', action='store_true',
                        help='Require P1DISP01, display diagnostics, WindowServer snapshots, and input power logs')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    groups = [(name, group_stats(runs)) for name, runs in args.group]
    verdicts = {name: verdict(groups[0][1], stats, allow_driver_change=args.allow_driver_change,
                              require_evidence=args.require_evidence)
                for name, stats in groups[1:]}
    if args.json:
        print(json.dumps({'groups': dict(groups), 'verdicts': verdicts}))
    else:
        print(report(groups, allow_driver_change=args.allow_driver_change, require_evidence=args.require_evidence))
        if args.series:
            print('\n' + series_report(*args.series))
    if any(v['result'].startswith('refused (') for v in verdicts.values()):
        return 3
    if args.require_evidence and any(v['result'] != 'pass' for v in verdicts.values()):
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
