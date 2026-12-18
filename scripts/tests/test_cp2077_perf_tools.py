"""Host tests of the CP2077 measurement tools in scripts/nm-perf. All input is synthetic: raw tablet data never goes into a
repository.

    python3 -I -B -m unittest discover -s scripts/tests -v
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / 'nm-perf'


def load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_run(directory, times, start_gpu=45.0, fps=None):
    """A run directory as cp2077_bench.sh leaves it: frames.csv, summary.json and telemetry.txt."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    if times is not None:
        rows = ['Frame index, Frame time (ms), FSR3 Frame Generation (ms), CPU memory (MB), GPU memory (MB)']
        rows += [f'{i}, {t:.2f}, {t:.2f}, 2260.91, 1939.96' for i, t in enumerate(times)]
        (directory / 'frames.csv').write_text('\n'.join(rows) + '\n')
        average = fps if fps is not None else 1000.0 * len(times) / sum(times)
        (directory / 'summary.json').write_text(json.dumps({'Data': {
            'averageFps': average, 'minFps': 1000.0 / max(times), 'maxFps': 1000.0 / min(times), 'frameNumber': len(times),
            'time': sum(times) / 1000.0, 'renderWidth': 1024, 'renderHeight': 768}}))
    (directory / 'telemetry.txt').write_text(
        'label=x envs= prof_at=0\n== PRE\n'
        '[gpu dcvs] level=3 changes=947 failed=0 busy=0% touch=25 wake=78 disp_hint=1 disp_wake=5 disp_boost=5 therm_cap=1172 cool=0\n'
        f'[thermal] n=24830 cpu0-2 46.5/92.7 cpu3-6 47.5/97.1 cpu7 50.3/97.1 cpuss 46.7/92.3 gpu {start_gpu}/92.3 modem 43.0/82.4\n'
        'battery: st=4 pct=40 mv=3939 ma=3016 temp=3050 fl=17 cyc=1536\n'
        '== MID t=39s\n'
        '[thermal] n=25277 cpu0-2 77.6/92.7 cpu3-6 82.8/97.1 cpu7 90.0/97.1 cpuss 80.4/92.3 gpu 80.4/92.3 modem 70.0/82.4\n')
    return directory


class TempCase(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)


class FrameMetrics(TempCase):
    def setUp(self):
        super().setUp()
        self.tool = load('parse_cp2077_frames')

    def test_frame_budget_fractions(self):
        result = self.tool.summarise(write_run(self.root / 'r', [40] * 6 + [20, 34, 51, 60]))
        self.assertEqual(result['over33_pct'], 90.0)
        self.assertEqual(result['over50_pct'], 20.0)
        self.assertEqual(result['tail_fps'], 18.0)

    def test_time_window_slice(self):
        run = write_run(self.root / 'r', [50, 49, 25, 25, 60])
        result = self.tool.summarise(run, windows=[(0, 0.1), (0.1, 0.15)])
        first, second = result['windows']
        # Frames start at 0, 50, 99, 124 and 149 ms.
        self.assertEqual((first['frames'], second['frames']), (3, 2))
        self.assertEqual(first['fps'], round(3000 / 124, 2))
        self.assertEqual(second['over50_pct'], 50.0)

    def test_legacy_line_unchanged(self):
        result = self.tool.summarise(write_run(self.root / 'r', [40] * 16))
        self.assertTrue(self.tool.format_line(result).startswith(
            '25.0 Avg FPS (Min/Max 25.0/25.0), P50/P95/P99 40.0/40.0/40.0 ms, 1% Low 25.0, Max Spike 40.0 ms, '
            '16 frames / 0.64 s, render 1024x768, slices [25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0, 25.0]'))
        self.assertIn('>33.3ms 100.0%, >50ms 0.0%, tail 25.0 FPS', self.tool.format_line(result))


