#!/usr/bin/env python3
"""Summarise one Cyberpunk 2077 built-in benchmark run (frames.csv + summary.json).

Usage: parse_cp2077_frames.py <result-dir> [--json]

Prints the game's own Avg/Min/Max FPS, then from frames.csv: frame-time P50/P95/P99 (ms, the value at
index floor(q * (n - 1)) of the sorted times), 1% Low (1000 / mean of the slowest 1 % of frame times), the
longest frame, and the average FPS of 8 slices of equal frame count. These reproduce the numbers HANDOFF.md
recorded for earlier runs (checked against cd88bu Run 1).
"""
import csv
import json
import sys
from pathlib import Path


def percentile(sorted_values, q):
    if not sorted_values:
        return 0.0
    return sorted_values[int((len(sorted_values) - 1) * q)]


def summarise(directory):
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
    }


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    result = summarise(sys.argv[1])
    if '--json' in sys.argv[2:]:
        print(json.dumps(result))
        return
    print(f"{result['avg_fps']} Avg FPS (Min/Max {result['min_fps']}/{result['max_fps']}), "
          f"P50/P95/P99 {result['p50_ms']}/{result['p95_ms']}/{result['p99_ms']} ms, "
          f"1% Low {result['low1_fps']}, Max Spike {result['max_spike_ms']} ms, "
          f"{result['frames']} frames / {result['time_s']} s, render {result['render']}, "
          f"slices {result['slices']}")


if __name__ == '__main__':
    main()
