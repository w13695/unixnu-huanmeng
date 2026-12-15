#!/usr/bin/env python3
"""Summarise one Cyberpunk 2077 built-in benchmark run (frames.csv + summary.json).

Usage: parse_cp2077_frames.py <result-dir> [--json] [--window A:B ...]

Prints the game's own Avg/Min/Max FPS, then from frames.csv: frame-time P50/P95/P99 (ms, the value at
index floor(q * (n - 1)) of the sorted times), 1% Low (1000 / mean of the slowest 1 % of frame times), the
longest frame, and the average FPS of 8 slices of equal frame count. These reproduce the numbers HANDOFF.md
recorded for earlier runs (checked against cd88bu Run 1).

Then the frame budgets: the share of frames longer than 33.3 ms and 50 ms, and the average FPS of the last quarter
of the frames. Each --window A:B (seconds of benchmark time, by the running sum of the frame times) adds a line for
the frames that start in [A, B): use it for the crowd segment.
"""
import argparse
import csv
import json
from pathlib import Path

BUDGET_30_MS = 33.3
BUDGET_20_MS = 50.0


def percentile(sorted_values, q):
    if not sorted_values:
        return 0.0
    return sorted_values[int((len(sorted_values) - 1) * q)]


def fps(times):
    return len(times) * 1000.0 / sum(times) if times and sum(times) else 0.0


def over_pct(times, limit):
    return round(100.0 * sum(1 for t in times if t > limit) / len(times), 2) if times else 0.0


def window_stats(times, start_s, end_s):
    picked, at = [], 0.0
    for t in times:
        if start_s * 1000.0 <= at < end_s * 1000.0:
            picked.append(t)
        at += t
    return {'start_s': start_s, 'end_s': end_s, 'frames': len(picked), 'fps': round(fps(picked), 2),
            'p99_ms': round(percentile(sorted(picked), 0.99), 2), 'over50_pct': over_pct(picked, BUDGET_20_MS)}


def summarise(directory, windows=()):
    directory = Path(directory)
    summary = json.loads((directory / 'summary.json').read_text())
    data = summary.get('Data', summary)
    times = []
    with open(directory / 'frames.csv', newline='') as handle:
        reader = csv.reader(handle)
        next(reader, None)
        for row in reader:
            if len(row) >= 2 and row[1].strip():
                times.append(float(row[1]))
    ordered = sorted(times)
    worst = ordered[-max(1, len(ordered) // 100):]
    total = sum(times)
    step = len(times) // 8
    slices = []
    for index in range(8):
        part = times[index * step:(index + 1) * step if index < 7 else len(times)]
        slices.append(round(len(part) * 1000.0 / sum(part), 1) if part else 0.0)
    return {
        'avg_fps': round(data['averageFps'], 2),
        'min_fps': round(data['minFps'], 2),
        'max_fps': round(data['maxFps'], 2),
        'frames': data.get('frameNumber', len(times)),
        'time_s': round(data.get('time', total / 1000.0), 2),
        'p50_ms': round(percentile(ordered, 0.50), 2),
        'p95_ms': round(percentile(ordered, 0.95), 2),
        'p99_ms': round(percentile(ordered, 0.99), 2),
        'low1_fps': round(1000.0 * len(worst) / sum(worst), 2) if worst else 0.0,
        'max_spike_ms': round(ordered[-1], 2) if ordered else 0.0,
        'slices': slices,
        'render': f"{data.get('renderWidth')}x{data.get('renderHeight')}",
        'over33_pct': over_pct(times, BUDGET_30_MS),
        'over50_pct': over_pct(times, BUDGET_20_MS),
        'tail_fps': round(fps(times[-max(1, len(times) // 4):]), 1),
        'windows': [window_stats(times, a, b) for a, b in windows],
    }


def format_line(result):
    line = (f"{result['avg_fps']} Avg FPS (Min/Max {result['min_fps']}/{result['max_fps']}), "
            f"P50/P95/P99 {result['p50_ms']}/{result['p95_ms']}/{result['p99_ms']} ms, "
            f"1% Low {result['low1_fps']}, Max Spike {result['max_spike_ms']} ms, "
            f"{result['frames']} frames / {result['time_s']} s, render {result['render']}, "
            f"slices {result['slices']}, >33.3ms {result['over33_pct']}%, >50ms {result['over50_pct']}%, "
            f"tail {result['tail_fps']} FPS")
    for w in result['windows']:
        line += (f"\nwindow {w['start_s']:g}-{w['end_s']:g}s: {w['fps']} FPS, P99 {w['p99_ms']} ms, "
                 f">50ms {w['over50_pct']}%, {w['frames']} frames")
    return line


def window_arg(text):
    start, _, end = text.partition(':')
    start, end = float(start), float(end)
    if end <= start:
        raise argparse.ArgumentTypeError(f'empty window {text}')
    return start, end


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('directory')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--window', type=window_arg, action='append', default=[], metavar='A:B')
    args = parser.parse_args()
    result = summarise(args.directory, args.window)
    print(json.dumps(result) if args.json else format_line(result))


if __name__ == '__main__':
    main()