class Compare(TempCase):
    def setUp(self):
        super().setUp()
        self.tool = load('cp2077_compare')

    def group(self, name, fps_values, p99=100.0, start_gpu=45.0):
        """One run per value: 98 even frames at that FPS, plus two frames of p99 ms that set P99 and not the average."""
        runs = []
        for i, value in enumerate(fps_values):
            tail = p99[i] if isinstance(p99, (list, tuple)) else p99
            runs.append(write_run(self.root / f'{name}{i}', [1000.0 / value] * 98 + [tail] * 2, start_gpu, fps=value))
        return self.tool.group_stats(runs)

    def test_fps_gate_needs_3pct_and_noise(self):
        base = self.group('a', [19.0, 19.2, 19.4])
        self.assertEqual(self.tool.verdict(base, self.group('b', [19.9, 20.0, 20.1]))['result'], 'pass')
        self.assertEqual(self.tool.verdict(base, self.group('c', [19.5, 19.6, 19.7]))['result'], 'fail')
        # +4.2 % in the median, but the baseline itself spreads by 1.2 FPS.
        noisy = self.group('d', [18.6, 19.2, 19.8])
        self.assertEqual(self.tool.verdict(noisy, self.group('e', [19.9, 20.0, 20.1]))['result'], 'fail')

    def test_p99_gate(self):
        base = self.group('a', [19.0, 19.0, 19.0], p99=[100, 101, 102])
        self.assertEqual(self.tool.verdict(base, self.group('b', [19.0, 19.0, 19.0], p99=94))['result'], 'pass')
        self.assertEqual(self.tool.verdict(base, self.group('c', [19.0, 19.0, 19.0], p99=98))['result'], 'fail')

    def test_other_metric_regression_blocks(self):
        base = self.group('a', [19.0, 19.2, 19.4])
        result = self.tool.verdict(base, self.group('b', [20.0, 20.1, 20.2], p99=110))
        self.assertEqual(result['result'], 'fail')
        self.assertTrue(any('P99' in reason for reason in result['reasons']))

    def test_insufficient_runs(self):
        base = self.group('a', [19.0, 19.2, 19.4])
        self.assertEqual(self.tool.verdict(base, self.group('b', [25.0, 25.0]))['result'], 'insufficient')

    def test_start_temp_mismatch(self):
        base = self.group('a', [19.0, 19.2, 19.4], start_gpu=45.0)
        result = self.tool.verdict(base, self.group('b', [25.0, 25.0, 25.0], start_gpu=49.0))
        self.assertEqual(result['result'], 'inconclusive (start temp)')

    def test_missing_frames_skipped(self):
        runs = [write_run(self.root / f'r{i}', [50] * 20) for i in range(3)]
        runs.append(write_run(self.root / 'aborted', None))
        runs.append(self.root / 'never-started')
        stats = self.tool.group_stats(runs)
        self.assertEqual(stats['runs'], 3)
        self.assertEqual([Path(d).name for d in stats['skipped']], ['aborted', 'never-started'])
        self.assertEqual(stats['avg_fps']['median'], 20.0)

    def test_start_temps(self):
        temps = self.tool.read_start_temps(write_run(self.root / 'r', [50] * 4, start_gpu=44.8))
        self.assertEqual(temps, {'gpu': 44.8, 'cpu7': 50.3, 'battery': 30.5})

    def test_series_lists_runs_in_order(self):
        runs = [write_run(self.root / 's1', [50] * 20, 45.0), self.root / 's2', write_run(self.root / 's3', [60] * 20, 71.0)]
        lines = self.tool.series_report('Sustained', runs).splitlines()
        self.assertEqual([line.split(' | ')[0] for line in lines[-3:]], ['| s1', '| s2', '| s3'])
        self.assertIn('71.0', lines[-1])
        self.assertIn('no result', lines[-2])

    def test_report_has_no_paths(self):
        runs = [write_run(self.root / f'r{i}', [50] * 20) for i in range(3)]
        report = self.tool.report([('A', self.tool.group_stats(runs)), ('B', self.tool.group_stats(runs))])
        self.assertNotIn(str(self.root), report)
        self.assertIn('| avg_fps |', report)

    def test_combination_evidence_gate_is_fail_closed(self):
        base_runs = [write_run(self.root / f'base{i}', [50] * 20) for i in range(3)]
        cand_runs = [write_run(self.root / f'cand{i}', [45] * 20) for i in range(3)]
        base = self.tool.group_stats(base_runs)
        cand = self.tool.group_stats(cand_runs)
        result = self.tool.verdict(base, cand, require_evidence=True)
        self.assertEqual(result['result'], 'inconclusive (evidence)')
        self.assertTrue(any('p1disp01.bin' in reason for reason in result['reasons']))


