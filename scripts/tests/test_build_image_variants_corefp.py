"""Host tests for CoreFP .so auto-bundling in scripts/build-image-variants.sh.

    python3 -I -B -m unittest discover -s scripts/tests -v
"""
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'build-image-variants.sh'
DUMMY_CDHASH = '0123456789abcdef' * 2 + '01234567'  # 20-byte SHA-1 / CDHash hex


def _write_exec(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class BuildImageVariantsCoreFPTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory(prefix='test-build-variants-')
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.unixnu = self.root / 'UniXNU'
        self.build_root = self.root / 'build-root'
        self.payload_dir = self.build_root / 'payload'
        self.boot_dir = self.build_root / 'boot'
        self.receipt_dir = self.build_root / 'tree/build/native-metal-plugin-macos27'
        self.fake_bin = self.root / 'bin'
        self.nm_dir = self.root / 'NativeMetal'
        self.env_record = self.root / 'unixnu-env.json'

        for d in (
            self.unixnu / 'out/build-logs',
            self.unixnu / 'out/flash',
            self.unixnu / 'local-tools',
            self.payload_dir,
            self.boot_dir,
            self.receipt_dir,
            self.fake_bin,
            self.nm_dir,
            self.root / 'uefi-sheng/Resources/Scripts',
        ):
            d.mkdir(parents=True, exist_ok=True)

        self.uefi_img = self.boot_dir / 'boot-bigwin-cd88cd-reclaim-12g.img'
        self.uefi_img.write_bytes(b'FAKE-UEFI')
        (self.receipt_dir / 'bundle-receipt.json').write_text(json.dumps({'cdhash': DUMMY_CDHASH}))
        (self.root / 'uefi-sheng/Resources/Scripts/mkbootimg.py').write_text('# stub\n')

        # Stub ./unixnu: records UNIXNU_COREFP_LOCAL_DIR and creates dummy payload.img/json.
        _write_exec(
            self.unixnu / 'unixnu',
            f"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
Path({str(self.env_record)!r}).write_text(json.dumps({{
    'argv': sys.argv[1:],
    'cwd': os.getcwd(),
    'UNIXNU_COREFP_LOCAL_DIR': os.environ.get('UNIXNU_COREFP_LOCAL_DIR'),
    'UNIXNU_BOOT_MENU_THEME': os.environ.get('UNIXNU_BOOT_MENU_THEME'),
    'NATIVE_METAL_DIR': os.environ.get('NATIVE_METAL_DIR'),
}}))
payload_dir = Path({str(self.payload_dir)!r})
(payload_dir / 'payload.img').write_bytes(b'BASE-PAYLOAD')
(payload_dir / 'payload.json').write_text('{{}}')
print('stub unixnu ok')
""",
        )

        # Stub local-tools invoked after ./unixnu build payload.
        _write_exec(
            self.unixnu / 'local-tools/make-payload-variant.py',
            """#!/usr/bin/env python3
import shutil, sys
shutil.copyfile(sys.argv[1], sys.argv[2])
print('variant ok')
""",
        )
        _write_exec(
            self.unixnu / 'local-tools/make-bootimg-v4.py',
            """#!/usr/bin/env python3
import sys
from pathlib import Path
Path(sys.argv[3]).write_bytes(b'BOOTIMG-V4')
print('bootimg ok')
""",
        )
        _write_exec(
            self.unixnu / 'local-tools/bootimg-contents.py',
            """#!/usr/bin/env python3
print('contents ok')
""",
        )
        _write_exec(
            self.unixnu / 'local-tools/record-build-provenance.py',
            """#!/usr/bin/env python3
print('provenance ok')
""",
        )

        # Stub mcopy in PATH so the full script completes end-to-end without mtools/FAT image.
        _write_exec(
            self.fake_bin / 'mcopy',
            f"""#!/usr/bin/env python3
import sys
from pathlib import Path
src = sys.argv[3]
dst = Path(sys.argv[4])
if src.endswith('unixnu.toml'):
    dst.write_text('args = "debug=0x14e awdl=1"\\n')
elif src.endswith('kernel.macho.trustcache'):
    dst.write_bytes(bytes.fromhex({DUMMY_CDHASH!r}))
else:
    raise SystemExit(f'unexpected mcopy src: {{src}}')
""",
        )

    def _create_corefp_cache(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / 'libCoreFP.so').write_bytes(b'\x7fELF-stub')
        return directory

    def _run(self, extra_env=None, cwd=None):
        env = {
            'PATH': f'{self.fake_bin}{os.pathsep}{os.environ.get("PATH", "/usr/bin:/bin")}',
            'HOME': os.environ.get('HOME', str(self.root)),
            'TMPDIR': str(self.root),
            'UNIXNU_DIR': str(self.unixnu),
            'BUILD_ROOT': str(self.build_root),
        }
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            ['/bin/zsh', str(SCRIPT), 'testlbl', str(self.nm_dir), 'v0=awdl=1'],
            env=env,
            cwd=str(cwd or self.root),
            capture_output=True,
            text=True,
        )

    def test_default_autodetects_cache_corefp(self):
        cache_dir = self._create_corefp_cache(self.unixnu / '.cache/corefp')
        res = self._run()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(f'CoreFP .so: bundling from {cache_dir}', res.stdout)
        rec = json.loads(self.env_record.read_text())
        self.assertEqual(rec['UNIXNU_COREFP_LOCAL_DIR'], str(cache_dir))
        self.assertEqual(rec['argv'], ['build', 'payload', '--os', 'macos-27'])

    def test_opt_out_omits_corefp_even_when_cache_and_override_present(self):
        cache_dir = self._create_corefp_cache(self.unixnu / '.cache/corefp')
        res = self._run({
            'UNIXNU_INCLUDE_COREFP': '0',
            'UNIXNU_COREFP_LOCAL_DIR': str(cache_dir),
        })
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn('CoreFP .so: omitted (UNIXNU_INCLUDE_COREFP=0)', res.stdout)
        rec = json.loads(self.env_record.read_text())
        self.assertIsNone(rec['UNIXNU_COREFP_LOCAL_DIR'])

    def test_explicit_override_absolute_and_relative(self):
        self._create_corefp_cache(self.unixnu / '.cache/corefp')
        custom = self._create_corefp_cache(self.root / 'custom-corefp')
        # Relative path from caller cwd (self.root) must resolve before cd into UniXNU.
        res = self._run({'UNIXNU_COREFP_LOCAL_DIR': 'custom-corefp'}, cwd=self.root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn(f'CoreFP .so: bundling from {custom} (override)', res.stdout)
        rec = json.loads(self.env_record.read_text())
        self.assertEqual(rec['UNIXNU_COREFP_LOCAL_DIR'], str(custom))

    def test_missing_cache_warns_by_default_and_proceeds(self):
        res = self._run()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn('not found; CoreFP .so will NOT be bundled', res.stderr)
        rec = json.loads(self.env_record.read_text())
        self.assertIsNone(rec['UNIXNU_COREFP_LOCAL_DIR'])

    def test_forced_include_fails_cleanly_when_cache_missing(self):
        res = self._run({'UNIXNU_INCLUDE_COREFP': '1'})
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn('UNIXNU_INCLUDE_COREFP=1 but missing', res.stderr)
        self.assertFalse(self.env_record.exists(), './unixnu must not run when required CoreFP is missing')

    def test_forced_include_fails_cleanly_when_override_missing_lib(self):
        empty_override = self.root / 'empty-corefp'
        empty_override.mkdir()
        self._create_corefp_cache(self.unixnu / '.cache/corefp')
        res = self._run({
            'UNIXNU_INCLUDE_COREFP': '1',
            'UNIXNU_COREFP_LOCAL_DIR': str(empty_override),
        })
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn(f'UNIXNU_INCLUDE_COREFP=1 but missing {empty_override}/libCoreFP.so', res.stderr)
        self.assertFalse(self.env_record.exists())

    def test_non_forced_override_missing_lib_warns_and_unsets(self):
        empty_override = self.root / 'empty-corefp'
        empty_override.mkdir()
        res = self._run({'UNIXNU_COREFP_LOCAL_DIR': str(empty_override)})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn('missing libCoreFP.so; CoreFP .so will NOT be bundled', res.stderr)
        rec = json.loads(self.env_record.read_text())
        self.assertIsNone(rec['UNIXNU_COREFP_LOCAL_DIR'])

    def test_invalid_include_flag_rejected(self):
        res = self._run({'UNIXNU_INCLUDE_COREFP': 'yes'})
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertIn('UNIXNU_INCLUDE_COREFP must be 0 or 1', res.stderr)
        self.assertFalse(self.env_record.exists())

    def test_reuse_base_skips_payload_and_corefp_check(self):
        (self.payload_dir / 'payload.testlbl-base.img').write_bytes(b'PREBUILT-BASE')
        res = self._run({'REUSE_BASE': '1', 'UNIXNU_INCLUDE_COREFP': '1'})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertFalse(self.env_record.exists())


if __name__ == '__main__':
    unittest.main()
