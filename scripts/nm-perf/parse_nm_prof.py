#!/usr/bin/env python3
"""Attribute a NativeMetal P0-1 capture (/tmp/nm_prof_dump_<pid>.txt) to pass kinds and to the most expensive passes.

Usage: parse_nm_prof.py DUMP [--frames N] [--top N] [--json]

Passes are grouped by what they draw into (size, attachments, formats, shader figures), without the draw, barrier and byte
counts that change from frame to frame, so one row adds up the same pass over all frames of the capture.

Per-frame figures need the number of frames. Captures that mark the submits carrying a present (`present=`) give it; for older
ones pass --frames, else those figures are missing. A frame ends with the submit that presents it. The present here is the game
handing its drawable over, not the panel showing it: for that, see [direct scanout] in kern.unixnu_disp_diag.

Queueing (`cpu_submit_us=` and `gpu_ts=`): the CPU and GPU clocks tick at fixed rates from different zeros. The submit that
waited least fixes the offset, the others are measured against it; if the GPU never went idle during the capture, the real
waits are all longer by the same amount.
"""
import argparse
import json
import re
from pathlib import Path

TICKS_PER_US = 19.2
FIELD = re.compile(r'(\w+)=(\S+)')
VOLATILE = re.compile(r'\b(?:draws|bar|bytes)=\S+\s*|\b(?:UNALIGN64|mod64ok)\b\s*')


def parse_dump(text):
    header, submits = None, []
    for line in text.splitlines():
        if line.startswith('[NM-PROF-MULTI '):
            header = {name: value.rstrip(']') for name, value in FIELD.findall(line)}
        elif line.startswith('[NM-PROF '):
            f = {name: value.rstrip(')]') for name, value in FIELD.findall(line)}
            start, _, end = f.get('gpu_ts', '').partition('..')
            submits.append({
                'id': int(f['sub'].lstrip('#')), 'fence': int(f['fence']),
                'total_us': round(float(f['total'].removesuffix('ms')) * 1000.0, 1),
                'gap_us': float(f['gap'].removesuffix('us')),
                'present': int(f['present']) if 'present' in f else None,
                'cpu_submit_us': float(f['cpu_submit_us']) if 'cpu_submit_us' in f else None,
                'gpu_start': int(start) if end else None, 'gpu_end': int(end) if end else None, 'entries': []})
        elif submits and (found := re.match(r'\s+#\d+ (\S+)\s+(.*?)\s*->\s*([0-9.]+) us', line)):
            kind, shape, us = found.groups()
            if kind.startswith('BLIT'):
                shape = f'{kind} {shape}'
                kind = 'BLIT'
            submits[-1]['entries'].append({'kind': kind, 'sig': ' '.join(VOLATILE.sub('', shape).split()), 'us': float(us)})
    if not submits:
        raise ValueError('no [NM-PROF ...] line: not a P0-1 capture')
    return {'header': header, 'submits': submits}


def quantiles(values):
    ordered = sorted(values)
    return {name: round(ordered[int((len(ordered) - 1) * q)], 1) for name, q in (('p50', 0.5), ('p95', 0.95), ('max', 1.0))}


def frame_gpu_ms(submits):
    """GPU time of each frame that ends inside the capture. The submits after the last present belong to an unfinished frame."""
    frames, total = [], 0.0
    for submit in submits:
        total += submit['total_us']
        if submit['present']:
            frames.append(round(total / 1000.0, 2))
            total = 0.0
    return frames


def attribute(capture, frames=None, top=15):
    submits = capture['submits']
    kinds, passes = {}, {}
    for submit in submits:
        for entry in submit['entries']:
            kinds[entry['kind']] = kinds.get(entry['kind'], 0.0) + entry['us']
            row = passes.setdefault((entry['kind'], entry['sig']), {'kind': entry['kind'], 'sig': entry['sig'], 'count': 0, 'us': 0.0})
            row['count'] += 1
            row['us'] += entry['us']
    total_us = sum(s['total_us'] for s in submits)
    if any(s['present'] is not None for s in submits):
        frames = sum(s['present'] or 0 for s in submits) or None
    latency = 'missing'
    timed = [s for s in submits if s['cpu_submit_us'] is not None and s['gpu_start'] is not None and s['gpu_end'] > s['gpu_start']]
    if timed:
        waits = [s['gpu_start'] / TICKS_PER_US - s['cpu_submit_us'] for s in timed]
        latency = {'queue_us': quantiles([w - min(waits) for w in waits]),
                   'exec_us': quantiles([(s['gpu_end'] - s['gpu_start']) / TICKS_PER_US for s in timed])}
    ordered = dict(sorted(((k, round(v, 1)) for k, v in kinds.items()), key=lambda item: -item[1]))
    return {
        'submits': len(submits), 'frames': frames, 'total_us': round(total_us, 1), 'gap_us': round(sum(s['gap_us'] for s in submits), 1),
        'deferred': bool(capture['header'] and capture['header'].get('deferred') == '1'),
        'kinds': ordered,
        'other_us': round(total_us - sum(kinds.values()), 1),
        'per_frame_ms': {k: round(v / 1000.0 / frames, 2) for k, v in ordered.items()} if frames else None,
        'frame_gpu_ms': frame_gpu_ms(submits),
        'latency': latency,
        'top': [dict(row, us=round(row['us'], 1)) for row in sorted(passes.values(), key=lambda row: -row['us'])[:top]],
    }


def report(result):
    frames = result['frames']
    busy, idle = result['total_us'] / 1000.0, result['gap_us'] / 1000.0
    lines = [f"{result['submits']} submits, {frames if frames else 'unknown number of'} frames: GPU {busy:.2f} ms working, "
             f"{idle:.2f} ms between submits"]
    if not result['deferred']:
        lines.append('The profiler waited for every submit of this capture: the time between submits includes that wait and is no measure '
                     'of how long the GPU really sat idle.')
    if result['frame_gpu_ms']:
        lines.append('GPU time per finished frame (ms): ' + ', '.join(str(v) for v in result['frame_gpu_ms']))
    if result['latency'] == 'missing':
        lines.append('Queueing per submit: missing (capture without cpu_submit_us and gpu_ts)')
    else:
        for name, text in (('queue_us', 'Queueing'), ('exec_us', 'Execution')):
            q = result['latency'][name]
            lines.append(f"{text} per submit (us): P50 {q['p50']}, P95 {q['p95']}, max {q['max']}")

    def per_frame(us):
        return f'{us / 1000.0 / frames:.2f}' if frames else 'missing'
    lines += ['', '| kind | ms | share | ms/frame |', '| --- | ---: | ---: | ---: |']
    for kind, us in [*result['kinds'].items(), ('other', result['other_us'])]:
        lines.append(f"| {kind} | {us / 1000.0:.2f} | {100.0 * us / result['total_us'] if result['total_us'] else 0.0:.1f}% | {per_frame(us)} |")
    lines += ['', '| # | kind | pass | count | ms | ms/frame |', '| ---: | --- | --- | ---: | ---: | ---: |']
    for i, row in enumerate(result['top'], 1):
        lines.append(f"| {i} | {row['kind']} | {row['sig']} | {row['count']} | {row['us'] / 1000.0:.2f} | {per_frame(row['us'])} |")
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('dump')
    parser.add_argument('--frames', type=int)
    parser.add_argument('--top', type=int, default=15)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    result = attribute(parse_dump(Path(args.dump).read_text(errors='replace')), args.frames, args.top)
    print(json.dumps(result) if args.json else report(result))


if __name__ == '__main__':
    main()
