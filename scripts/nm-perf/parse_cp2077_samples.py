#!/usr/bin/env python3
"""Summarise the telemetry sampled while a CP2077 benchmark ran (samples.txt of cp2077_bench.sh --sample).

Usage: parse_cp2077_samples.py samples.txt [--window A:B] [--json]

Each sample holds the `battery:` line of kern.unixnu_charger_diag, kern.unixnu_cpufreq, and the [gpu dcvs], [thermal] and
[thermal lmh] lines of kern.unixnu_disp_diag. A figure whose line is not there reads "missing", never 0. Battery power counts
only the samples in which the battery discharges: on a charger it says nothing about what the tablet draws.

A cluster counts as clipped when it runs more than 5 % below the frequency it was voted ([thermal lmh] running/voted); closer pairs
are steps of the frequency table. --window A:B keeps the samples taken from A to B seconds after sampling began (the benchmark
without the loading before it). The mem_bcm want/cap/clamps/fails fields and the gov10s line exist from the kernel that has them on.
gov10s holds the governor's own 10 s means; unlike the clock of one moment they do not depend on when the sampler ran.
"""
import argparse
import json
import re
import statistics
from collections import Counter
from pathlib import Path

CLIPPED_BELOW = 0.95


def numbers(pattern, samples, scale=1.0):
    return [float(m.group(1)) * scale for s in samples if (m := re.search(pattern, s, re.M))]


def median(values, digits=1):
    return round(statistics.median(values), digits) if values else 'missing'


def counts(values):
    return dict(sorted(Counter(str(int(v)) for v in values).items())) if values else 'missing'


def summarise_samples(text, window=None):
    samples = text.split('== SAMPLE ')[1:]
    if window:
        samples = [s for s in samples if (m := re.match(r'\d+ t=(\d+)s', s)) and window[0] <= int(m.group(1)) <= window[1]]

    def clock(domain):
        values = sorted(numbers(rf'^{domain} .*?state_khz=(\d+)', samples, 0.001))
        return {'median': median(values), 'p10': round(values[int((len(values) - 1) * 0.1)], 1)} if values else 'missing'

    lmh = [[(int(a), int(b)) for a, b in re.findall(r'd[12] (\d+)/(\d+) MHz', line)]
           for s in samples for line in re.findall(r'^\[thermal lmh\].*', s, re.M)]
    clipped = sum(1 for pairs in lmh if any(run < voted * CLIPPED_BELOW for run, voted in pairs))
    caps = numbers(r'^\[gpu dcvs\].*? therm_cap=(\d+)', samples)
    power = [int(mv) * -int(ma) / 1e6 for s in samples for mv, ma in re.findall(r'^battery: .*?mv=(\d+) ma=(-\d+)', s, re.M)]
    votes = [tuple(map(int, m.groups())) for s in samples
             if (m := re.search(r'^mem_bcm .*? want=(\d+) cap=(\d+) clamps=(\d+) fails=(\d+)', s, re.M))]
    means = [[int(v) for v in re.split('[/,]', ','.join(m.groups()))] for s in samples
             if (m := re.search(r'^gov10s mhz=([\d/]+) top_pct=([\d/]+) cpu_mean_pm=([\d,]+)', s, re.M))]
    mean = [median(column) for column in zip(*means)]
    gpu_c = numbers(r'^\[thermal\].*? gpu (-?[0-9.]+)/', samples)
    cpu7_c = numbers(r'^\[thermal\].*? cpu7 (-?[0-9.]+)/', samples)
    return {
        'samples': len(samples),
        'd1_mhz': clock('d1'), 'd2_mhz': clock('d2'),
        'gov10s': {'d0_mhz': mean[0], 'd1_mhz': mean[1], 'd2_mhz': mean[2], 'top_pct': mean[3:6],
                   'cpu_busy_pct': [round(v / 10, 1) for v in mean[6:]]} if mean else 'missing',
        'lmh_clipped_pct': round(100.0 * clipped / len(lmh), 1) if lmh else 'missing',
        'gpu_level': counts(numbers(r'^\[gpu dcvs\] level=(\d+)', samples)),
        'gpu_busy': median(numbers(r'^\[gpu dcvs\].*? busy=(\d+)%', samples)),
        'therm_cap_delta': int(caps[-1] - caps[0]) if caps else 'missing',
        'mem_bcm_tier': counts(numbers(r'^mem_bcm .*? tier=(\d+)', samples)),
        'mem_bcm_votes': {
            'want': counts([v[0] for v in votes]), 'cap': counts([v[1] for v in votes]),
            'clamps_delta': votes[-1][2] - votes[0][2], 'fails_delta': votes[-1][3] - votes[0][3]} if votes else 'missing',
        'gpu_c_max': max(gpu_c) if gpu_c else 'missing', 'cpu7_c_max': max(cpu7_c) if cpu7_c else 'missing',
        'battery_w': median(power, 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('samples')
    parser.add_argument('--window', type=lambda text: tuple(float(v) for v in text.split(':', 1)), metavar='A:B')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    result = summarise_samples(Path(args.samples).read_text(errors='replace'), args.window)
    print(json.dumps(result) if args.json else '\n'.join(f'{name}: {value}' for name, value in result.items()))


if __name__ == '__main__':
    main()
