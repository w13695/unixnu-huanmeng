"""Host tests of scripts/nm-perf/cp2077_bench.sh and cp2077_matrix.sh against a stand-in tablet: ssh and scp on the PATH run the
remote commands here, in a fake home directory, with stand-ins for the tablet's tools and for the game. They cover the script's
own flow (captures, sampling, what it restores), not the tablet.

    python3 -I -B -m unittest discover -s scripts/tests -v
"""
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

PERF = Path(__file__).resolve().parents[1] / 'nm-perf'
CDPR = 'Library/Application Support/CD Projekt Red/Cyberpunk 2077'
GAME = 'Library/Application Support/Steam/steamapps/common/Cyberpunk 2077/Cyberpunk2077.app/Contents/MacOS'

# Runs the remote command with the fake home, the fake /tmp and the stand-in tools; notes every call.
SSH = r'''#!/bin/zsh
case " $* " in *" -O exit "*) print exit >> $FAKE/ssh.log; exit 0 ;; *" -M -N -f "*) print master >> $FAKE/ssh.log; exit 0 ;; esac
print -r -- "${@[-1]}" >> $FAKE/ssh.log
cmd=${@[-1]//\/tmp\//$FAKE/tmp/}
HOME=$FAKE/home PATH=$FAKE/bin:/usr/bin:/bin exec zsh -c "${cmd//\/usr\/bin\//}"
'''
SCP = r'''#!/usr/bin/env python3
import glob, os, shutil, sys
fake, source, dest = os.environ['FAKE'], sys.argv[-2].split(':', 1)[1], sys.argv[-1]
path = fake + source if source.startswith('/tmp/') else os.path.join(fake, 'home', source.replace('\\', ''))
found = glob.glob(path)
for name in found:
    shutil.copy(name, dest)
sys.exit(not found)
'''
TOOLS = {
    'sysctl': r'''#!/bin/zsh
case ${@[-1]} in
  kern.unixnu_disp_diag) print '[gpu dcvs] level=8 changes=1 failed=0 busy=90% touch=1 therm_cap=7 cool=0'
    print '[thermal] n=1 cpu0-2 46.5/92.7 cpu3-6 47.5/97.1 cpu7 50.3/97.1 cpuss 46.7/92.3 gpu 44.8/92.3 modem 43.0/82.4' ;;
  kern.unixnu_charger_diag) print 'battery: st=4 pct=40 mv=4000 ma=-1500 temp=3050 fl=17 cyc=1' ;;
  kern.unixnu_cpufreq) print 'mem_bcm enabled=1 ready=1 tier=1 mc0_vote=1 sh0_vote=1 acv_vote=0 mc0_unit=1 sh0_unit=1 sends=1' ;;
  kern.bootargs) print 'gpu-acd=1' ;;
esac
''',
    'pgrep': '#!/bin/zsh\n[[ -s $FAKE/game.pid ]] && kill -0 $(<$FAKE/game.pid) 2>/dev/null && cat $FAKE/game.pid\n',
    'pkill': '#!/bin/zsh\n[[ -s $FAKE/game.pid ]] && kill $(<$FAKE/game.pid) 2>/dev/null\n',
    'caffeinate': '#!/bin/zsh\nwhile [[ $1 == -* ]]; do [[ $1 == -t ]] && shift; shift; done\n(( $# )) && exec "$@"\nexit 0\n',
    'nohup': '#!/bin/zsh\nexec "$@"\n',  # the real one wants a console, which a test run may not have
    'python3': '#!/bin/zsh\nprint 0\n',  # the only remote python is the check for a locked session
    'sleep': '#!/bin/zsh\nexec /bin/sleep $(( $1 / 3.0 ))\n',
    'osascript': '#!/bin/zsh\n', 'pmset': "#!/bin/zsh\nprint ' -InternalBattery-0 40%; discharging'\n",
    'lsof': '#!/bin/zsh\nprint n/fake/NativeAdrenoMetalV2.bundle\n', 'codesign': '#!/bin/zsh\nprint CDHash=abc\n',
}
# Writes a capture when triggered, and the benchmark result after $GAME_SECONDS.
FAKE_GAME = r'''#!/bin/zsh
zmodload zsh/zselect zsh/datetime
print $$ > $FAKE/game.pid
cmp -s "$FAKE/home/CDPR/UserSettings.json" "$FAKE/home/CDPR/UserSettings.json.bench-1024" && print yes > $FAKE/ran-with-bench-settings
done=0
while true; do
  if [[ -e $FAKE/tmp/nm_prof_trigger_$$ ]]; then
    rm $FAKE/tmp/nm_prof_trigger_$$
    print "[NM-PROF pid=$$ sub=#1 fence=$SECONDS] total=0.10ms gap=0.0us (sys=0.10ms) entries=1 slots=2 draws=1 bar=0\n  #00 SYSMEM 8x8 mrt=1 -> 100.0 us" > $FAKE/tmp/nm_prof_dump_$$.txt
  fi
  if (( !done && SECONDS >= GAME_SECONDS )); then
    R="$FAKE/home/CDPR/benchmarkResults/benchmark_$EPOCHSECONDS"; mkdir -p $R; cp $FAKE/result/* $R/; done=1
  fi
  zselect -t 5
done
'''.replace('CDPR', CDPR)


