#!/usr/bin/env python3
"""Unified performance benchmark & attribution orchestrator for Xiaomi Pad 6S Pro (sheng / macOS 27.3).

Pure Python 3 standard library only. Zero hardcoded LAN IPs, SSH private keys, chip IDs, or secrets.
Writes all raw tablet outputs under `<workspace>/UniXNU/out/bench/<label>/` (git-ignored).

Suites (`--suite`):
  desktop : S1 desktop 120 Hz stress (unloaded + optional 4-thread CPU load overlay + Mission Control
            + Finder zoom/fullscreen + smooth resize + 180-step blur drag + P1DISP01 + ps -M + screencapture)
  cpu     : S2 CPU / memory / mem_bcm / 4K pmap churn / UFS sustained scheduling telemetry
  gpu     : S3 GPU microarchitecture benchmark (nm-gpubench with NM_GPU_TIMESTAMPS=1, including <32K px
            MTLHeap RT, cross-CB UBO sync, and CS_IND + Tier-2 ArgBuf scenarios)
  cp2077  : S4 Cyberpunk 2077 dual-preset matrix (a-768: 1024x768/Low/FSR2 Perf; b-724: 1024x724/Low/FSR2 Q3;
            or both in isolated sub-matrices) with strict env_profile isolation
  eco     : S5 Game ecosystem read-only inventory, hardware capability probe, and offline .metallib scanner
  all     : Run desktop -> cpu -> gpu -> cp2077 -> eco under one managed agent stop/restore envelope

Agent hygiene:
  By default automatically disables + boots out the 11 background user agents from
  `scripts/nm-perf/tablet-bench-agents.sh` over the single ControlMaster SSH connection, and
  UNCONDITIONALLY re-enables them in a `try ... finally` block (including on SIGINT/SIGTERM/error).
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
NM_PERF_DIR = SCRIPT_DIR.parent / 'nm-perf'
GPUBENCH_DIR = SCRIPT_DIR.parent / 'nm-gpubench'

# Exact 11 background user agents from scripts/nm-perf/tablet-bench-agents.sh
BENCH_AGENTS: tuple[str, ...] = (
    'com.apple.duetexpertd',
    'com.apple.photoanalysisd',
    'com.apple.mediaanalysisd',
    'com.apple.siriinferenced',
    'com.apple.siriknowledged',
    'com.apple.siriactionsd',
    'com.apple.biomesyncd',
    'com.apple.ndoagent',
    'com.apple.amsengagementd',
    'com.apple.financed',
    'com.apple.triald',
)

PRESET_MAP = {
    'a-768': ['1024x768'],
    'b-724': ['1024x724-q3'],
    'both': ['1024x768', '1024x724-q3'],
}

VALID_SUITES = ('desktop', 'cpu', 'gpu', 'cp2077', 'eco', 'all')
VALID_ENV_PROFILES = ('unplugged-ambient', 'cooler-or-ac')


def workspace_root() -> Path:
    env_ws = os.environ.get('UNIXNU_WORKSPACE')
    return Path(env_ws).resolve() if env_ws else REPO_ROOT


def resolve_ssh_config(host_arg: str | None) -> tuple[str, list[str]]:
    """Resolve remote SSH target & options dynamically from --host / TABLET_HOST / UniXNU/out/ssh."""
    ws = workspace_root()
    ssh_dir = ws / 'UniXNU/out/ssh'
    host_val = host_arg or os.environ.get('TABLET_HOST') or os.environ.get('TABLET_ADDR') or ''
    opts: list[str] = []

    key = ssh_dir / 'tablet_ed25519'
    known = ssh_dir / 'known_hosts'
    acct_file = ssh_dir / 'tablet-account'
    addr_file = ssh_dir / 'tablet-address'

    if not host_val:
        missing = [p.name for p in (key, known, acct_file, addr_file) if not p.is_file()]
        if missing:
            raise RuntimeError(
                f'Missing SSH files in {ssh_dir}: {", ".join(missing)}; pass --host or set TABLET_HOST / UNIXNU_WORKSPACE'
            )
        addr = addr_file.read_text().strip()
        remote = f'{acct_file.read_text().strip()}@{addr}'
        host_alias = addr
    else:
        if '@' in host_val:
            remote = host_val
            host_part = host_val.split('@', 1)[1]
        else:
            user = os.environ.get('TABLET_USER') or (acct_file.read_text().strip() if acct_file.is_file() else '')
            if not user:
                raise RuntimeError('Specify user@host in --host or set TABLET_USER / UniXNU/out/ssh/tablet-account')
            remote = f'{user}@{host_val}'
            host_part = host_val
        host_alias = addr_file.read_text().strip() if addr_file.is_file() else host_part

    if key.is_file():
        opts += ['-i', str(key), '-o', 'IdentitiesOnly=yes']
    if known.is_file():
        opts += ['-o', f'UserKnownHostsFile={known}', '-o', f'HostKeyAlias={host_alias}', '-o', 'StrictHostKeyChecking=yes']
    opts += ['-o', 'ConnectTimeout=8', '-o', 'BatchMode=yes']
    return remote, opts


class SingleSSHControlMaster:
    """Persistent single ControlMaster SSH connection with automatic agent stop/restore lifecycle."""

    def __init__(self, host_arg: str | None = None, manage_agents: bool = True, log_dir: Path | None = None):
        self.remote, self.base_opts = resolve_ssh_config(host_arg)
        self.manage_agents = manage_agents
        self.log_dir = log_dir
        self.ctl_dir: Path | None = None
        self.ctl_sock: Path | None = None
        self.agents_stopped = False

    def _ssh_opts(self) -> list[str]:
        assert self.ctl_sock is not None
        return [*self.base_opts, '-o', f'ControlPath={self.ctl_sock}']

    def __enter__(self) -> 'SingleSSHControlMaster':
        self.ctl_dir = Path(tempfile.mkdtemp(prefix='sheng-perf-ssh-'))
        self.ctl_sock = self.ctl_dir / 's'
        res = subprocess.run(
            ['ssh', *self._ssh_opts(), '-M', '-N', '-f', self.remote],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        if res.returncode != 0:
            self._close_master()
            raise RuntimeError(f'SSH ControlMaster failed: {res.stderr.strip()}')
        if self.manage_agents:
            self.stop_agents()
        return self

    def run(self, remote_cmd: str, stdin_bytes: bytes | None = None, timeout: int = 120) -> subprocess.CompletedProcess[bytes]:
        cmd = ['ssh', *self._ssh_opts(), self.remote, remote_cmd]
        return subprocess.run(cmd, input=stdin_bytes, capture_output=True, timeout=timeout)

    def run_text(self, remote_cmd: str, stdin_text: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess[str]:
        cmd = ['ssh', *self._ssh_opts(), self.remote, remote_cmd]
        return subprocess.run(
            cmd,
            input=stdin_text,
            capture_output=True,
            text=True,
            errors='replace',
            timeout=timeout,
        )

    def scp_to(self, local_path: Path, remote_path: str, timeout: int = 120) -> None:
        res = subprocess.run(
            ['scp', '-q', *self._ssh_opts(), str(local_path), f'{self.remote}:{remote_path}'],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
        )
        if res.returncode != 0:
            raise RuntimeError(f'scp upload failed ({local_path.name}): {res.stderr.strip()}')

    def scp_from(self, remote_path: str, local_path: Path, timeout: int = 120) -> bool:
        res = subprocess.run(
            ['scp', '-q', *self._ssh_opts(), f'{self.remote}:{remote_path}', str(local_path)],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
        )
        return res.returncode == 0

    def stop_agents(self) -> str:
        """Disable and bootout the 11 background user agents (tablet-bench-agents.sh stop)."""
        self.agents_stopped = True
        agents_str = ' '.join(BENCH_AGENTS)
        cmd = (
            f'U=$(id -u); for l in {agents_str}; do '
            'launchctl disable gui/$U/$l 2>/dev/null && d=disabled || d=FAIL; '
            'launchctl bootout gui/$U/$l 2>/dev/null && r=stopped || r=not-running; '
            'echo "$l $d $r"; done'
        )
        res = self.run_text(cmd, timeout=60)
        out = res.stdout + res.stderr
        if self.log_dir:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            (self.log_dir / 'agents-stop.log').write_text(out)
        return out

    def restore_agents(self) -> str:
        """Unconditionally re-enable the 11 background user agents (tablet-bench-agents.sh restore)."""
        if not self.agents_stopped:
            return ''
        self.agents_stopped = False
        agents_str = ' '.join(BENCH_AGENTS)
        cmd = (
            f'U=$(id -u); for l in {agents_str}; do '
            'launchctl enable gui/$U/$l 2>/dev/null && echo "$l enabled" || echo "$l FAIL"; done'
        )
        try:
            res = self.run_text(cmd, timeout=60)
            out = res.stdout + res.stderr
        except Exception as exc:
            out = f'restore error: {exc}\n'
        if self.log_dir:
            self.log_dir.mkdir(parents=True, exist_ok=True)
            (self.log_dir / 'agents-restore.log').write_text(out)
        return out

    def _close_master(self) -> None:
        if self.ctl_sock is not None:
            subprocess.run(
                ['ssh', *self._ssh_opts(), '-O', 'exit', self.remote],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
            )
        if self.ctl_dir is not None and self.ctl_dir.exists():
            shutil.rmtree(self.ctl_dir, ignore_errors=True)

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            self.restore_agents()
        finally:
            self._close_master()


def build_execution_plan(args: argparse.Namespace) -> dict[str, Any]:
    """Construct a deterministic plan of suites, presets, output paths, and commands."""
    ws = workspace_root()
    out_root = ws / 'UniXNU/out/bench' / args.label
    suites = ['desktop', 'cpu', 'gpu', 'cp2077', 'eco'] if args.suite == 'all' else [args.suite]
    presets = PRESET_MAP[args.preset]
    actions: list[dict[str, Any]] = []

    if 'desktop' in suites:
        actions.append({
            'suite': 'desktop',
            'out_dir': str(out_root / 'desktop'),
            'phases': [
                f'unloaded desktop_interaction_bench.js (--mode all --steps 180 --mc-rounds 5 --zoom-rounds 3 --resize-steps 120 --cpu-load-threads 0)',
                f'loaded desktop_interaction_bench.js (--mode all --cpu-load-threads {args.cpu_load_threads})',
                'capture P1DISP01, t0/t1 disp_diag, WindowServer ps -M, vm_stat, screencapture, analyze_run.py',
            ],
        })
    if 'cpu' in suites:
        actions.append({
            'suite': 'cpu',
            'out_dir': str(out_root / 'cpu'),
            'phases': [
                'single-SSH cpufreq/mem_bcm/thermal/battery sampler',
                '1T + 8T native ARM64 compute, 4K page mmap/munmap churn, and UFS scratch read probe',
                'analyze_run.py attribution',
            ],
        })
    if 'gpu' in suites:
        actions.append({
            'suite': 'gpu',
            'out_dir': str(out_root / 'gpu'),
            'phases': [
                f'nm-gpubench (NM_GPU_TIMESTAMPS=1 --iters {args.gpubench_iters}) covering baseline + <32K px MTLHeap RT + cross-CB UBO sync + CS_IND Tier-2 ArgBuf',
                'analyze_run.py attribution',
            ],
        })
    if 'cp2077' in suites:
        for preset in presets:
            tag = 'a768' if preset == '1024x768' else 'b724'
            cmd = [
                str(NM_PERF_DIR / 'cp2077_matrix.sh'),
                f'{args.label}-cp2077-{tag}',
                '--preset', preset,
                '--env-profile', args.env_profile,
                '--reps', str(args.reps),
                '--cool', str(args.cool),
                '--sustain-min', str(args.sustain_min),
                '--sample', str(args.sample),
            ]
            if args.ambient:
                cmd += ['--ambient', str(args.ambient)]
            if args.host:
                cmd += ['--host', args.host]
            if args.screenshot:
                cmd += ['--screenshot']
            actions.append({
                'suite': 'cp2077',
                'preset': preset,
                'env_profile': args.env_profile,
                'out_dir': str(ws / 'UniXNU/out/bench' / f'{args.label}-cp2077-{tag}'),
                'command': cmd,
            })
    if 'eco' in suites:
        cmd = [sys.executable, str(SCRIPT_DIR / 'eco_probe.py'), '--mode', 'all', '--out-json',
               str(out_root / 'eco/eco_report.json'), '--out-md', str(out_root / 'eco/eco_report.md')]
        if args.host:
            cmd += ['--host', args.host]
        for cp in args.corpus_dir:
            cmd += ['--corpus-path', str(cp)]
        actions.append({
            'suite': 'eco',
            'out_dir': str(out_root / 'eco'),
            'command': cmd,
        })

    return {
        'label': args.label,
        'suite': args.suite,
        'env_profile': args.env_profile,
        'preset': args.preset,
        'presets_expanded': presets,
        'manage_agents': not args.no_manage_agents,
        'host': args.host or os.environ.get('TABLET_HOST') or 'UniXNU/out/ssh',
        'out_root': str(out_root),
        'actions': actions,
    }


def _write_run_meta(out_dir: Path, payload: dict[str, Any]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'run_meta.json').write_text(json.dumps(payload, indent=2) + '\n')


def _run_analyzer(out_dir: Path) -> None:
    subprocess.run(
        [
            sys.executable, str(SCRIPT_DIR / 'analyze_run.py'), str(out_dir),
            '--out-md', str(out_dir / 'report.md'),
            '--out-json', str(out_dir / 'report.json'),
        ],
        check=False,
    )


def run_desktop_suite(ssh: SingleSSHControlMaster, out_dir: Path, args: argparse.Namespace) -> None:
    """S1 desktop stress: unloaded + N-thread CPU loaded high-rate interaction capture."""
    out_dir.mkdir(parents=True, exist_ok=True)
    js_src = (SCRIPT_DIR / 'desktop_interaction_bench.js').read_text()
    remote_work = f'/private/tmp/sheng-desktop-{_safe_remote_token(args.label)}'
    ssh.run_text(f'mkdir -p {shlex.quote(remote_work)}')
    try:
        ssh.run_text(f'cat > {shlex.quote(remote_work + "/desktop_interaction_bench.js")}', stdin_text=js_src)

        phases = [('unloaded', 0)]
        if args.cpu_load_threads > 0:
            phases.append((f'loaded-{args.cpu_load_threads}t', args.cpu_load_threads))

        for phase_name, load_threads in phases:
            pdir = out_dir / phase_name
            pdir.mkdir(parents=True, exist_ok=True)
            remote_cmd = (
                f'W={shlex.quote(remote_work + "/" + phase_name)}; mkdir -p "$W"; '
                '/usr/sbin/sysctl -n kern.unixnu_disp_diag > "$W/t0_disp_diag.txt" 2>/dev/null || true; '
                '/usr/sbin/sysctl -n kern.unixnu_cpufreq > "$W/cpufreq.txt" 2>/dev/null || true; '
                '/bin/ps -axo pid,pcpu,rss,time,comm > "$W/t0_ps.txt"; '
                '/usr/bin/vm_stat > "$W/t0_vm_stat.txt"; '
                f'/usr/bin/osascript -l JavaScript {shlex.quote(remote_work + "/desktop_interaction_bench.js")} '
                f'--mode all --cpu-load-threads {load_threads} --json > "$W/desktop_bench.json" 2>"$W/desktop_bench.err" || true; '
                '/usr/sbin/sysctl -n kern.unixnu_disp_diag > "$W/t1_disp_diag.txt" 2>/dev/null || true; '
                '/usr/sbin/sysctl -b kern.unixnu_p1disp01 > "$W/p1disp01.bin" 2>/dev/null || true; '
                '/bin/ps -axo pid,pcpu,rss,time,comm > "$W/t1_ps.txt"; '
                'WSPID=$(pgrep -x WindowServer | head -1); [ -n "$WSPID" ] && /bin/ps -M -p "$WSPID" > "$W/ps_ws_threads.txt" 2>/dev/null || true; '
                '/usr/bin/vm_stat > "$W/t1_vm_stat.txt"; '
                '/usr/sbin/sysctl vm.swapusage > "$W/swapusage.txt" 2>/dev/null || true; '
                '/usr/sbin/screencapture -x "$W/desktop_post.png" 2>/dev/null || true'
            )
            ssh.run_text(remote_cmd, timeout=240)
            for fname in (
                't0_disp_diag.txt', 't1_disp_diag.txt', 'cpufreq.txt', 't0_ps.txt', 't1_ps.txt',
                'ps_ws_threads.txt', 't0_vm_stat.txt', 't1_vm_stat.txt', 'swapusage.txt',
                'p1disp01.bin', 'desktop_bench.json', 'desktop_bench.err', 'desktop_post.png',
            ):
                ssh.scp_from(f'{remote_work}/{phase_name}/{fname}', pdir / fname)
            _write_run_meta(pdir, {
                'label': f'{args.label}-desktop-{phase_name}',
                'suite': 'desktop',
                'scene': phase_name,
                'env_profile': args.env_profile,
                'cpu_load_threads': load_threads,
                'manage_agents': not args.no_manage_agents,
            })
            _run_analyzer(pdir)
    finally:
        ssh.run_text(f'rm -rf {shlex.quote(remote_work)}', timeout=30)


def build_cpu_probe_script(
    *,
    iters_1t: int = 3_000_000,
    iters_8t: int = 1_500_000,
    workers: int = 8,
    pmap_blocks: int = 32,
    pmap_block_mb: int = 16,
    ufs_mb: int = 64,
) -> str:
    """Build self-contained stdlib-only ARM64 CPU (1T + true multi-process NT), 4K pmap, and F_NOCACHE UFS probe."""
    return (
        'import fcntl, json, mmap, os, subprocess, sys, tempfile, time\n'
        f'ITERS_1T, ITERS_NT, WORKERS = {int(iters_1t)}, {int(iters_8t)}, {int(workers)}\n'
        f'PMAP_BLOCKS, PMAP_MB, UFS_MB = {int(pmap_blocks)}, {int(pmap_block_mb)}, {int(ufs_mb)}\n'
        'WORKER_CODE = (\n'
        '    "import os, sys\\n"\n'
        '    "n = int(sys.argv[1]); x = 1\\n"\n'
        '    "for _ in range(n): x = (x * 1664525 + 1013904223) & 0xffffffff\\n"\n'
        '    "print(os.getpid(), x)\\n"\n'
        ')\n'
        'def burn_local(n_iters):\n'
        '    x = 1\n'
        '    for _ in range(n_iters):\n'
        '        x = (x * 1664525 + 1013904223) & 0xffffffff\n'
        '    return x\n'
        't0 = time.monotonic(); burn_local(ITERS_1T); t1t = time.monotonic() - t0\n'
        't0 = time.monotonic()\n'
        'procs = []\n'
        'worker_pids = []\n'
        'try:\n'
        '    for _ in range(WORKERS):\n'
        '        procs.append(subprocess.Popen([sys.executable, "-I", "-B", "-c", WORKER_CODE, str(ITERS_NT)],\n'
        '                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))\n'
        '    for p in procs:\n'
        '        out, _ = p.communicate(timeout=120)\n'
        '        if p.returncode != 0:\n'
        '            raise RuntimeError(f"cpu worker failed rc={p.returncode}")\n'
        '        toks = out.strip().split()\n'
        '        if toks: worker_pids.append(int(toks[0]))\n'
        'finally:\n'
        '    for p in procs:\n'
        '        if p.poll() is None:\n'
        '            p.kill(); p.wait()\n'
        'tnt = time.monotonic() - t0\n'
        't0 = time.monotonic()\n'
        'for _ in range(PMAP_BLOCKS):\n'
        '    m = mmap.mmap(-1, PMAP_MB * 1024 * 1024)\n'
        '    m[0:4096] = b"\\x5a" * 4096\n'
        '    m.close()\n'
        'tpmap = time.monotonic() - t0\n'
        'F_NOCACHE = getattr(fcntl, "F_NOCACHE", 48)\n'
        'nocache_ok = False\n'
        'fd, path = tempfile.mkstemp(prefix="sheng-ufs-")\n'
        'try:\n'
        '    if sys.platform == "darwin":\n'
        '        fcntl.fcntl(fd, F_NOCACHE, 1)\n'
        '        nocache_ok = True\n'
        '    chunk = b"\\xa5" * (1024 * 1024)\n'
        '    for _ in range(UFS_MB): os.write(fd, chunk)\n'
        '    os.fsync(fd)\n'
        '    os.close(fd); fd = -1\n'
        '    rfd = os.open(path, os.O_RDONLY)\n'
        '    try:\n'
        '        if sys.platform == "darwin":\n'
        '            fcntl.fcntl(rfd, F_NOCACHE, 1)\n'
        '            nocache_ok = True\n'
        '        t_rd0 = time.monotonic()\n'
        '        while os.read(rfd, 1024 * 1024): pass\n'
        '        t_rd = time.monotonic() - t_rd0\n'
        '    finally:\n'
        '        os.close(rfd)\n'
        'finally:\n'
        '    if fd >= 0: os.close(fd)\n'
        '    if os.path.exists(path): os.unlink(path)\n'
        'print(json.dumps({\n'
        '    "cpu_1t_s": round(t1t, 3),\n'
        '    "cpu_8t_s": round(tnt, 3),\n'
        '    "cpu_8t_workers": len(set(worker_pids)),\n'
        '    "pmap_4k_churn_mb": PMAP_BLOCKS * PMAP_MB,\n'
        '    "pmap_4k_churn_s": round(tpmap, 3),\n'
        '    "ufs_mb": UFS_MB,\n'
        '    "ufs_nocache_enabled": nocache_ok,\n'
        '    "ufs_seq_read_mbps": round(UFS_MB / max(1e-4, t_rd), 1),\n'
        '}, indent=2))\n'
    )


def _safe_remote_token(label: str) -> str:
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', label).strip('._') or 'run'


def run_cpu_suite(ssh: SingleSSHControlMaster, out_dir: Path, args: argparse.Namespace) -> None:
    """S2 CPU/memory/mem_bcm/4K-pmap/UFS scheduling telemetry."""
    out_dir.mkdir(parents=True, exist_ok=True)
    probe_py = build_cpu_probe_script()
    remote_json = f'/private/tmp/sheng_cpu_{_safe_remote_token(args.label)}.json'
    q_json = shlex.quote(remote_json)
    remote_cmd = (
        'S=$(date +%s); '
        'echo "== SAMPLE 0 t=0s"; sysctl -n kern.unixnu_charger_diag | head -1; sysctl -n kern.unixnu_cpufreq; '
        'sysctl -n kern.unixnu_disp_diag | grep -E "^\\[(gpu dcvs|thermal|thermal lmh)\\]"; '
        f'/usr/bin/python3 -I -B -c {shlex.quote(probe_py)} > {q_json}; '
        'echo "== SAMPLE 1 t=$(( $(date +%s) - S ))s"; sysctl -n kern.unixnu_charger_diag | head -1; sysctl -n kern.unixnu_cpufreq; '
        'sysctl -n kern.unixnu_disp_diag | grep -E "^\\[(gpu dcvs|thermal|thermal lmh)\\]"'
    )
    try:
        res = ssh.run_text(remote_cmd, timeout=180)
        (out_dir / 'samples.txt').write_text(res.stdout)
        ssh.scp_from(remote_json, out_dir / 'cpu_mem_ufs.json')
    finally:
        ssh.run_text(f'rm -f {q_json}', timeout=30)
    _write_run_meta(out_dir, {
        'label': f'{args.label}-cpu',
        'suite': 'cpu',
        'env_profile': args.env_profile,
        'manage_agents': not args.no_manage_agents,
    })
    _run_analyzer(out_dir)


def run_gpu_suite(ssh: SingleSSHControlMaster, out_dir: Path, args: argparse.Namespace) -> None:
    """S3 GPU microarchitecture benchmark (nm-gpubench with NM_GPU_TIMESTAMPS=1)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    local_bin = GPUBENCH_DIR / 'out/nm-gpubench'
    remote_work = f'/private/tmp/sheng-gpubench-{_safe_remote_token(args.label)}'
    ssh.run_text(f'mkdir -p {shlex.quote(remote_work)}')
    try:
        if not local_bin.is_file():
            raise RuntimeError(f'nm-gpubench binary missing at {local_bin}; run scripts/nm-gpubench/build.sh first')
        ssh.scp_to(local_bin, f'{remote_work}/nm-gpubench')
        res = ssh.run_text(
            f'chmod +x {shlex.quote(remote_work + "/nm-gpubench")} && '
            f'NM_GPU_TIMESTAMPS=1 {shlex.quote(remote_work + "/nm-gpubench")} '
            f'--iters {args.gpubench_iters} --json {shlex.quote(remote_work + "/gpubench.json")}',
            timeout=300,
        )
        (out_dir / 'gpubench_stderr.txt').write_text(res.stderr)
        ssh.scp_from(f'{remote_work}/gpubench.json', out_dir / 'gpubench.json')
        _write_run_meta(out_dir, {
            'label': f'{args.label}-gpu',
            'suite': 'gpu',
            'env_profile': args.env_profile,
            'gpubench_iters': args.gpubench_iters,
            'manage_agents': not args.no_manage_agents,
        })
        _run_analyzer(out_dir)
    finally:
        ssh.run_text(f'rm -rf {shlex.quote(remote_work)}', timeout=30)


