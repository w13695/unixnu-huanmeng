#!/usr/bin/env python3
"""Game ecosystem probe & offline .metallib AIR intrinsic scanner for sheng (macOS 27.3 / A740).

Pure Python 3 standard library only. Zero hardcoded LAN IPs, SSH keys, or secrets.

Capabilities (--mode inventory|corpus|hw-caps|all):
  1. inventory : Read-only tablet scan of installed games/benchmarks/emulators (/Applications,
                 ~/Applications, Steam libraries, PlayCover containers) + read-only `arch -x86_64`
                 / `oahd` Rosetta 2 boundary check.
  2. corpus    : Offline `.metallib` shader corpus scanner. Uses NativeMetal's `nm_air_precompile`
                 binary when provided (`--compiler`), parses existing `precompile_summary.json`
                 (`--from-compiler-report`), or performs pure-Python MTLB/FAT32 + AIR intrinsic
                 extraction to rank missing/high-risk `air.*` intrinsics across target game shaders.
  3. hw-caps   : Read-only hardware capability probe over single ControlMaster SSH (or `--local`):
                 `vulkaninfo`/MoltenVK capabilities, Metal GPU families & ETC2/ASTC/Imageblock
                 support, `GameController.framework` gamepads, `MTL_HUD` readiness, CoreAudio info.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]

# Curated category patterns matching implementation_plan.md §5 (E1-E4 + E6)
ECO_CATALOG: list[tuple[str, str, re.Pattern[str]]] = [
    ('E1_native_metal3', 'Cyberpunk 2077', re.compile(r'cyberpunk\s*2077', re.I)),
    ('E1_native_metal3', '3DMark', re.compile(r'3dmark', re.I)),
    ('E1_native_metal3', 'Geekbench 6', re.compile(r'geekbench', re.I)),
    ('E1_native_metal3', 'Resident Evil', re.compile(r'resident\s*evil', re.I)),
    ('E1_native_metal3', 'Baldur\'s Gate 3', re.compile(r'baldur.?s\s*gate\s*3', re.I)),
    ('E1_native_metal3', 'No Man\'s Sky', re.compile(r'no\s*man.?s\s*sky', re.I)),
    ('E1_native_metal3', 'Death Stranding', re.compile(r'death\s*stranding', re.I)),
    ('E1_native_metal3', 'Lies of P', re.compile(r'lies\s*of\s*p', re.I)),
    ('E2_opengl_over_metal', 'Minecraft / Launcher', re.compile(r'minecraft|prism\s*launcher|hmcl|multimc', re.I)),
    ('E2_opengl_over_metal', 'Factorio', re.compile(r'factorio', re.I)),
    ('E2_opengl_over_metal', 'Hollow Knight', re.compile(r'hollow\s*knight', re.I)),
    ('E2_opengl_over_metal', 'Stardew Valley', re.compile(r'stardew\s*valley', re.I)),
    ('E3_moltenvk_emus', 'Dota 2', re.compile(r'\bdota\s*2\b', re.I)),
    ('E3_moltenvk_emus', 'Dolphin', re.compile(r'\bdolphin\b', re.I)),
    ('E3_moltenvk_emus', 'PPSSPP', re.compile(r'ppsspp', re.I)),
    ('E3_moltenvk_emus', 'Switch Emulator', re.compile(r'ryujinx|eden|yuzu|sudachi|azahar|citra', re.I)),
    ('E3_moltenvk_emus', 'RetroArch', re.compile(r'retroarch', re.I)),
    ('E4_playcover_ios', 'PlayCover / iOS ARM64', re.compile(r'playcover|genshin|yuanshen|wuthering|star\s*rail|zenless', re.I)),
    ('E6_tools_peripherals', 'Steam', re.compile(r'\bsteam\b', re.I)),
]

# Known AIR intrinsic prefixes implemented in NativeMetal air-to-nir (for static fallback filtering).
SUPPORTED_AIR_PREFIXES = (
    'air.fast_', 'air.precise_', 'air.fma', 'air.mad', 'air.clamp', 'air.saturate', 'air.mix',
    'air.step', 'air.smoothstep', 'air.select', 'air.abs', 'air.min', 'air.max', 'air.sign',
    'air.floor', 'air.ceil', 'air.trunc', 'air.rint', 'air.round', 'air.fract', 'air.fmod',
    'air.sqrt', 'air.rsqrt', 'air.exp', 'air.log', 'air.pow', 'air.sin', 'air.cos', 'air.tan',
    'air.asin', 'air.acos', 'air.atan', 'air.sinh', 'air.cosh', 'air.tanh', 'air.dot', 'air.cross',
    'air.length', 'air.normalize', 'air.distance', 'air.reflect', 'air.refract', 'air.dfdx', 'air.dfdy',
    'air.fwidth', 'air.discard_fragment', 'air.sample_', 'air.read_', 'air.write_', 'air.gather_',
    'air.get_width', 'air.get_height', 'air.get_depth', 'air.get_num_', 'air.get_array_size',
    'air.atomic_', 'air.wg.barrier', 'air.simdgroup_', 'air.quad_', 'air.pack_', 'air.unpack_',
    'air.convert.', 'air.static_init', 'air.amplification_', 'air.render_target', 'air.imageblock',
    'air.clz', 'air.ctz', 'air.popcount', 'air.reverse_bits', 'air.mulhi', 'air.add_sat', 'air.sub_sat',
    'air.bitfield_', 'air.insert_bits', 'air.extract_bits', 'air.interpolate_at_',
)

# High-risk / known-gap AIR intrinsics in Metal 3 / Apple GPU games that merit explicit ranking.
KNOWN_GAP_AIR_PREFIXES = (
    'air.mesh_', 'air.object_', 'air.set_mesh_', 'air.ray_', 'air.intersect_', 'air.intersector_',
    'air.acceleration_structure', 'air.tensor_', 'air.bfloat', 'air.simdgroup_matrix_',
    'air.simdgroup_async_copy', 'air.cooperative_', 'air.dynamic_caching',
    'air.atomic_global_add.f32', 'air.atomic_local_add.f32', 'air.texture_atomic_',
    'air.sparse_', 'air.calculate_level_of_detail', 'air.query_lod',
)

AIR_TOKEN_RE = re.compile(rb'\b((?:air|llvm)\.[A-Za-z0-9_.$]{2,80})')
ERR_INTRINSIC_RE = re.compile(r'\b((?:air|llvm)\.[A-Za-z0-9_.$]{2,80})')


def _workspace_root() -> Path:
    env_ws = os.environ.get('UNIXNU_WORKSPACE')
    return Path(env_ws).resolve() if env_ws else REPO_ROOT


def resolve_ssh_target(host_arg: str | None) -> tuple[str, list[str]]:
    """Build SSH remote string & options from --host / TABLET_HOST / UniXNU/out/ssh (no hardcoded IPs)."""
    ws = _workspace_root()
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


class ControlMasterSSH:
    """Single-connection ControlMaster SSH context manager (zero per-command handshakes)."""

    def __init__(self, host_arg: str | None = None):
        self.remote, self.base_opts = resolve_ssh_target(host_arg)
        self.ctl_dir: Path | None = None
        self.ctl_sock: Path | None = None

    def __enter__(self) -> 'ControlMasterSSH':
        self.ctl_dir = Path(tempfile.mkdtemp(prefix='sheng-eco-ssh-'))
        self.ctl_sock = self.ctl_dir / 's'
        cmd = ['ssh', *self.base_opts, '-o', f'ControlPath={self.ctl_sock}', '-M', '-N', '-f', self.remote]
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        if res.returncode != 0:
            self._cleanup()
            raise RuntimeError(f'SSH ControlMaster failed: {res.stderr.strip()}')
        return self

    def run(self, remote_cmd: str, timeout: int = 60) -> subprocess.CompletedProcess[str]:
        assert self.ctl_sock is not None
        cmd = ['ssh', *self.base_opts, '-o', f'ControlPath={self.ctl_sock}', self.remote, remote_cmd]
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace', timeout=timeout)

    def _cleanup(self) -> None:
        if self.ctl_sock is not None:
            subprocess.run(
                ['ssh', *self.base_opts, '-o', f'ControlPath={self.ctl_sock}', '-O', 'exit', self.remote],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=10,
            )
        if self.ctl_dir is not None and self.ctl_dir.exists():
            shutil.rmtree(self.ctl_dir, ignore_errors=True)

    def __exit__(self, exc_type, exc, tb) -> None:
        self._cleanup()


# ---------------------------------------------------------------------------
# 1. Read-only Installed Games/Tools Inventory + Rosetta 2 Boundary Check
# ---------------------------------------------------------------------------

REMOTE_INVENTORY_CMD = r'''
echo "=== APPS_SYSTEM ==="
ls -1 /Applications 2>/dev/null || true
echo "=== APPS_USER ==="
ls -1 "$HOME/Applications" 2>/dev/null || true
echo "=== STEAM_COMMON ==="
ls -1 "$HOME/Library/Application Support/Steam/steamapps/common" 2>/dev/null || true
echo "=== PLAYCOVER_APPS ==="
ls -1 "$HOME/Library/Containers/io.playcover.PlayCover/Applications" 2>/dev/null || true
echo "=== CLI_TOOLS ==="
for b in vulkaninfo glxinfo 7z 7zz java python3 xcrun metal; do
  p=$(command -v "$b" 2>/dev/null || true)
  [ -n "$p" ] && echo "$b=$p"
done
echo "=== ROSETTA_CHECK ==="
uname -m
if [ -e /Library/Apple/usr/libexec/oah/oahd ]; then echo "oahd_binary=present"; else echo "oahd_binary=absent"; fi
pgrep -x oahd >/dev/null 2>&1 && echo "oahd_running=1" || echo "oahd_running=0"
if /usr/bin/arch -x86_64 /usr/bin/true >/dev/null 2>&1; then
  echo "arch_x86_64=ok"
else
  echo "arch_x86_64=unavailable_rc_$?"
fi
'''


def parse_inventory_output(text: str) -> dict[str, Any]:
    """Parse structured read-only inventory + Rosetta 2 boundary probe text."""
    sections: dict[str, list[str]] = collections.defaultdict(list)
    cur = None
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r'^===\s+([A-Z0-9_]+)\s+===$', line)
        if m:
            cur = m.group(1)
            continue
        if cur and line:
            sections[cur].append(line)

    sources = {
        'applications_system': sections['APPS_SYSTEM'],
        'applications_user': sections['APPS_USER'],
        'steam_common': sections['STEAM_COMMON'],
        'playcover_apps': sections['PLAYCOVER_APPS'],
    }
    matched: dict[str, list[dict[str, str]]] = collections.defaultdict(list)
    seen = set()
    for src_name, items in sources.items():
        for entry in items:
            for category, label, pat in ECO_CATALOG:
                if pat.search(entry):
                    key = (category, entry)
                    if key not in seen:
                        seen.add(key)
                        matched[category].append({'app': entry, 'family': label, 'source': src_name})
                    break

    cli_tools = {}
    for row in sections['CLI_TOOLS']:
        if '=' in row:
            k, v = row.split('=', 1)
            cli_tools[k.strip()] = v.strip()

    rosetta: dict[str, Any] = {'uname_m': None, 'oahd_binary': 'unknown', 'oahd_running': False, 'arch_x86_64': 'unknown'}
    for row in sections['ROSETTA_CHECK']:
        if '=' in row:
            k, v = row.split('=', 1)
            if k == 'oahd_running':
                rosetta[k] = v == '1'
            else:
                rosetta[k] = v
        elif rosetta['uname_m'] is None:
            rosetta['uname_m'] = row

    return {
        'counts': {k: len(v) for k, v in sources.items()},
        'ecosystem_matches': dict(matched),
        'cli_tools': cli_tools,
        'rosetta2_boundary': rosetta,
    }


# ---------------------------------------------------------------------------
# 2. Offline .metallib Shader Corpus Scanner (Missing AIR Intrinsics Ranking)
# ---------------------------------------------------------------------------

def detect_metallib_kind(blob: bytes) -> str:
    """Return 'MTLB', 'FAT32_MTLB', or 'NON_MTLB'."""
    if len(blob) >= 4 and blob[:4] == b'MTLB':
        return 'MTLB'
    if len(blob) >= 8 and struct.unpack('>I', blob[:4])[0] in (0xCAFEBABE, 0xCAFEBABF):
        if b'MTLB' in blob:
            return 'FAT32_MTLB'
        return 'FAT32_NO_MTLB'
    return 'NON_MTLB'


def extract_air_intrinsics_static(blob: bytes) -> tuple[set[str], set[str]]:
    """Extract air.* / llvm.* tokens from a .metallib blob (raw + zlib streams if any)."""
    blobs_to_scan = [blob]
    # Also scan embedded zlib streams (standard 0x78 0x9c / 0x78 0xda) if present, capped safely
    idx = 0
    decompressed_count = 0
    while decompressed_count < 8:
        pos = blob.find(b'\x78\x9c', idx)
        if pos < 0:
            break
        idx = pos + 2
        try:
            dobj = zlib.decompressobj()
            out = dobj.decompress(blob[pos:pos + 2_000_000], 4_000_000)
            if len(out) >= 16:
                blobs_to_scan.append(out)
                decompressed_count += 1
        except zlib.error:
            continue

    all_tokens: set[str] = set()
    for chunk in blobs_to_scan:
        for m in AIR_TOKEN_RE.finditer(chunk):
            tok = m.group(1).decode('ascii', errors='ignore').rstrip('.')
            if tok.startswith('air.'):
                all_tokens.add(tok)

    missing_or_gap: set[str] = set()
    for tok in all_tokens:
        if any(tok.startswith(p) for p in KNOWN_GAP_AIR_PREFIXES):
            missing_or_gap.add(tok)
        elif not any(tok.startswith(p) for p in SUPPORTED_AIR_PREFIXES):
            missing_or_gap.add(tok)
    return all_tokens, missing_or_gap


def scan_metallib_corpus(
    paths: list[Path],
    compiler_bin: Path | None = None,
    chip: str = 'a740',
    timeout_s: int = 60,
) -> dict[str, Any]:
    """Scan .metallib files (via nm_air_precompile when provided, else pure-Python static AIR scanner)."""
    files: list[Path] = []
    for p in paths:
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            files.extend(sorted(p.rglob('*.metallib')))

    mode = 'compiler' if (compiler_bin and compiler_bin.is_file()) else 'static'
    valid_mtlb = 0
    non_mtlb = 0
    total_entries = 0
    total_pass = 0
    total_fail = 0
    intrinsic_counts: collections.Counter[str] = collections.Counter()
    intrinsic_files: dict[str, set[str]] = collections.defaultdict(set)
    error_counts: collections.Counter[str] = collections.Counter()
    per_file: list[dict[str, Any]] = []

    for fpath in files:
        blob = fpath.read_bytes()
        kind = detect_metallib_kind(blob)
        if kind not in ('MTLB', 'FAT32_MTLB'):
            non_mtlb += 1
            per_file.append({'file': fpath.name, 'kind': kind, 'bytes': len(blob)})
            continue
        valid_mtlb += 1

        if mode == 'compiler':
            try:
                res = subprocess.run(
                    [str(compiler_bin), str(fpath), '--chip', chip],
                    capture_output=True, text=True, errors='replace', timeout=timeout_s,
                )
                json_lines = [ln for ln in res.stdout.splitlines() if ln.strip().startswith('{')]
                if res.returncode == 0 and json_lines:
                    doc = json.loads(json_lines[-1])
                    entries = int(doc.get('entries', 0))
                    passed = int(doc.get('pass', 0))
                    failed = int(doc.get('fail', 0))
                    total_entries += entries
                    total_pass += passed
                    total_fail += failed
                    for err_msg, cnt in (doc.get('errs') or {}).items():
                        c_int = int(cnt)
                        error_counts[err_msg] += c_int
                        for tok in ERR_INTRINSIC_RE.findall(err_msg):
                            intrinsic_counts[tok] += c_int
                            intrinsic_files[tok].add(fpath.name)
                    per_file.append({
                        'file': fpath.name, 'kind': kind, 'bytes': len(blob),
                        'entries': entries, 'pass': passed, 'fail': failed,
                    })
                else:
                    msg = f'compiler_rc_{res.returncode}: {(res.stderr or res.stdout).strip()[:160]}'
                    error_counts[msg] += 1
                    per_file.append({'file': fpath.name, 'kind': kind, 'bytes': len(blob), 'error': msg})
            except subprocess.TimeoutExpired:
                error_counts['timeout'] += 1
                per_file.append({'file': fpath.name, 'kind': kind, 'bytes': len(blob), 'error': 'timeout'})
        else:
            all_toks, gap_toks = extract_air_intrinsics_static(blob)
            for tok in gap_toks:
                intrinsic_counts[tok] += 1
                intrinsic_files[tok].add(fpath.name)
            per_file.append({
                'file': fpath.name,
                'kind': kind,
                'bytes': len(blob),
                'air_intrinsics_total': len(all_toks),
                'missing_or_gap_count': len(gap_toks),
            })

    ranked_missing = [
        {'intrinsic': tok, 'count': cnt, 'files': sorted(intrinsic_files[tok])[:10]}
        for tok, cnt in intrinsic_counts.most_common(50)
    ]
    return {
        'mode': mode,
        'chip': chip,
        'files_scanned': len(files),
        'valid_mtlb': valid_mtlb,
        'non_mtlb': non_mtlb,
        'entries': total_entries,
        'pass': total_pass,
        'fail': total_fail,
        'pass_rate_pct': round(100.0 * total_pass / total_entries, 2) if total_entries else None,
        'missing_air_intrinsics_ranked': ranked_missing,
        'top_compiler_errors': [{'error': k, 'count': v} for k, v in error_counts.most_common(30)],
        'per_file': per_file,
    }


def parse_precompile_report(report_json_path: Path) -> dict[str, Any]:
    """Ingest an existing precompile_corpus.py JSON report and rank missing AIR intrinsics."""
    doc = json.loads(report_json_path.read_text(errors='replace'))
    intrinsic_counts: collections.Counter[str] = collections.Counter()
    for err_msg, cnt in doc.get('top_errors') or []:
        c_int = int(cnt)
        for tok in ERR_INTRINSIC_RE.findall(str(err_msg)):
            intrinsic_counts[tok] += c_int
    ranked = [{'intrinsic': tok, 'count': cnt, 'files': []} for tok, cnt in intrinsic_counts.most_common(50)]
    return {
        'mode': 'precompile_report',
        'files_scanned': doc.get('unique_blobs', 0),
        'valid_mtlb': doc.get('valid_mtlb_blobs', 0),
        'non_mtlb': doc.get('non_mtlb_blobs', 0),
        'entries': doc.get('entries', 0),
        'pass': doc.get('pass', 0),
        'fail': doc.get('fail', 0),
        'pass_rate_pct': doc.get('pass_rate_pct'),
        'missing_air_intrinsics_ranked': ranked,
        'top_compiler_errors': [{'error': k, 'count': v} for k, v in (doc.get('top_errors') or [])[:30]],
        'per_file': [],
    }


# ---------------------------------------------------------------------------
# 3. Read-only Hardware Capability Probe (MoltenVK, ETC2/ASTC/Imageblock, GameController, MTL_HUD)
# ---------------------------------------------------------------------------

HW_CAPS_JXA = r'''
ObjC.import("Foundation");
ObjC.import("Metal");
var hasGC = false;
try { ObjC.import("GameController"); hasGC = true; } catch (e) {}
function run() {
  var out = { metal: null, textures: {}, game_controllers: [], mtl_hud_env_probe: true };
  var dev = $.MTLCreateSystemDefaultDevice();
  if (dev && !dev.isNil()) {
    function supFam(v) {
      try { return !!dev.supportsFamily(v); } catch (e) { return null; }
    }
    var texCheck = function(pf) {
      try {
        var td = $.MTLTextureDescriptor.texture2DDescriptorWithPixelFormatWidthHeightMipmapped(pf, 16, 16, false);
        td.storageMode = 2; // Private
        td.usage = 1;       // ShaderRead
        var t = dev.newTextureWithDescriptor(td);
        return !!(t && !t.isNil());
      } catch (e) { return false; }
    };
    out.metal = {
      name: ObjC.unwrap(dev.name),
      has_unified_memory: !!dev.hasUnifiedMemory,
      argument_buffers_tier: Number(dev.argumentBuffersSupport) + 1,
      supports_bc: !!dev.supportsBCTextureCompression,
      supports_32bit_float_filtering: !!dev.supports32BitFloatFiltering,
      max_threadgroup_memory_length: Number(dev.maxThreadgroupMemoryLength),
      families: {
        apple5: supFam(1005), apple6: supFam(1006), apple7: supFam(1007), apple8: supFam(1008),
        mac2: supFam(2002), common3: supFam(3003), metal3: supFam(5001)
      }
    };
    out.textures = {
      etc2_rgb8: texCheck(180),
      astc_4x4_ldr: texCheck(204),
      bc7_rgba_unorm: texCheck(152),
      imageblock_tg_mem_ok: Number(dev.maxThreadgroupMemoryLength) >= 16384
    };
  }
  if (hasGC) {
    try {
      var arr = $.GCController.controllers;
      var cnt = arr ? arr.count : 0;
      for (var i = 0; i < cnt; ++i) {
        var c = arr.objectAtIndex(i);
        out.game_controllers.push({
          vendor: c.vendorName ? ObjC.unwrap(c.vendorName) : "unknown",
          category: c.productCategory ? ObjC.unwrap(c.productCategory) : "unknown",
          extended_gamepad: !!(c.extendedGamepad && !c.extendedGamepad.isNil())
        });
      }
    } catch (e) {}
  }
  return JSON.stringify(out);
}
'''

REMOTE_HW_CAPS_CMD = r'''
echo "=== METAL_JXA ==="
MTL_HUD_ENABLED=1 /usr/bin/osascript -l JavaScript - <<'EOF_JXA' 2>/dev/null || echo '{"metal":null,"error":"osascript_failed"}'
''' + HW_CAPS_JXA + r'''
EOF_JXA
echo "=== VULKANINFO ==="
if command -v vulkaninfo >/dev/null 2>&1; then
  vulkaninfo --summary 2>&1 | head -n 80
else
  echo "vulkaninfo=missing"
  for p in /usr/local/lib/libMoltenVK.dylib /opt/homebrew/lib/libMoltenVK.dylib "$HOME/VulkanSDK"; do
    [ -e "$p" ] && echo "moltenvk_found=$p"
  done
fi
echo "=== MTL_HUD ==="
if [ -d /System/Library/Frameworks/Metal.framework ]; then echo "metal_framework=present"; fi
defaults read -g MetalHudEnabled 2>/dev/null && echo "metal_hud_default=set" || echo "metal_hud_default=unset"
echo "=== AUDIO ==="
system_profiler SPAudioDataType 2>/dev/null | grep -E "Default Output Device|Current SampleRate|Manufacturer" | head -n 10 || true
'''


def parse_hw_caps_output(text: str) -> dict[str, Any]:
    """Parse output from REMOTE_HW_CAPS_CMD into a structured capability matrix."""
    sections: dict[str, list[str]] = collections.defaultdict(list)
    cur = None
    for raw in text.splitlines():
        m = re.match(r'^===\s+([A-Z0-9_]+)\s+===$', raw.strip())
        if m:
            cur = m.group(1)
            continue
        if cur is not None:
            sections[cur].append(raw)

    metal_doc: dict[str, Any] = {}
    jxa_blob = '\n'.join(sections['METAL_JXA']).strip()
    if jxa_blob:
        for line in reversed(jxa_blob.splitlines()):
            if line.strip().startswith('{'):
                try:
                    metal_doc = json.loads(line.strip())
                    break
                except ValueError:
                    pass

    vk_lines = [ln.strip() for ln in sections['VULKANINFO'] if ln.strip()]
    vk_info: dict[str, Any] = {'vulkaninfo_present': True, 'moltenvk_paths': [], 'api_version': None, 'device_name': None}
    for ln in vk_lines:
        if ln == 'vulkaninfo=missing':
            vk_info['vulkaninfo_present'] = False
        elif ln.startswith('moltenvk_found='):
            vk_info['moltenvk_paths'].append(ln.split('=', 1)[1])
        elif 'apiVersion' in ln and vk_info['api_version'] is None:
            m = re.search(r'([0-9]+\.[0-9]+\.[0-9]+)', ln)
            if m:
                vk_info['api_version'] = m.group(1)
        elif 'deviceName' in ln and vk_info['device_name'] is None:
            vk_info['device_name'] = ln.split('=', 1)[-1].strip()

    hud_lines = [ln.strip() for ln in sections['MTL_HUD'] if ln.strip()]
    mtl_hud = {
        'metal_framework_present': any('metal_framework=present' in ln for ln in hud_lines),
        'global_default': 'set' if any('metal_hud_default=set' in ln for ln in hud_lines) else 'unset',
        'env_opt_in_supported': bool(metal_doc.get('metal')),
    }

    return {
        'metal': metal_doc.get('metal'),
        'textures': metal_doc.get('textures') or {},
        'game_controllers': metal_doc.get('game_controllers') or [],
        'vulkan_moltenvk': vk_info,
        'mtl_hud': mtl_hud,
        'audio_summary': [ln.strip() for ln in sections['AUDIO'] if ln.strip()],
    }


def render_eco_markdown(report: dict[str, Any]) -> str:
    lines = ['# sheng Game Ecosystem Probe Report', '']
    inv = report.get('inventory')
    if inv:
        lines += [
            '## 1. Installed Games & Tools Inventory (Read-Only)',
            '',
            f"- Counts: `{inv['counts']}`",
            f"- Rosetta 2 boundary: `{inv['rosetta2_boundary']}`",
            f"- CLI tools: `{inv['cli_tools']}`",
            '',
            '| Category | Family | Installed Entry | Source |',
            '|---|---|---|---|',
        ]
        for cat, rows in sorted((inv.get('ecosystem_matches') or {}).items()):
            for row in rows:
                lines.append(f"| `{cat}` | {row['family']} | `{row['app']}` | `{row['source']}` |")
        lines.append('')

    corp = report.get('corpus')
    if corp:
        lines += [
            '## 2. Offline `.metallib` AIR Intrinsic Gap Ranking',
            '',
            f"- Mode: `{corp['mode']}` | Scanned: `{corp['files_scanned']}` (`{corp['valid_mtlb']}` valid MTLB, `{corp['non_mtlb']}` non-MTLB)",
        ]
        if corp.get('entries'):
            lines.append(f"- Entries: `{corp['entries']}` | PASS: `{corp['pass']}` (`{corp['pass_rate_pct']}%`) | FAIL: `{corp['fail']}`")
        lines += ['', '| Rank | Missing / Gap AIR Intrinsic | Count | Example Blobs |', '|---:|---|---:|---|']
        for idx, row in enumerate(corp.get('missing_air_intrinsics_ranked') or [], 1):
            blobs = ', '.join(row.get('files') or []) or '-'
            lines.append(f"| {idx} | `{row['intrinsic']}` | `{row['count']}` | {blobs} |")
        lines.append('')

    caps = report.get('hw_caps')
    if caps:
        lines += [
            '## 3. Hardware Capabilities (`Metal` / `MoltenVK` / `GameController` / `MTL_HUD`)',
            '',
            f"- Metal device: `{(caps.get('metal') or {}).get('name', 'unavailable')}` | "
            f"ArgBuf Tier: `{(caps.get('metal') or {}).get('argument_buffers_tier', 'n/a')}` | "
            f"Families: `{(caps.get('metal') or {}).get('families', {})}`",
            f"- Compressed / Tile formats: `{caps.get('textures')}`",
            f"- Vulkan / MoltenVK: `{caps.get('vulkan_moltenvk')}`",
            f"- Connected `GameController` devices: `{caps.get('game_controllers')}`",
            f"- `MTL_HUD` readiness: `{caps.get('mtl_hud')}`",
            '',
        ]
    return '\n'.join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--mode', choices=('inventory', 'corpus', 'hw-caps', 'all'), default='all')
    ap.add_argument('--host', default=None, help='Tablet SSH host or user@host (or TABLET_HOST env var)')
    ap.add_argument('--local', action='store_true', help='Run inventory/hw-caps locally instead of over SSH')
    ap.add_argument('--dry-run', action='store_true', help='Print planned actions without connecting or probing')
    ap.add_argument('--corpus-path', type=Path, action='append', default=[],
                    help='Directory or .metallib file to scan offline (repeatable)')
    ap.add_argument('--compiler', type=Path, default=None,
                    help='Optional path to compiled nm_air_precompile worker binary')
    ap.add_argument('--from-compiler-report', type=Path, default=None,
                    help='Optional precompile_summary.json produced by precompile_corpus.py')
    ap.add_argument('--chip', default='a740', help='Target Adreno chip for compiler scan (default: a740)')
    ap.add_argument('--json', action='store_true', help='Print JSON to stdout instead of Markdown')
    ap.add_argument('--out-md', type=Path, default=None, help='Optional Markdown report path')
    ap.add_argument('--out-json', type=Path, default=None, help='Optional JSON report path')
    args = ap.parse_args(argv)

    want_inv = args.mode in ('inventory', 'all')
    want_corp = args.mode in ('corpus', 'all') and (bool(args.corpus_path) or args.from_compiler_report is not None or args.mode == 'corpus')
    want_caps = args.mode in ('hw-caps', 'all')

    if args.dry_run:
        plan = {
            'dry_run': True,
            'mode': args.mode,
            'target': 'local' if args.local else (args.host or os.environ.get('TABLET_HOST') or 'UniXNU/out/ssh'),
            'steps': [],
        }
        if want_inv:
            plan['steps'].append('inventory: read-only scan of /Applications, ~/Applications, Steam, PlayCover + arch -x86_64/oahd boundary')
        if want_corp:
            plan['steps'].append(f'corpus: offline .metallib scanner (paths={[p.name for p in args.corpus_path]}, compiler={bool(args.compiler)})')
        if want_caps:
            plan['steps'].append('hw-caps: read-only Metal/ETC2/ASTC/Imageblock + vulkaninfo/MoltenVK + GameController + MTL_HUD probe')
        sys.stdout.write(json.dumps(plan, indent=2) + '\n')
        return 0

    report: dict[str, Any] = {'tool': 'eco_probe', 'mode': args.mode}

    if want_corp:
        if args.from_compiler_report:
            report['corpus'] = parse_precompile_report(args.from_compiler_report)
        else:
            report['corpus'] = scan_metallib_corpus(args.corpus_path, compiler_bin=args.compiler, chip=args.chip)

    if want_inv or want_caps:
        if args.local:
            if want_inv:
                r = subprocess.run(['/bin/sh', '-c', REMOTE_INVENTORY_CMD], capture_output=True, text=True, errors='replace', timeout=30)
                report['inventory'] = parse_inventory_output(r.stdout)
            if want_caps:
                r = subprocess.run(['/bin/sh', '-c', REMOTE_HW_CAPS_CMD], capture_output=True, text=True, errors='replace', timeout=30)
                report['hw_caps'] = parse_hw_caps_output(r.stdout)
        else:
            with ControlMasterSSH(args.host) as ssh:
                if want_inv:
                    r = ssh.run(REMOTE_INVENTORY_CMD, timeout=45)
                    report['inventory'] = parse_inventory_output(r.stdout)
                if want_caps:
                    r = ssh.run(REMOTE_HW_CAPS_CMD, timeout=45)
                    report['hw_caps'] = parse_hw_caps_output(r.stdout)

    md = render_eco_markdown(report)
    if args.out_md:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(md)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(report, indent=2) + '\n')

    if args.json:
        sys.stdout.write(json.dumps(report, indent=2) + '\n')
    else:
        sys.stdout.write(md)
    return 0


if __name__ == '__main__':
    sys.exit(main())
