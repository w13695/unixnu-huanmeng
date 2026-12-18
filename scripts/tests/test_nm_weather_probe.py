import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PROBE_DIR = ROOT / "scripts" / "nm-weather-probe"
BUILD_SH = PROBE_DIR / "build.sh"


class NmWeatherProbeSafetyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.out_dir = Path(cls._tmp.name)
        env = dict(os.environ)
        env["ARCH"] = "arm64"
        env["OUT_DIR"] = str(cls.out_dir)
        env["UNIXNU_CODESIGN_PAGESIZE"] = "16384"
        res = subprocess.run(
            ["sh", str(BUILD_SH)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"build.sh failed: {res.stdout}\n{res.stderr}")
        cls.bin_path = cls.out_dir / "nm-weather-probe"

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def run_probe(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(self.bin_path), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_codesign_pagesize_and_invalid_pagesize_rejected(self) -> None:
        info = subprocess.run(
            ["codesign", "--display", "--verbose=4", str(self.bin_path)],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("Page size=16384", info.stdout + info.stderr)

        env = dict(os.environ)
        env["ARCH"] = "arm64"
        env["OUT_DIR"] = str(self.out_dir / "bad")
        env["UNIXNU_CODESIGN_PAGESIZE"] = "8192"
        bad = subprocess.run(["sh", str(BUILD_SH)], env=env, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("4096 or 16384", bad.stderr)

    def test_fault_mode_rejects_missing_case_batch(self) -> None:
        res = self.run_probe("--allow-fault", "--confirm-fault", "I_ACCEPT_FREEZE_OR_REBOOT")
        self.assertEqual(res.returncode, 2)
        self.assertIn("single explicit fault --case", res.stderr)

    def test_fault_mode_rejects_non_fault_case(self) -> None:
        res = self.run_probe(
            "--case", "t1_tier2_valid",
            "--allow-fault",
            "--confirm-fault", "I_ACCEPT_FREEZE_OR_REBOOT",
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("single explicit fault --case", res.stderr)

    def test_fault_case_requires_allow_fault_and_exact_token(self) -> None:
        res_no_flag = self.run_probe("--case", "t3_tier2_oob_slot")
        self.assertEqual(res_no_flag.returncode, 2)
        self.assertIn("I_ACCEPT_FREEZE_OR_REBOOT", res_no_flag.stderr)

        res_bad_tok = self.run_probe(
            "--case", "t3_tier2_oob_slot",
            "--allow-fault",
            "--confirm-fault", "WRONG_TOKEN",
        )
        self.assertEqual(res_bad_tok.returncode, 2)
        self.assertIn("I_ACCEPT_FREEZE_OR_REBOOT", res_bad_tok.stderr)

    def test_fault_case_rejects_missing_bootargs_preflight_on_host(self) -> None:
        res = self.run_probe(
            "--case", "t3_tier2_oob_slot",
            "--allow-fault",
            "--confirm-fault", "I_ACCEPT_FREEZE_OR_REBOOT",
            "--dry-run-preflight",
        )
        self.assertEqual(res.returncode, 2)
        self.assertIn("gpu-ifpc=0 and gpu-acd=0", res.stderr)

    def test_unknown_case_rejected(self) -> None:
        res = self.run_probe("--case", "t99_nonexistent")
        self.assertEqual(res.returncode, 2)
        self.assertIn("unknown --case", res.stderr)

    def test_safe_case_dry_run_and_0600_log_permissions(self) -> None:
        dry = self.run_probe("--case", "t1_tier2_valid", "--dry-run-preflight")
        self.assertEqual(dry.returncode, 0, msg=dry.stderr)
        self.assertIn("PREFLIGHT OK case=t1_tier2_valid fault=0", dry.stdout)

        log_path = self.out_dir / "probe.log"
        # Pre-create with overly broad 0644 permissions to confirm fchmod tightens to 0600.
        log_path.write_text("")
        os.chmod(log_path, 0o644)
        run = self.run_probe("--case", "t1_tier2_valid", "--log", str(log_path))
        self.assertEqual(run.returncode, 0, msg=run.stdout + run.stderr)
        mode = stat.S_IMODE(log_path.stat().st_mode)
        self.assertEqual(mode, 0o600, f"expected 0600, got {oct(mode)}")
        self.assertIn("END   case=t1_tier2_valid ok=1", log_path.read_text())


if __name__ == "__main__":
    unittest.main()
