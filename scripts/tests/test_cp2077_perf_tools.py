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

    def test_report_has_no_paths(self):
        runs = [write_run(self.root / f'r{i}', [50] * 20) for i in range(3)]
        report = self.tool.report([('A', self.tool.group_stats(runs)), ('B', self.tool.group_stats(runs))])
        self.assertNotIn(str(self.root), report)
        self.assertIn('| avg_fps |', report)


if __name__ == '__main__':
    unittest.main()