# As NativeMetal writes it (rust/native-metal-v2-ffi/src/lib.rs, the P0-1 report). {0} to {2} are the frame-correlation fields.
DUMP = """[NM-PROF-MULTI pid=7 submits=3/3 elided_empty=0] total=1.80ms gap=0.10ms (gmem=0.00ms/0 sys=1.20ms/3 cs=0.30ms/1 csind=0.20ms/1 blit=0.10ms/2 other=0.00ms) draws=30 bar=4
[NM-PROF pid=7 sub=#10 fence=500] total=0.60ms gap=0.0us (gmem=0.00ms sys=0.60ms cs=0.00ms csind=0.00ms blit=0.00ms other=0.00ms) entries=1 slots=4 draws=10 bar=1{0}
  #00 SYS+LRZ   512x384  mrt=4 tiles=0  draws=10   c0=f92/UBWCLS ds=f260/TLS bar=1 fl=... fs=9/0i80 W64 LZ ->   600.0 us
[NM-PROF pid=7 sub=#11 fence=501] total=0.60ms gap=40.0us (gmem=0.00ms sys=0.00ms cs=0.30ms csind=0.20ms blit=0.10ms other=0.00ms) entries=4 slots=8 draws=0 bar=2{1}
  #00 COMPUTE  5426x1    mrt=0 tiles=0  draws=0    c0=f0/LIN ds=none bar=1 fl=... ->   300.0 us
  #01 CS_IND     local=8x8x1 direct16B              bar=1 ->   200.0 us
  #02 BLIT_CBUF  bytes=416 UNALIGN64                  bar=0 ->    60.0 us
  #03 BLIT_CBUF  bytes=112 mod64ok                    bar=0 ->    40.0 us
[NM-PROF pid=7 sub=#12 fence=502] total=0.60ms gap=60.0us (gmem=0.00ms sys=0.60ms cs=0.00ms csind=0.00ms blit=0.00ms other=0.00ms) entries=2 slots=6 draws=20 bar=1{2}
  #00 SYS+LRZ   512x384  mrt=4 tiles=0  draws=12   c0=f92/UBWCLS ds=f260/TLS bar=3 fl=... fs=9/0i80 W64 LZ ->   500.0 us
  #01 SYSMEM   1024x768  mrt=1 tiles=0  draws=8    c0=f71/LINS ds=none bar=0 fl=... fs=2/0i5 W128 ->   100.0 us
"""
NEW_FIELDS = (' present=0 cpu_submit_us=100.0 gpu_ts=1000..12520',
              ' present=1 cpu_submit_us=200.0 gpu_ts=13288..24808',
              ' present=1 cpu_submit_us=300.0 gpu_ts=25960..37480')


