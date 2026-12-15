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


if __name__ == '__main__':
    unittest.main()
