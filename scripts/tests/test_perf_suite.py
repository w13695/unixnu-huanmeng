"""Host unit tests for Phase 0 / Wave 1 perf-suite harness, analyzer, eco probe, and upgraded CP2077 scripts.

All inputs are synthetic and local: never connects to a real tablet.

    python3 -I -B -m unittest discover -s scripts/tests -p 'test_*.py' -v
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PERF_SUITE = REPO_ROOT / 'scripts/perf-suite'
NM_PERF = REPO_ROOT / 'scripts/nm-perf'
PLAN_PATH = REPO_ROOT / 'docs/superpowers/plans/2026-12-17-sheng-perf-suite-desktop-cp2077-30fps-ecosystem-plan.md'

P1DISP_HDR = struct.Struct('<8sIIQII')
P1DISP_REC = struct.Struct('<QQQQIIIHBB')


def load_mod(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_exec(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def write_cp2077_run(
    directory: Path,
    times: list[float],
    *,
    render: tuple[int, int] = (1024, 768),
    start_gpu: float = 45.0,
    env_profile: str | None = 'unplugged-ambient',
    preset: str | None = '1024x768',
    driver_cdhash: str | None = 'deadbeef1234',
    pri48r: int = 1,
    fps_override: float | None = None,
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    rows = ['Frame index, Frame time (ms), FSR3 Frame Generation (ms), CPU memory (MB), GPU memory (MB)']
    rows += [f'{i}, {t:.2f}, {t:.2f}, 2200.0, 1900.0' for i, t in enumerate(times)]
    (directory / 'frames.csv').write_text('\n'.join(rows) + '\n')
    avg_fps = fps_override if fps_override is not None else 1000.0 * len(times) / sum(times)
    (directory / 'summary.json').write_text(json.dumps({
        'Data': {
            'averageFps': avg_fps,
            'minFps': 1000.0 / max(times),
            'maxFps': 1000.0 / min(times),
            'frameNumber': len(times),
            'time': sum(times) / 1000.0,
            'renderWidth': render[0],
            'renderHeight': render[1],
        }
    }))
    telem = [
        f'label={directory.name} envs= prof_at= sample=2 ambient=24 pre=none',
        '== PRE',
        '[gpu dcvs] level=3 changes=10 failed=0 busy=0% touch=1 therm_cap=0 cool=0',
        f'[thermal] n=100 cpu0-2 45.0/92.7 cpu3-6 46.0/97.1 cpu7 49.0/97.1 cpuss 46.0/92.3 gpu {start_gpu}/92.3 modem 42.0/82.4',
        'battery: st=4 pct=70 mv=4000 ma=-1000 temp=3000 fl=17 cyc=10',
        '== SETUP',
        'gpu-acd=1',
        '== META',
    ]
    if preset is not None:
        telem.append(f'preset={preset}')
    if env_profile is not None:
        telem.append(f'env_profile={env_profile}')
    telem.append(f'expect_render={render[0]}x{render[1]}')
    telem.append('== MID t=85s')
    if driver_cdhash is not None:
        telem.append(f'driver CDHash={driver_cdhash}')
    telem.append(f'threads_mid pri48r={pri48r} rt_threads={pri48r}')
    (directory / 'telemetry.txt').write_text('\n'.join(telem) + '\n')
    (directory / 'run_meta.json').write_text(json.dumps({
        'label': directory.name,
        'preset': preset,
        'env_profile': env_profile,
        'driver_cdhash': driver_cdhash,
        'pri48r_threads': pri48r,
        'expect_render': f'{render[0]}x{render[1]}',
        'crash_reports_delta': 0,
    }, indent=2) + '\n')
    return directory


def pack_p1disp01(intervals_us: list[int], t0_us: int = 100_000_000) -> bytes:
    recs = bytearray()
    cur = t0_us
    for idx, dt in enumerate(intervals_us, 1):
        cur += dt
        recs += P1DISP_REC.pack(cur, cur - 1000, cur - 2000, 0x1000 + idx, idx, idx, 500, 120, idx % 3, 1)
    hdr = P1DISP_HDR.pack(b'P1DISP01', 1, P1DISP_REC.size, len(intervals_us), len(intervals_us), 0)
    return bytes(hdr + recs)


class PlanAndHygieneTest(unittest.TestCase):
    def test_plan_persisted_with_valid_relative_links_and_no_secrets(self):
        self.assertTrue(PLAN_PATH.is_file(), f'Missing persisted plan: {PLAN_PATH}')
        text = PLAN_PATH.read_text()
        self.assertNotIn('file://', text)
        self.assertNotIn('/Users/', text)
        self.assertNotIn('Co-Authored-By', text)
        self.assertNotIn('Generated with Claude', text)
        # Verify every local relative markdown link resolves cleanly
        for rel in re.findall(r'\]\((\.\./[^)]+)\)', text):
            target = (PLAN_PATH.parent / rel).resolve()
            self.assertTrue(target.exists(), f'Broken relative link in plan: {rel} -> {target}')

    def test_no_hardcoded_lan_ips_or_ai_signatures_in_suite_files(self):
        files = [
            PLAN_PATH,
            PERF_SUITE / 'sheng_perf_suite.py',
            PERF_SUITE / 'desktop_interaction_bench.js',
            PERF_SUITE / 'analyze_run.py',
            PERF_SUITE / 'eco_probe.py',
            NM_PERF / 'cp2077_bench.sh',
            NM_PERF / 'cp2077_matrix.sh',
            NM_PERF / 'cp2077_compare.py',
            REPO_ROOT / 'scripts/nm-gpubench/nm_gpubench.mm',
        ]
        lan_re = re.compile(r'\b(?:192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+)\b')
        for f in files:
            content = f.read_text()
            self.assertIsNone(lan_re.search(content), f'Hardcoded LAN IP found in {f.name}')
            self.assertNotIn('Co-Authored-By:', content, f'AI signature found in {f.name}')
            self.assertNotIn('Generated with Claude', content, f'AI signature found in {f.name}')


class AnalyzeRunTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.mod = load_mod(PERF_SUITE / 'analyze_run.py', 'analyze_run')

    def test_multi_source_parse_and_bottleneck_classification(self):
        d = write_cp2077_run(self.root / 'wave0-run', [50.0] * 40, pri48r=0)
        # Add samples.txt showing LMh clipping + mem_bcm clamps
        (d / 'samples.txt').write_text(
            '== SAMPLE 0 t=0s\n'
            'battery: st=4 pct=60 mv=4000 ma=-2500 temp=3500 fl=17 cyc=10\n'
            'd1 cpus=3-6 state_khz=2803200 vote_khz=2803200\n'
            'd2 cpus=7 state_khz=2956800 vote_khz=2956800\n'
            'mem_bcm enabled=1 ready=1 tier=1 want=2 cap=1 clamps=10 fails=1\n'
            '[gpu dcvs] level=8 changes=5 failed=0 busy=72% therm_cap=10 cool=0\n'
            '[thermal] n=1 cpu0-2 80.0/92.7 cpu3-6 89.0/97.1 cpu7 92.5/97.1 cpuss 87.0/92.3 gpu 87.2/92.3\n'
            '[thermal lmh] d1 1920/2803 MHz | d2 2956/2956 MHz\n'
            '== SAMPLE 1 t=2s\n'
            'battery: st=4 pct=59 mv=3990 ma=-2600 temp=3600 fl=17 cyc=10\n'
            'd1 cpus=3-6 state_khz=1920000 vote_khz=2803200\n'
            'd2 cpus=7 state_khz=2400000 vote_khz=2956800\n'
            'mem_bcm enabled=1 ready=1 tier=1 want=2 cap=1 clamps=15 fails=2\n'
            '[gpu dcvs] level=8 changes=8 failed=0 busy=74% therm_cap=35 cool=0\n'
            '[thermal] n=2 cpu0-2 82.0/92.7 cpu3-6 91.0/97.1 cpu7 93.8/97.1 cpuss 88.0/92.3 gpu 88.1/92.3\n'
            '[thermal lmh] d1 1600/2803 MHz | d2 2400/2956 MHz\n'
        )
        # Add P0-1 capture dominated by SYS+LRZ (W64) + CS_IND
        (d / 'p01-63s.txt').write_text(
            '[NM-PROF-MULTI pid=7 submits=2/2 elided_empty=0] deferred=1 total=2.00ms gap=0.10ms\n'
            '[NM-PROF pid=7 sub=#1 fence=10] total=1.10ms gap=0.0us entries=1 slots=2 draws=10 bar=1 present=0 cpu_submit_us=100.0 gpu_ts=1920..23040\n'
            '  #00 SYS+LRZ 512x384 mrt=4 fs=32/0i141 W64 -> 1100.0 us\n'
            '[NM-PROF pid=7 sub=#2 fence=11] total=0.90ms gap=50.0us entries=1 slots=2 draws=0 bar=1 present=1 cpu_submit_us=200.0 gpu_ts=24000..41280\n'
            '  #00 CS_IND local=64x1x1 direct16B -> 900.0 us\n'
        )
        # Add ps -M without PRI 48R
        (d / 'ps_threads_mid.txt').write_text(
            'USER PID TT %CPU STAT PRI STIME UTIME COMMAND\n'
            'user 123 ?? 85.0 R 31T 0:10.00 0:20.00 Cyberpunk2077\n'
        )
        parsed = self.mod.parse_run_directory(d)
        cats = {b['category'] for b in parsed['bottlenecks']}
        self.assertIn('THERMAL_LMH_CLIFF', cats)
        self.assertIn('MEM_BCM_BANDWIDTH_CLAMP', cats)
        self.assertIn('CPU_SUBMIT_OR_PRIORITY_STARVATION', cats)
        self.assertIn('GPU_SYS_LRZ_DOMINANT', cats)
        self.assertIn('GPU_COMPUTE_INDIRECT_DOMINANT', cats)
        md = self.mod.render_single_markdown(parsed)
        self.assertNotIn(str(self.root), md)
        self.assertIn('THERMAL_LMH_CLIFF', md)

    def test_desktop_p1disp01_and_ws_submit_bottleneck(self):
        d = self.root / 'desk-lag'
        d.mkdir()
        t0_us = 100_000_000
        # Mix of 8.33ms frames + 20ms + 40ms spikes (>33.3ms)
        intervals = [8333] * 10 + [20000] * 4 + [40000] * 2
        t1_us = t0_us + sum(intervals) + 1000
        (d / 'p1disp01.bin').write_bytes(pack_p1disp01(intervals, t0_us=t0_us))
        (d / 't0_disp_diag.txt').write_text(
            f'[disp clock] uptime_us={t0_us} mach_abs=1\n'
            '[mfb lag] -2=0 -1=0 0=100 +1=10 +2=0 +3=0 4+=0 unk=0\n'
            '[direct scanout] flips=100 waits>=8ms=5\n'
            '[submit us] n=100 total=10000 publish=8000\n'
        )
        (d / 't1_disp_diag.txt').write_text(
            f'[disp clock] uptime_us={t1_us} mach_abs=2\n'
            '[mfb lag] -2=0 -1=0 0=110 +1=15 +2=3 +3=0 4+=2 unk=0\n'
            '[direct scanout] flips=120 waits>=8ms=15\n'
            '[submit us] n=200 total=26500 publish=21500\n'
        )
        (d / 'ps_ws_threads.txt').write_text(
            'USER PID TT %CPU STAT PRI STIME UTIME COMMAND\n'
            '_windowserver 188 ?? 62.0 R 47T 1:00.00 2:00.00 WindowServer\n'
        )
        parsed = self.mod.parse_run_directory(d)
        self.assertEqual(parsed['p1disp01']['over_33p3ms_count'], 2)
        self.assertLess(parsed['p1disp01']['hit_120hz_pct'], 80.0)
        self.assertEqual(parsed['threads']['ps_ws_threads']['pri79r_count'], 0)
        cats = {b['category'] for b in parsed['bottlenecks']}
        self.assertIn('DESKTOP_WS_SUBMIT_BOTTLENECK', cats)

    def test_critical_fault_blocks_and_returns_nonzero(self):
        d = self.root / 'fault-run'
        d.mkdir()
        (d / 'windowserver.log').write_text('2026-12-17 WindowServer: command buffer failed with GPU hang\n')
        (d / 'disp_diag.txt').write_text('[gpu] gpu_fault_reset=1 ContextFaultCount=2\n')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.mod.main([str(d), '--json'])
        self.assertEqual(rc, 1)
        out = json.loads(buf.getvalue())
        self.assertEqual(out['bottlenecks'][0]['category'], 'FAULT_OR_ERROR_GATE')

    def test_ab_guard_rejects_mismatched_env_preset_and_cdhash(self):
        a = write_cp2077_run(self.root / 'a', [40.0] * 30, env_profile='unplugged-ambient', preset='1024x768', driver_cdhash='aaa111')
        b_env = write_cp2077_run(self.root / 'b_env', [30.0] * 30, env_profile='cooler-or-ac', preset='1024x768', driver_cdhash='aaa111')
        b_pre = write_cp2077_run(self.root / 'b_pre', [30.0] * 30, render=(1024, 724), env_profile='unplugged-ambient', preset='1024x724-q3', driver_cdhash='aaa111')
        b_drv = write_cp2077_run(self.root / 'b_drv', [30.0] * 30, env_profile='unplugged-ambient', preset='1024x768', driver_cdhash='bbb222')

        self.assertEqual(self.mod.compare_two_runs(a, b_env)['guard']['verdict'], 'refused (env_profile)')
        self.assertEqual(self.mod.compare_two_runs(a, b_pre)['guard']['verdict'], 'refused (preset)')
        self.assertEqual(self.mod.compare_two_runs(a, b_drv)['guard']['verdict'], 'refused (driver_cdhash)')
        # Explicitly permitting cross-build driver change succeeds
        ok = self.mod.compare_two_runs(a, b_drv, allow_driver_change=True)
        self.assertTrue(ok['guard']['passed'])
        self.assertIn('cp2077', ok['deltas'])
        # CLI exits 3 on refusal and emits refusal JSON
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.mod.main(['--compare', str(a), str(b_env), '--json'])
        self.assertEqual(rc, 3)
        self.assertEqual(json.loads(buf.getvalue())['guard']['verdict'], 'refused (env_profile)')


class EcoProbeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.mod = load_mod(PERF_SUITE / 'eco_probe.py', 'eco_probe')

    def test_inventory_and_rosetta_parser(self):
        sample = (
            '=== APPS_SYSTEM ===\n'
            '3DMark.app\nGeekbench 6.app\nPlayCover.app\nSafari.app\n'
            '=== APPS_USER ===\n'
            'Dolphin.app\nPrism Launcher.app\n'
            '=== STEAM_COMMON ===\n'
            'Cyberpunk 2077\ndota 2 beta\nNo Man\'s Sky\n'
            '=== PLAYCOVER_APPS ===\n'
            'GenshinImpact.app\n'
            '=== CLI_TOOLS ===\n'
            'vulkaninfo=/opt/homebrew/bin/vulkaninfo\n'
            '=== ROSETTA_CHECK ===\n'
            'arm64\noahd_binary=absent\noahd_running=0\narch_x86_64=unavailable_rc_86\n'
        )
        inv = self.mod.parse_inventory_output(sample)
        cats = inv['ecosystem_matches']
        self.assertIn('E1_native_metal3', cats)
        self.assertIn('E2_opengl_over_metal', cats)
        self.assertIn('E3_moltenvk_emus', cats)
        self.assertIn('E4_playcover_ios', cats)
        self.assertEqual(inv['rosetta2_boundary']['oahd_binary'], 'absent')
        self.assertEqual(inv['rosetta2_boundary']['arch_x86_64'], 'unavailable_rc_86')

    def test_offline_metallib_static_and_compiler_ranking(self):
        corp = self.root / 'corpus'
        corp.mkdir()
        (corp / 'game1.metallib').write_bytes(
            b'MTLB\x00\x00\x00\x00 air.fast_sin.f32 air.mesh_set_primitive_count air.ray_intersect.f32 '
        )
        (corp / 'game2.metallib').write_bytes(
            b'\xca\xfe\xba\xbe\x00\x00\x00\x01MTLB air.ray_intersect.f32 air.simdgroup_matrix_multiply_accumulate '
        )
        (corp / 'not_a_lib.metallib').write_bytes(b'NOT_MTLB_DATA')

        res = self.mod.scan_metallib_corpus([corp])
        self.assertEqual(res['mode'], 'static')
        self.assertEqual((res['files_scanned'], res['valid_mtlb'], res['non_mtlb']), (3, 2, 1))
        ranked = res['missing_air_intrinsics_ranked']
        self.assertEqual(ranked[0]['intrinsic'], 'air.ray_intersect.f32')
        self.assertEqual(ranked[0]['count'], 2)

        # Fake compiler worker test
        fake_comp = self.root / 'fake_nm_air_precompile.py'
        make_exec(
            fake_comp,
            '#!/usr/bin/env python3\nimport json\n'
            'print(json.dumps({"entries": 10, "pass": 7, "fail": 3, "errs": {"unsupported intrinsic air.bfloat_fma": 2, "unsupported air.ray_intersect": 1}}))\n',
        )
        cres = self.mod.scan_metallib_corpus([corp], compiler_bin=fake_comp)
        self.assertEqual(cres['mode'], 'compiler')
        self.assertEqual((cres['entries'], cres['pass'], cres['fail']), (20, 14, 6))
        self.assertEqual(cres['missing_air_intrinsics_ranked'][0]['intrinsic'], 'air.bfloat_fma')
        self.assertEqual(cres['missing_air_intrinsics_ranked'][0]['count'], 4)

    def test_hw_caps_parser(self):
        raw = (
            '=== METAL_JXA ===\n'
            '{"metal":{"name":"Adreno 740","argument_buffers_tier":2,"families":{"apple7":true,"metal3":true}},'
            '"textures":{"etc2_rgb8":true,"astc_4x4_ldr":true,"imageblock_tg_mem_ok":true},'
            '"game_controllers":[{"vendor":"DualSense","category":"Gamepad","extended_gamepad":true}]}\n'
            '=== VULKANINFO ===\n'
            'apiVersion = 1.3.296\ndeviceName = Adreno 740 (MoltenVK)\n'
            '=== MTL_HUD ===\n'
            'metal_framework=present\nmetal_hud_default=unset\n'
            '=== AUDIO ===\n'
            'Default Output Device: Yes\n'
        )
        caps = self.mod.parse_hw_caps_output(raw)
        self.assertEqual(caps['metal']['argument_buffers_tier'], 2)
        self.assertTrue(caps['textures']['etc2_rgb8'])
        self.assertTrue(caps['textures']['astc_4x4_ldr'])
        self.assertEqual(caps['vulkan_moltenvk']['api_version'], '1.3.296')
        self.assertEqual(len(caps['game_controllers']), 1)
        self.assertTrue(caps['mtl_hud']['env_opt_in_supported'])

    def test_precompile_report_and_dry_run(self):
        rep_path = self.root / 'precompile_summary.json'
        rep_path.write_text(json.dumps({
            'unique_blobs': 5, 'valid_mtlb_blobs': 4, 'non_mtlb_blobs': 1,
            'entries': 100, 'pass': 90, 'fail': 10, 'pass_rate_pct': 90.0,
            'top_errors': [['unsupported intrinsic air.mesh_set_vertex', 6], ['unsupported air.ray_intersect', 4]],
        }))
        parsed = self.mod.parse_precompile_report(rep_path)
        self.assertEqual(parsed['missing_air_intrinsics_ranked'][0]['intrinsic'], 'air.mesh_set_vertex')
        self.assertEqual(parsed['missing_air_intrinsics_ranked'][0]['count'], 6)

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.mod.main(['--mode', 'all', '--dry-run'])
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(buf.getvalue())['dry_run'])


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.mod = load_mod(PERF_SUITE / 'sheng_perf_suite.py', 'sheng_perf_suite')

    def test_dry_run_all_suites_and_both_presets(self):
        res = subprocess.run(
            [
                sys.executable, '-I', '-B', str(PERF_SUITE / 'sheng_perf_suite.py'),
                '--suite', 'all', '--preset', 'both', '--env-profile', 'cooler-or-ac',
                '--host', 'tester@tablet.local', '--label', 'dry-check', '--dry-run', '--json',
            ],
            env=dict(os.environ, UNIXNU_WORKSPACE=str(self.root)),
            capture_output=True, text=True, check=True,
        )
        plan = json.loads(res.stdout)
        self.assertEqual(plan['env_profile'], 'cooler-or-ac')
        self.assertEqual(plan['presets_expanded'], ['1024x768', '1024x724-q3'])
        self.assertTrue(plan['manage_agents'])
        cp_actions = [a for a in plan['actions'] if a['suite'] == 'cp2077']
        self.assertEqual([a['preset'] for a in cp_actions], ['1024x768', '1024x724-q3'])
        self.assertTrue(all('--env-profile' in a['command'] and 'cooler-or-ac' in a['command'] for a in cp_actions))

    def test_controlmaster_and_unconditional_agent_restore_on_error(self):
        # Fake ssh on PATH logging every invocation to verify stop -> error -> restore -> exit order
        fake_bin = self.root / 'bin'
        log_file = self.root / 'ssh_calls.log'
        make_exec(
            fake_bin / 'ssh',
            f'#!/bin/zsh\n'
            f'case " $* " in\n'
            f'  *" -M -N -f "*) print master >> "{log_file}"; exit 0 ;;\n'
            f'  *" -O exit "*) print exit >> "{log_file}"; exit 0 ;;\n'
            f'esac\n'
            f'print -r -- "${{@[-1]}}" >> "{log_file}"\n'
            f'exit 0\n',
        )
        ws = self.root / 'ws'
        ssh_dir = ws / 'UniXNU/out/ssh'
        ssh_dir.mkdir(parents=True)
        for name, val in (('tablet_ed25519', ''), ('known_hosts', ''), ('tablet-account', 'u'), ('tablet-address', 'tablet.test')):
            (ssh_dir / name).write_text(val)

        old_path = os.environ.get('PATH', '')
        old_ws = os.environ.get('UNIXNU_WORKSPACE')
        os.environ['PATH'] = f'{fake_bin}:{old_path}'
        os.environ['UNIXNU_WORKSPACE'] = str(ws)
        try:
            with self.assertRaises(RuntimeError):
                with self.mod.SingleSSHControlMaster(manage_agents=True, log_dir=self.root / 'logs') as ssh:
                    ssh.run_text('echo hello-work')
                    raise RuntimeError('simulated mid-suite failure')
        finally:
            os.environ['PATH'] = old_path
            if old_ws is None:
                os.environ.pop('UNIXNU_WORKSPACE', None)
            else:
                os.environ['UNIXNU_WORKSPACE'] = old_ws

        calls = log_file.read_text().splitlines()
        self.assertEqual(calls[0], 'master')
        self.assertIn('launchctl disable', calls[1])
        self.assertIn('com.apple.duetexpertd', calls[1])
        self.assertEqual(calls[2], 'echo hello-work')
        self.assertIn('launchctl enable', calls[3])
        self.assertEqual(calls[-1], 'exit')

    def test_orchestrator_compare_delegation_and_strict_refusal(self):
        a = write_cp2077_run(self.root / 'cmp_a', [45.0] * 30, env_profile='unplugged-ambient', preset='1024x768', driver_cdhash='c1')
        b_ok = write_cp2077_run(self.root / 'cmp_b_ok', [32.0] * 30, env_profile='unplugged-ambient', preset='1024x768', driver_cdhash='c1')
        b_bad = write_cp2077_run(self.root / 'cmp_b_bad', [32.0] * 30, env_profile='cooler-or-ac', preset='1024x768', driver_cdhash='c1')

        r_ok = subprocess.run(
            [sys.executable, '-I', '-B', str(PERF_SUITE / 'sheng_perf_suite.py'), '--compare', str(a), str(b_ok), '--json'],
            capture_output=True, text=True,
        )
        self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
        self.assertTrue(json.loads(r_ok.stdout)['guard']['passed'])

        r_bad = subprocess.run(
            [sys.executable, '-I', '-B', str(PERF_SUITE / 'sheng_perf_suite.py'), '--compare', str(a), str(b_bad), '--json'],
            capture_output=True, text=True,
        )
        self.assertEqual(r_bad.returncode, 3)
        self.assertEqual(json.loads(r_bad.stdout)['guard']['verdict'], 'refused (env_profile)')

    def test_run_cpu_suite_multiprocess_fnocache_quoting_and_real_timestamp(self):
        # 1. Execute the generated CPU/pmap/UFS probe script locally at tiny scale to verify
        #    8 distinct OS processes (not GIL-bound threads) and macOS F_NOCACHE bypass.
        script = self.mod.build_cpu_probe_script(iters_1t=5_000, iters_8t=5_000, workers=8, pmap_blocks=2, pmap_block_mb=1, ufs_mb=1)
        self.assertNotIn('threading', script)
        self.assertIn('subprocess.Popen', script)
        self.assertIn('F_NOCACHE', script)
        res = subprocess.run([sys.executable, '-I', '-B', '-c', script], capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data['cpu_8t_workers'], 8)
        if sys.platform == 'darwin':
            self.assertTrue(data['ufs_nocache_enabled'])
        self.assertGreater(data['ufs_seq_read_mbps'], 0.0)

        # 2. Verify run_cpu_suite quotes/sanitizes remote temp paths and uses real elapsed timestamp
        recorded_cmds: list[str] = []
        copied_paths: list[str] = []

        class FakeSSH:
            def run_text(self, cmd, stdin_text=None, timeout=120):
                recorded_cmds.append(cmd)
                return subprocess.CompletedProcess(['ssh'], 0, stdout='== SAMPLE 0 t=0s\n[gpu dcvs] level=1 changes=0 busy=0% therm_cap=0 cool=0\n', stderr='')

            def scp_from(self, remote_path, local_path, timeout=120):
                copied_paths.append(remote_path)
                local_path.write_text('{"cpu_8t_workers": 8, "ufs_nocache_enabled": true}\n')
                return True

        fake_args = type('Args', (), {'label': 'my label; rm -rf /', 'env_profile': 'unplugged-ambient', 'no_manage_agents': False})()
        out_dir = self.root / 'cpu_out'
        self.mod.run_cpu_suite(FakeSSH(), out_dir, fake_args)
        self.assertEqual(len(recorded_cmds), 2)  # main command + finally rm -f
        main_cmd, rm_cmd = recorded_cmds
        self.assertNotIn('t=10s', main_cmd)
        self.assertIn('S=$(date +%s)', main_cmd)
        self.assertIn('t=$(( $(date +%s) - S ))s', main_cmd)
        self.assertNotIn('; rm -rf /', main_cmd)
        self.assertNotIn('; rm -rf /', rm_cmd)
        self.assertEqual(len(copied_paths), 1)
        self.assertRegex(copied_paths[0], r'^/private/tmp/sheng_cpu_[A-Za-z0-9_.-]+\.json$')


class UpgradedCp2077ScriptsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.cmp = load_mod(NM_PERF / 'cp2077_compare.py', 'cp2077_compare')

    def test_compare_strict_refusal_on_env_preset_and_cdhash(self):
        base = [write_cp2077_run(self.root / f'a{i}', [50.0] * 40, env_profile='unplugged-ambient', preset='1024x768', driver_cdhash='cd1111') for i in range(3)]
        cool = [write_cp2077_run(self.root / f'c{i}', [33.0] * 40, env_profile='cooler-or-ac', preset='1024x768', driver_cdhash='cd1111') for i in range(3)]
        b724 = [write_cp2077_run(self.root / f'q{i}', [33.0] * 40, render=(1024, 724), env_profile='unplugged-ambient', preset='1024x724-q3', driver_cdhash='cd1111') for i in range(3)]
        newd = [write_cp2077_run(self.root / f'd{i}', [33.0] * 40, env_profile='unplugged-ambient', preset='1024x768', driver_cdhash='cd2222') for i in range(3)]

        s_base = self.cmp.group_stats(base)
        self.assertEqual(self.cmp.verdict(s_base, self.cmp.group_stats(cool))['result'], 'refused (env_profile)')
        self.assertEqual(self.cmp.verdict(s_base, self.cmp.group_stats(b724))['result'], 'refused (preset)')
        self.assertEqual(self.cmp.verdict(s_base, self.cmp.group_stats(newd))['result'], 'refused (driver_cdhash)')
        self.assertEqual(self.cmp.verdict(s_base, self.cmp.group_stats(newd), allow_driver_change=True)['result'], 'pass')

        # Mixed env_profile within a single group is also refused
        mixed = self.cmp.group_stats([base[0], base[1], cool[0]])
        self.assertEqual(self.cmp.verdict(s_base, mixed)['result'], 'refused (env_profile)')

        # CLI returns exit code 3 on refusal
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.cmp.main(['--group', f'A={",".join(str(p) for p in base)}', '--group', f'B={",".join(str(p) for p in cool)}', '--json'])
        self.assertEqual(rc, 3)
        self.assertEqual(json.loads(buf.getvalue())['verdicts']['B']['result'], 'refused (env_profile)')

    def test_cp2077_bench_1024x724_q3_derivation_and_manage_agents(self):
        fake = self.root / 'tablet'
        cdpr = fake / 'home/Library/Application Support/CD Projekt Red/Cyberpunk 2077'
        game_dir = fake / 'home/Library/Application Support/Steam/steamapps/common/Cyberpunk 2077/Cyberpunk2077.app/Contents/MacOS'
        (cdpr / 'benchmarkResults/benchmark_1').mkdir(parents=True)
        orig_json = json.dumps({'data': [
            {'group_name': '/video/display', 'options': [{'name': 'Resolution', 'value': '1524x1016'}]},
            {'group_name': '/graphics/basic', 'options': [{'name': 'AMD_FSR2_Quality', 'index': 1, 'value': 'Quality'}]},
        ]})
        bench_1024_json = json.dumps({'data': [
            {'group_name': '/video/display', 'options': [{'name': 'Resolution', 'value': '1024x768'}]},
            {'group_name': '/graphics/basic', 'options': [{'name': 'AMD_FSR2_Quality', 'index': 3, 'value': 'Performance'}]},
        ]})
        (cdpr / 'UserSettings.json').write_text(orig_json)
        (cdpr / 'UserSettings.json.bak-cd88bm').write_text(orig_json)
        (cdpr / 'UserSettings.json.bench-1024').write_text(bench_1024_json)
        (fake / 'tmp').mkdir()
        (fake / 'result').mkdir()
        (fake / 'result/frames.csv').write_text('i, t\n' + ''.join(f'{i}, 32.0\n' for i in range(40)))
        (fake / 'result/summary.json').write_text(json.dumps({
            'Data': {'averageFps': 31.25, 'minFps': 30.0, 'maxFps': 33.0, 'frameNumber': 40, 'time': 1.28, 'renderWidth': 1024, 'renderHeight': 724}
        }))

        fake_game = (
            '#!/bin/zsh\n'
            'zmodload zsh/zselect zsh/datetime\n'
            'print $$ > $FAKE/game.pid\n'
            'cp "$FAKE/home/Library/Application Support/CD Projekt Red/Cyberpunk 2077/UserSettings.json" $FAKE/used_settings.json\n'
            'done=0\n'
            'while true; do\n'
            '  if (( !done && SECONDS >= 2 )); then\n'
            '    R="$FAKE/home/Library/Application Support/CD Projekt Red/Cyberpunk 2077/benchmarkResults/benchmark_$EPOCHSECONDS"\n'
            '    mkdir -p $R; cp $FAKE/result/* $R/; done=1\n'
            '  fi\n'
            '  zselect -t 5\n'
            'done\n'
        )
        make_exec(game_dir / 'Cyberpunk2077', fake_game)

        tools = {
            'sysctl': '#!/bin/zsh\ncase ${@[-1]} in\n'
                      '  kern.unixnu_disp_diag) print "[gpu dcvs] level=8 changes=1 failed=0 busy=92% therm_cap=0 cool=0"; print "[thermal] n=1 cpu7 50.0/97.1 gpu 44.0/92.3" ;;\n'
                      '  kern.unixnu_charger_diag) print "battery: st=4 pct=75 mv=4000 ma=-1500 temp=3000 fl=17 cyc=1" ;;\n'
                      '  kern.unixnu_cpufreq) print "mem_bcm enabled=1 ready=1 tier=1 want=1 cap=1 clamps=0 fails=0" ;;\n'
                      '  kern.bootargs) print "gpu-acd=1" ;;\n'
                      'esac\n',
            'pgrep': '#!/bin/zsh\n[[ -s $FAKE/game.pid ]] && kill -0 $(<$FAKE/game.pid) 2>/dev/null && cat $FAKE/game.pid\n',
            'pkill': '#!/bin/zsh\n[[ -s $FAKE/game.pid ]] && kill $(<$FAKE/game.pid) 2>/dev/null\n',
            'caffeinate': '#!/bin/zsh\nwhile [[ $1 == -* ]]; do [[ $1 == -t ]] && shift; shift; done\n(( $# )) && exec "$@"\nexit 0\n',
            'nohup': '#!/bin/zsh\nexec "$@"\n',
            'sleep': '#!/bin/zsh\nexec /bin/sleep $(( $1 / 4.0 ))\n',
            'osascript': '#!/bin/zsh\nexit 0\n',
            'pmset': '#!/bin/zsh\nprint " -InternalBattery-0 75%; discharging"\n',
            'lsof': '#!/bin/zsh\nprint n/fake/NativeAdrenoMetalV2.bundle\n',
            'codesign': '#!/bin/zsh\nprint CDHash=a740feed\n',
            'launchctl': '#!/bin/zsh\nprint -r -- "$*" >> $FAKE/launchctl.log\nexit 0\n',
            'ps': '#!/bin/zsh\nif [[ " $* " == *" -M "* ]]; then\n'
                  '  print "USER PID TT %CPU STAT PRI STIME UTIME COMMAND"\n'
                  '  print "u 123 ?? 40.0 R 48R 0:01.00 0:02.00 Cyberpunk2077"\n'
                  'else\n  print " 40.0 Cyberpunk2077"\nfi\n',
        }
        # Only intercept the CGSSessionScreenIsLocked check in fake python3; delegate real JSON derivation to sys.executable!
        tools['python3'] = (
            f'#!/bin/zsh\n'
            f'if [[ "$*" == *"CGSSessionScreenIsLocked"* ]]; then print 0; exit 0; fi\n'
            f'exec "{sys.executable}" "$@"\n'
        )
        for name, text in tools.items():
            make_exec(fake / 'bin' / name, text)

        local_bin = self.root / 'local'
        make_exec(
            local_bin / 'ssh',
            '#!/bin/zsh\n'
            'case " $* " in *" -O exit "*) print exit >> $FAKE/ssh.log; exit 0 ;; *" -M -N -f "*) print master >> $FAKE/ssh.log; exit 0 ;; esac\n'
            'print -r -- "${@[-1]}" >> $FAKE/ssh.log\n'
            'cmd=${@[-1]//\\/tmp\\//$FAKE/tmp/}\n'
            'HOME=$FAKE/home PATH=$FAKE/bin:/usr/bin:/bin exec zsh -c "${cmd//\\/usr\\/bin\\//}"\n',
        )
        make_exec(
            local_bin / 'scp',
            '#!/usr/bin/env python3\nimport glob, os, shutil, sys\n'
            'fake, source, dest = os.environ["FAKE"], sys.argv[-2].split(":", 1)[1], sys.argv[-1]\n'
            'path = fake + source if source.startswith("/tmp/") else os.path.join(fake, "home", source.replace("\\\\", ""))\n'
            'found = glob.glob(path)\n'
            'for n in found: shutil.copy(n, dest)\n'
            'sys.exit(not found)\n',
        )
        make_exec(local_bin / 'sleep', tools['sleep'])

        ws = self.root / 'ws'
        ssh_dir = ws / 'UniXNU/out/ssh'
        ssh_dir.mkdir(parents=True)
        for name, val in (('tablet_ed25519', ''), ('known_hosts', ''), ('tablet-account', 'u'), ('tablet-address', 'tablet.test')):
            (ssh_dir / name).write_text(val)

        env = dict(
            os.environ,
            FAKE=str(fake),
            UNIXNU_WORKSPACE=str(ws),
            PATH=f'{local_bin}:{Path(sys.executable).parent}:{os.environ["PATH"]}',
        )
        env.pop('TABLET_ADDR', None)
        env.pop('TABLET_HOST', None)

        done = subprocess.run(
            [
                str(NM_PERF / 'cp2077_bench.sh'), 'q3run',
                '--preset', '1024x724-q3', '--env-profile', 'cooler-or-ac',
                '--manage-agents', '--host', 'u@tablet.test',
            ],
            env=env, capture_output=True, text=True, timeout=90,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn('RENDER-MISMATCH', done.stdout)

        # Verify derived 1024x724-q3 settings were applied and original restored
        used = json.loads((fake / 'used_settings.json').read_text())
        res_opt = [o for g in used['data'] for o in g['options'] if o['name'] == 'Resolution'][0]
        self.assertEqual(res_opt['value'], '1024x724')
        self.assertEqual((cdpr / 'UserSettings.json').read_text(), orig_json)

        # Verify run_meta.json, PRI 48R sampling, and manage-agents stop + restore
        out = ws / 'UniXNU/out/bench/q3run'
        meta = json.loads((out / 'run_meta.json').read_text())
        self.assertEqual(meta['preset'], '1024x724-q3')
        self.assertEqual(meta['env_profile'], 'cooler-or-ac')
        self.assertTrue(meta['manage_agents'])
        self.assertEqual(meta['driver_cdhash'], 'a740feed')
        self.assertEqual(meta['pri48r_threads'], 1)
        self.assertFalse(meta['render_mismatch'])

        lctl = (fake / 'launchctl.log').read_text()
        self.assertIn('disable gui/', lctl)
        self.assertIn('bootout gui/', lctl)
        self.assertIn('enable gui/', lctl)

    def test_cp2077_bench_sigint_restores_agents_and_settings(self):
        fake = self.root / 'tablet_int'
        cdpr = fake / 'home/Library/Application Support/CD Projekt Red/Cyberpunk 2077'
        game_dir = fake / 'home/Library/Application Support/Steam/steamapps/common/Cyberpunk 2077/Cyberpunk2077.app/Contents/MacOS'
        (cdpr / 'benchmarkResults/benchmark_1').mkdir(parents=True)
        (cdpr / 'UserSettings.json').write_text('mine')
        (cdpr / 'UserSettings.json.bak-cd88bm').write_text('mine')
        (cdpr / 'UserSettings.json.bench-1024').write_text('bench')
        (fake / 'tmp').mkdir()

        make_exec(
            game_dir / 'Cyberpunk2077',
            '#!/bin/zsh\nzmodload zsh/zselect\nprint $$ > $FAKE/game.pid\nwhile true; do zselect -t 5; done\n',
        )
        tools = {
            'sysctl': '#!/bin/zsh\nprint "[thermal] n=1 gpu 44.0/92.3"\n',
            'pgrep': '#!/bin/zsh\n[[ -s $FAKE/game.pid ]] && kill -0 $(<$FAKE/game.pid) 2>/dev/null && cat $FAKE/game.pid\n',
            'pkill': '#!/bin/zsh\n[[ -s $FAKE/game.pid ]] && kill $(<$FAKE/game.pid) 2>/dev/null\n',
            'caffeinate': '#!/bin/zsh\nwhile [[ $1 == -* ]]; do [[ $1 == -t ]] && shift; shift; done\n(( $# )) && exec "$@"\nexit 0\n',
            'nohup': '#!/bin/zsh\nexec "$@"\n',
            'sleep': '#!/bin/zsh\nexec /bin/sleep $(( $1 / 4.0 ))\n',
            'osascript': '#!/bin/zsh\nexit 0\n',
            'pmset': '#!/bin/zsh\nprint " -InternalBattery-0 75%; discharging"\n',
            'lsof': '#!/bin/zsh\nprint n/fake/NativeAdrenoMetalV2.bundle\n',
            'codesign': '#!/bin/zsh\nprint CDHash=abc\n',
            'launchctl': '#!/bin/zsh\nprint -r -- "$*" >> $FAKE/launchctl.log\nexit 0\n',
            'python3': '#!/bin/zsh\nprint 0\n',
        }
        for name, text in tools.items():
            make_exec(fake / 'bin' / name, text)
        local_bin = self.root / 'local_int'
        make_exec(
            local_bin / 'ssh',
            '#!/bin/zsh\n'
            'case " $* " in *" -O exit "*) exit 0 ;; *" -M -N -f "*) exit 0 ;; esac\n'
            'cmd=${@[-1]//\\/tmp\\//$FAKE/tmp/}\n'
            'HOME=$FAKE/home PATH=$FAKE/bin:/usr/bin:/bin exec zsh -c "${cmd//\\/usr\\/bin\\//}"\n',
        )
        make_exec(local_bin / 'sleep', tools['sleep'])
        ws = self.root / 'ws_int'
        ssh_dir = ws / 'UniXNU/out/ssh'
        ssh_dir.mkdir(parents=True)
        for name, val in (('tablet_ed25519', ''), ('known_hosts', ''), ('tablet-account', 'u'), ('tablet-address', 'tablet.test')):
            (ssh_dir / name).write_text(val)

        env = dict(
            os.environ,
            FAKE=str(fake),
            UNIXNU_WORKSPACE=str(ws),
            PATH=f'{local_bin}:{Path(sys.executable).parent}:{os.environ["PATH"]}',
        )
        env.pop('TABLET_ADDR', None)
        env.pop('TABLET_HOST', None)

        proc = subprocess.Popen(
            [str(NM_PERF / 'cp2077_bench.sh'), 'intrun', '--manage-agents'],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        self.addCleanup(proc.stdout.close)
        pid_file = fake / 'game.pid'
        for _ in range(150):
            if pid_file.exists():
                break
            time.sleep(0.1)
        self.assertTrue(pid_file.exists(), 'fake game did not start')
        proc.send_signal(signal.SIGINT)
        rc = proc.wait(timeout=30)
        self.assertEqual(rc, 130)
        self.assertEqual((cdpr / 'UserSettings.json').read_text(), 'mine')
        lctl = (fake / 'launchctl.log').read_text()
        self.assertIn('disable gui/', lctl)
        self.assertIn('enable gui/', lctl)

    def test_cp2077_rejects_bad_preset_or_env_profile(self):
        r1 = subprocess.run([str(NM_PERF / 'cp2077_bench.sh'), 'x', '--preset', 'bad'], capture_output=True, text=True)
        self.assertEqual(r1.returncode, 2)
        r2 = subprocess.run([str(NM_PERF / 'cp2077_bench.sh'), 'x', '--env-profile', 'bad'], capture_output=True, text=True)
        self.assertEqual(r2.returncode, 2)
        r3 = subprocess.run([str(NM_PERF / 'cp2077_matrix.sh'), 'x', '--preset', '1024x724-q3', '--env-profile', 'cooler-or-ac', '--manage-agents', '--reps', '1', '--sustain-min', '0', '--dry-run'],
                            env=dict(os.environ, UNIXNU_WORKSPACE=str(self.root)), capture_output=True, text=True)
        self.assertEqual(r3.returncode, 0, r3.stderr)
        self.assertIn('--preset 1024x724-q3', r3.stdout)
        self.assertIn('--env-profile cooler-or-ac', r3.stdout)
        self.assertIn('--manage-agents', r3.stdout)


class DesktopBenchJsTest(unittest.TestCase):
    def test_jxa_help_and_unknown_arg(self):
        js = PERF_SUITE / 'desktop_interaction_bench.js'
        r = subprocess.run(['/usr/bin/osascript', '-l', 'JavaScript', str(js), '--help'], capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 0, r.stderr)
        for flag in ('--mc-rounds', '--zoom-rounds', '--resize-steps', '--cpu-load-threads'):
            self.assertIn(flag, r.stdout)
        bad = subprocess.run(['/usr/bin/osascript', '-l', 'JavaScript', str(js), '--bogus'], capture_output=True, text=True, timeout=15)
        self.assertNotEqual(bad.returncode, 0)


if __name__ == '__main__':
    unittest.main()