class ProfAttribution(unittest.TestCase):
    def setUp(self):
        self.tool = load('parse_nm_prof')
        self.old = self.tool.parse_dump(DUMP.format('', '', ''))
        self.new = self.tool.parse_dump(DUMP.format(*NEW_FIELDS))

    def test_kind_totals_and_top_signature(self):
        result = self.tool.attribute(self.old)
        self.assertEqual(result['kinds'], {'SYS+LRZ': 1100.0, 'COMPUTE': 300.0, 'CS_IND': 200.0, 'SYSMEM': 100.0, 'BLIT': 100.0})
        top = result['top'][0]
        self.assertEqual((top['kind'], top['us'], top['count']), ('SYS+LRZ', 1100.0, 2))
        self.assertIn('512x384 mrt=4', top['sig'])
        self.assertEqual(result['gap_us'], 100.0)
        self.assertEqual([t['count'] for t in result['top'] if t['kind'] == 'BLIT'], [2])

    def test_legacy_dump_marks_missing(self):
        result = self.tool.attribute(self.old)
        self.assertEqual(result['latency'], 'missing')
        self.assertIsNone(result['frames'])
        self.assertIsNone(result['per_frame_ms'])
        self.assertEqual(self.tool.attribute(self.old, frames=2)['per_frame_ms']['SYS+LRZ'], 0.55)

    def test_frames_from_present_markers(self):
        result = self.tool.attribute(self.new, frames=9)
        self.assertEqual(result['frames'], 2)
        self.assertEqual(result['frame_gpu_ms'], [1.2, 0.6])

    def test_queue_time(self):
        # Ticks are 19.2 MHz: the submits start 52.1, 692.1 and 1352.1 us into the GPU clock and were handed over at 100, 200
        # and 300 us of the CPU clock. The first one waited least, so it fixes the offset between the clocks.
        latency = self.tool.attribute(self.new)['latency']
        self.assertEqual(latency['queue_us'], {'p50': 540.0, 'p95': 540.0, 'max': 1100.0})
        self.assertEqual(latency['exec_us'], {'p50': 600.0, 'p95': 600.0, 'max': 600.0})

    def test_blocking_capture_is_called_out(self):
        self.assertIn('profiler', self.tool.report(self.tool.attribute(self.old)))
        deferred = self.tool.parse_dump(DUMP.format(*NEW_FIELDS).replace('elided_empty=0]', 'elided_empty=0] deferred=1'))
        self.assertNotIn('profiler', self.tool.report(self.tool.attribute(deferred)))

    def test_single_submit_dump(self):
        text = DUMP.format('', '', '').split('\n', 1)[1]
        self.assertEqual(len(self.tool.parse_dump(text)['submits']), 3)
        self.assertIsNone(self.tool.parse_dump(text)['header'])

    def test_empty_dump_is_an_error(self):
        with self.assertRaises(ValueError):
            self.tool.parse_dump('nothing here\n')


def sample(i, d1, d2, lmh_d1, therm_cap, gpu, level=8, busy=90, tier=1, extra=''):
    return f"""== SAMPLE {i} t={i * 2}s
battery: st=4 pct=40 mv=4000 ma=-1500 temp=3850 fl=17 cyc=1536
version=1 available=1 sequence=17 mode=4 panel_off=0 thermal_level=1 gold_shed=0
d0 cpus=0-2 cores=A510/E mapped=1 enabled=1 ready=1 state_khz=787200 vote_khz=787200 vote_valid=1 busy_pm=0
d1 cpus=3-6 cores=A715+A710/M mapped=1 enabled=1 ready=1 state_khz={d1} vote_khz=2803200 vote_valid=1 busy_pm=727
d2 cpus=7 cores=X3/P mapped=1 enabled=1 ready=1 state_khz={d2} vote_khz=2956800 vote_valid=1 busy_pm=689
mem_bcm enabled=1 ready=1 tier={tier} mc0_vote=8191 sh0_vote=8191 acv_vote=0 mc0_unit=4200000 sh0_unit=4200000 sends=7894{extra}
[gpu dcvs] level={level} changes=1541 failed=0 busy={busy}% touch=13 therm_cap={therm_cap} cool=0
[thermal] n=16287 cpu0-2 86.0/92.7 cpu3-6 90.7/97.1 cpu7 {gpu + 5}/97.1 cpuss 86.8/92.3 gpu {gpu}/90.0 modem 79.2/81.2
[thermal lmh] d0 787/787 MHz en1 irq0 0/3fc/0 | d1 {lmh_d1}/2803 MHz en1 irq0 0/3f8/4 | d2 2956/2956 MHz en1 irq0 0/3f8/4
"""


