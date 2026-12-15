#!/usr/bin/env python3
"""Compare groups of cp2077_bench.sh runs and apply the acceptance gates of the sustained-performance plan.

Usage: cp2077_compare.py --group NAME=DIR[,DIR...] --group NAME=DIR[,DIR...] [--series NAME=DIR[,DIR...]] [--json]

The first group is the baseline. For every metric it prints the median and the range of each group, then one verdict
per other group (docs/superpowers/plans/2026-12-15-sheng-cpu-gpu-sustained-performance-plan.md, section 3):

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
from pathlib import Path

_spec = importlib.util.spec_from_file_location('parse_cp2077_frames', Path(__file__).with_name('parse_cp2077_frames.py'))
frames = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(frames)

METRICS = ('avg_fps', 'low1_fps', 'tail_fps', 'p50_ms', 'p95_ms', 'p99_ms', 'over33_pct', 'over50_pct')
MIN_RUNS = 3
FPS_GAIN = 0.03
P99_GAIN = 0.05
CLEARLY_WORSE = 0.02
START_TEMP_C = 3.0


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


def spread_of(values):
    return {'median': round(statistics.median(values), 2), 'min': min(values), 'max': max(values),
            'spread': round(max(values) - min(values), 2)}


def run_result(run):
    """The frame figures of a run, or None when it left no usable frames.csv and summary.json."""
    try:
        result = frames.summarise(run)
    except (OSError, ValueError, KeyError):
        return None
    return result if result['p50_ms'] else None


def group_stats(run_dirs):
    results, temps, skipped = [], [], []
    for run in run_dirs:
        result = run_result(run)
        if not result:
            skipped.append(str(run))
            continue
        results.append(result)
        temps.append(read_start_temps(run))
    stats = {'runs': len(results), 'skipped': skipped, 'render': sorted({r['render'] for r in results})}
    for metric in METRICS:
        stats[metric] = spread_of([r[metric] for r in results]) if results else None
    for name in ('gpu', 'cpu7', 'battery'):
        known = [t[name] for t in temps if t[name] is not None]
        stats[f'start_{name}_c'] = spread_of(known) if known and len(known) == len(temps) else None
    return stats


def verdict(base, cand):
    if min(base['runs'], cand['runs']) < MIN_RUNS:
        return {'result': 'insufficient', 'reasons': [f"{base['runs']} and {cand['runs']} usable runs, {MIN_RUNS} needed in each"]}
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


def report(groups):
    lines = ['| metric | ' + ' | '.join(name for name, _ in groups) + ' |', '| --- |' + ' ---: |' * len(groups)]

    def cell(value):
        return f"{value['median']} ({value['min']}–{value['max']})" if value else 'missing'
    lines.append('| usable runs | ' + ' | '.join(str(stats['runs']) for _, stats in groups) + ' |')
    for metric in METRICS + ('start_gpu_c', 'start_cpu7_c', 'start_battery_c'):
        lines.append(f'| {metric} | ' + ' | '.join(cell(stats[metric]) for _, stats in groups) + ' |')
    lines.append('')
    base_name, base = groups[0]
    for name, stats in groups[1:]:
        outcome = verdict(base, stats)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--group', type=group_arg, action='append', required=True, metavar='NAME=DIR[,DIR...]')
    parser.add_argument('--series', type=group_arg, metavar='NAME=DIR[,DIR...]')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    groups = [(name, group_stats(runs)) for name, runs in args.group]
    if args.json:
        print(json.dumps({'groups': dict(groups),
                          'verdicts': {name: verdict(groups[0][1], stats) for name, stats in groups[1:]}}))
    else:
        print(report(groups))
        if args.series:
            print('\n' + series_report(*args.series))


if __name__ == '__main__':
    main()