def executable(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


class FakeTablet(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.fake = Path(temp.name).resolve() / 'tablet'
        self.settings = self.fake / 'home' / CDPR
        (self.settings / 'benchmarkResults/benchmark_1').mkdir(parents=True)
        for name, text in (('UserSettings.json', 'mine'), ('UserSettings.json.bak-cd88bm', 'mine'), ('UserSettings.json.bench-1024', 'bench')):
            (self.settings / name).write_text(text)
        (self.fake / 'tmp').mkdir()
        (self.fake / 'result').mkdir()
        (self.fake / 'result/frames.csv').write_text('i, t\n' + ''.join(f'{i}, 50.0\n' for i in range(40)))
        (self.fake / 'result/summary.json').write_text(
            '{"Data": {"averageFps": 20, "minFps": 20, "maxFps": 20, "frameNumber": 40, "time": 2.0, "renderWidth": 1024, "renderHeight": 768}}')
        executable(self.fake / 'home' / GAME / 'Cyberpunk2077', FAKE_GAME)
        for name, text in TOOLS.items():
            executable(self.fake / 'bin' / name, text)
        self.local = self.fake.parent / 'local'
        executable(self.local / 'ssh', SSH)
        executable(self.local / 'scp', SCP)
        executable(self.local / 'sleep', TOOLS['sleep'])
        self.workspace = self.fake.parent / 'workspace'
        ssh = self.workspace / 'UniXNU/out/ssh'
        ssh.mkdir(parents=True)
        for name, text in (('tablet_ed25519', ''), ('known_hosts', ''), ('tablet-account', 'user'), ('tablet-address', 'tablet.test')):
            (ssh / name).write_text(text)
        self.env = dict(os.environ, FAKE=str(self.fake), UNIXNU_WORKSPACE=str(self.workspace), GAME_SECONDS='6',
                        PATH=f"{self.local}:{Path(sys.executable).parent}:{os.environ['PATH']}")
        self.env.pop('TABLET_ADDR', None)
        self.addCleanup(self.kill_game)

    def kill_game(self):
        pid = self.fake / 'game.pid'
        if pid.exists():
            try:
                os.kill(int(pid.read_text()), signal.SIGKILL)
            except ProcessLookupError:
                pass

    def game_running(self):
        pid = self.fake / 'game.pid'
        if not pid.exists():
            return False
        try:
            os.kill(int(pid.read_text()), 0)
        except ProcessLookupError:
            return False
        return True

    def run_dir(self, label):
        return self.workspace / 'UniXNU/out/bench' / label

    def bench(self, *args, **kwargs):
        return subprocess.run([PERF / 'cp2077_bench.sh', *args], env=self.env, text=True, capture_output=True, timeout=90, **kwargs)


class Bench(FakeTablet):
    def test_captures_samples_and_result(self):
        done = self.bench('run1', '--prof-at', '3', '--prof-at', '1', '--sample', '2', '--ambient', '24')
        out = self.run_dir('run1')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        first, second = (out / 'p01-1s.txt').read_text(), (out / 'p01-3s.txt').read_text()
        self.assertNotEqual(first, second)  # each capture is its own, not the first one twice
        self.assertIn('| SYSMEM |', (out / 'p01-1s.md').read_text())
        self.assertIn('20 Avg FPS', (out / 'summary.txt').read_text())
        self.assertIn('"over50_pct": 0.0', (out / 'metrics.json').read_text())
        self.assertIn("mem_bcm_tier: {'1': ", (out / 'samples-summary.txt').read_text())
        telemetry = (out / 'telemetry.txt').read_text()
        self.assertTrue(telemetry.startswith('label=run1 envs= prof_at=1 3 sample=2 ambient=24 pre=none\n== PRE\n'))
        self.assertIn('gpu-acd=1', telemetry)
        self.assertEqual((self.fake / 'ran-with-bench-settings').read_text(), 'yes\n')
        self.assertEqual((self.settings / 'UserSettings.json').read_text(), 'mine')
        self.assertFalse(self.game_running())
        calls = (self.fake / 'ssh.log').read_text().splitlines()
        self.assertEqual((calls[0], calls[-1]), ('master', 'exit'))

    def test_interrupted_run_restores_the_settings(self):
        self.env['GAME_SECONDS'] = '1000'
        process = subprocess.Popen([PERF / 'cp2077_bench.sh', 'run1', '--sample', '2'], env=self.env, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(process.stdout.close)
        for _ in range(200):
            if self.game_running():
                break
            time.sleep(0.1)
        self.assertEqual((self.settings / 'UserSettings.json').read_text(), 'bench')
        process.send_signal(signal.SIGINT)
        self.assertEqual(process.wait(timeout=30), 130)
        self.assertEqual((self.settings / 'UserSettings.json').read_text(), 'mine')
        self.assertFalse(self.game_running())

    def test_missing_ssh_files(self):
        self.env['UNIXNU_WORKSPACE'] = str(self.fake)
        done = self.bench('run1')
        self.assertEqual(done.returncode, 2)
        self.assertIn('UNIXNU_WORKSPACE', done.stderr)


class Matrix(FakeTablet):
    def matrix(self, *args):
        return subprocess.run([PERF / 'cp2077_matrix.sh', *args], env=self.env, text=True, capture_output=True, timeout=240)

    def test_dry_run_order(self):
        done = self.matrix('m', '--a', 'X=1', '--b', 'X=2 Y=3', '--reps', '3', '--dry-run')
        self.assertEqual(done.returncode, 0, done.stderr)
        runs = [line.split() for line in done.stdout.splitlines() if 'cp2077_bench.sh' in line]
        self.assertEqual([run[1] for run in runs], ['m-a1', 'm-b1', 'm-b2', 'm-a2', 'm-a3', 'm-b3', 'm-s-01'])
        self.assertTrue(all('--cool 50' in ' '.join(run) for run in runs[:6]))
        self.assertNotIn('--cool', runs[6])
        self.assertEqual((runs[0][-1:], runs[1][-2:], runs[6][-1:]), (['X=1'], ['X=2', 'Y=3'], ['X=1']))
        self.assertFalse((self.fake / 'ssh.log').exists())

    def test_single_group_is_a_baseline(self):
        done = self.matrix('m', '--reps', '3', '--sustain-min', '0', '--dry-run')
        runs = [line.split()[1] for line in done.stdout.splitlines() if 'cp2077_bench.sh' in line]
        self.assertEqual(runs, ['m-a1', 'm-a2', 'm-a3'])

    def test_runs_and_reports(self):
        self.env['GAME_SECONDS'] = '2'
        done = self.matrix('m', '--b', 'X=2', '--b-pre', 'echo b >> /tmp/pre.log', '--reps', '1', '--cool', '0', '--sustain-min', '0.05',
                           '--sustain-group', 'b', '--sample', '0')
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        report = (self.run_dir('m-matrix.md')).read_text()
        self.assertIn('**B against A: insufficient**', report)
        self.assertIn('Sustained', report)
        self.assertNotIn(str(self.workspace), report)
        # Before B's short run and before the sustained phase of B.
        self.assertEqual((self.fake / 'tmp/pre.log').read_text(), 'b\nb\n')


if __name__ == '__main__':
    unittest.main()