class Samples(unittest.TestCase):
    def setUp(self):
        self.tool = load('parse_cp2077_samples')

    def test_samples_summary(self):
        text = sample(0, 2803200, 2956800, 2803, 100, 80.0) + sample(1, 1920000, 2342400, 1920, 130, 88.5, busy=60, tier=2)
        result = self.tool.summarise_samples(text)
        self.assertEqual(result['samples'], 2)
        self.assertEqual(result['d1_mhz'], {'median': 2361.6, 'p10': 1920.0})
        self.assertEqual(result['d2_mhz'], {'median': 2649.6, 'p10': 2342.4})
        self.assertEqual(result['lmh_clipped_pct'], 50.0)
        self.assertEqual(result['gpu_level'], {'8': 2})
        self.assertEqual(result['gpu_busy'], 75.0)
        self.assertEqual(result['therm_cap_delta'], 30)
        self.assertEqual(result['mem_bcm_tier'], {'1': 1, '2': 1})
        self.assertEqual((result['gpu_c_max'], result['cpu7_c_max']), (88.5, 93.5))
        self.assertEqual(result['battery_w'], 6.0)
        self.assertEqual(result['mem_bcm_votes'], 'missing')

    def test_window_leaves_out_loading(self):
        text = sample(0, 300000, 300000, 300, 100, 50.0) + sample(1, 2803200, 2956800, 2803, 100, 80.0) + sample(2, 2803200, 2956800, 2803, 109, 81.0)
        result = self.tool.summarise_samples(text, window=(2, 4))
        self.assertEqual((result['samples'], result['d1_mhz']['p10'], result['therm_cap_delta']), (2, 2803.2, 9))

    def test_mem_bcm_vote_counters(self):
        text = (sample(0, 2803200, 2956800, 2803, 100, 80.0, extra=' want=2 cap=1 clamps=10 fails=3') +
                sample(1, 2803200, 2956800, 2803, 100, 80.0, extra=' want=1 cap=1 clamps=14 fails=3'))
        self.assertEqual(self.tool.summarise_samples(text)['mem_bcm_votes'],
                         {'want': {'1': 1, '2': 1}, 'cap': {'1': 2}, 'clamps_delta': 4, 'fails_delta': 0})

    def test_ten_second_means(self):
        row = 'gov10s mhz=900/{}/2900 top_pct=0/{}/80 cpu_mean_pm=10,20,30,{},500,400,300,900\n'
        text = ''.join(sample(i, 2803200, 2956800, 2803, 100, 80.0) + row.format(mhz, top, busy)
                       for i, (mhz, top, busy) in enumerate(((2700, 90, 600), (2700, 90, 600), (2100, 30, 800))))
        self.assertEqual(self.tool.summarise_samples(text)['gov10s'], {
            'd0_mhz': 900.0, 'd1_mhz': 2700.0, 'd2_mhz': 2900.0, 'top_pct': [0.0, 90.0, 80.0],
            'cpu_busy_pct': [1.0, 2.0, 3.0, 60.0, 50.0, 40.0, 30.0, 90.0]})

    def test_lines_missing_on_the_tablet(self):
        result = self.tool.summarise_samples('== SAMPLE 0 t=0s\n[gpu dcvs] level=8 changes=1 busy=90% therm_cap=5 cool=0\n')
        self.assertEqual(result['d1_mhz'], 'missing')
        self.assertEqual(result['battery_w'], 'missing')
        self.assertEqual(result['gov10s'], 'missing')
        self.assertEqual(result['gpu_busy'], 90.0)


if __name__ == '__main__':
    unittest.main()