def main(argv: list[str] | None = None) -> int:
    default_label = 'suite-' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--suite', choices=VALID_SUITES, default=None, help='Benchmark suite to run')
    ap.add_argument('--env-profile', choices=VALID_ENV_PROFILES, default='unplugged-ambient',
                    help='Thermal/power environment tag (strictly isolated in A/B)')
    ap.add_argument('--preset', choices=('a-768', 'b-724', 'both'), default='a-768',
                    help='CP2077 quality preset (a-768=1024x768, b-724=1024x724-q3, both)')
    ap.add_argument('--host', default=None, help='Tablet SSH host or user@host (or TABLET_HOST env var)')
    ap.add_argument('--label', default=default_label, help='Run label under UniXNU/out/bench/')
    ap.add_argument('--dry-run', action='store_true', help='Print execution plan without touching the tablet')
    ap.add_argument('--compare', nargs=2, type=Path, metavar=('RUN_A', 'RUN_B'),
                    help='Run strict A/B comparison via analyze_run.py')
    ap.add_argument('--allow-driver-change', action='store_true',
                    help='With --compare: permit cross-build NativeMetal CDHash comparison')
    ap.add_argument('--no-manage-agents', action='store_true',
                    help='Skip automatic tablet-bench-agents stop/restore (not recommended)')
    ap.add_argument('--cool', type=int, default=50, help='CP2077 pre-run GPU cooling target C (default: 50)')
    ap.add_argument('--reps', type=int, default=3, help='CP2077 short runs per group (default: 3)')
    ap.add_argument('--sustain-min', type=int, default=18, help='CP2077 sustained phase minutes (default: 18)')
    ap.add_argument('--sample', type=int, default=2, help='Telemetry sampling interval in seconds (default: 2)')
    ap.add_argument('--ambient', default='', help='Ambient room temperature C (optional metadata)')
    ap.add_argument('--cpu-load-threads', type=int, default=4, help='Background CPU load threads for desktop suite (default: 4)')
    ap.add_argument('--gpubench-iters', type=int, default=60, help='nm-gpubench iterations (default: 60)')
    ap.add_argument('--screenshot', action='store_true', help='Capture mid/post screenshots in CP2077 runs')
    ap.add_argument('--corpus-dir', type=Path, action='append', default=[], help='Offline .metallib dir(s) for eco suite')
    ap.add_argument('--json', action='store_true', help='Emit JSON output for --dry-run or --compare')
    args = ap.parse_args(argv)

    if args.compare:
        cmd = [sys.executable, str(SCRIPT_DIR / 'analyze_run.py'), '--compare', str(args.compare[0]), str(args.compare[1])]
        if args.allow_driver_change:
            cmd.append('--allow-driver-change')
        if args.json:
            cmd.append('--json')
        return subprocess.run(cmd).returncode

    if not args.suite:
        ap.error('Provide --suite desktop|cpu|gpu|cp2077|eco|all or --compare RUN_A RUN_B')
        return 2

    plan = build_execution_plan(args)
    if args.dry_run:
        if args.json:
            sys.stdout.write(json.dumps(plan, indent=2) + '\n')
        else:
            sys.stdout.write(f"[dry-run] label={plan['label']} suite={plan['suite']} env_profile={plan['env_profile']} preset={plan['preset']}\n")
            sys.stdout.write(f"[dry-run] host={plan['host']} manage_agents={plan['manage_agents']} out_root={plan['out_root']}\n")
            for idx, act in enumerate(plan['actions'], 1):
                sys.stdout.write(f"  {idx}. [{act['suite']}] out={act['out_dir']}\n")
                if 'command' in act:
                    sys.stdout.write('     cmd: ' + ' '.join(shlex.quote(c) for c in act['command']) + '\n')
                for ph in act.get('phases', []):
                    sys.stdout.write(f'     - {ph}\n')
        return 0

    out_root = Path(plan['out_root'])
    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / 'suite_plan.json').write_text(json.dumps(plan, indent=2) + '\n')

    # Ensure SIGTERM raises SystemExit so the context manager's finally ALWAYS restores agents.
    prev_sigterm = signal.getsignal(signal.SIGTERM)
    def _on_sigterm(_signum, _frame):
        raise SystemExit(143)
    signal.signal(signal.SIGTERM, _on_sigterm)

    try:
        with SingleSSHControlMaster(
            host_arg=args.host,
            manage_agents=not args.no_manage_agents,
            log_dir=out_root,
        ) as ssh:
            for act in plan['actions']:
                st = act['suite']
                if st == 'desktop':
                    run_desktop_suite(ssh, Path(act['out_dir']), args)
                elif st == 'cpu':
                    run_cpu_suite(ssh, Path(act['out_dir']), args)
                elif st == 'gpu':
                    run_gpu_suite(ssh, Path(act['out_dir']), args)
                elif st == 'cp2077':
                    res = subprocess.run(act['command'])
                    if res.returncode != 0:
                        return res.returncode
                elif st == 'eco':
                    res = subprocess.run(act['command'])
                    if res.returncode != 0:
                        return res.returncode
    finally:
        signal.signal(signal.SIGTERM, prev_sigterm)

    return 0


if __name__ == '__main__':
    sys.exit(main())
