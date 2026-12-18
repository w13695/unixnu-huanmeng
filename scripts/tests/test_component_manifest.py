import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    'generate_component_manifest', ROOT / 'scripts/perf-suite/generate_component_manifest.py'
)
TOOL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TOOL)


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ['git', '-C', str(repo), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return res.stdout.strip()


class ComponentManifestTest(unittest.TestCase):
    def test_current_workspace_has_required_components_and_submodules(self):
        manifest = TOOL.build_manifest(ROOT)
        self.assertEqual(manifest['schema_version'], 3)
        paths = {item['path'] for item in manifest['components']}
        required = {
            'UniXNU',
            'UniXNU/drivers/Adreno740',
            'UniXNU/drivers/AdrenoMetal',
            'UniXNU/drivers/DarwinBoot',
            'UniXNU-sheng',
            'UniXNU-sheng/drivers/ShengUfs',
            'UniXNU-sheng/drivers/QcaBluetooth',
            'UniXNU-sheng/drivers/QcomDwc3',
            'UniXNU-sheng/drivers/Ath12kWifi',
            'UniXNU-sm8550-common',
            'NativeMetal',
            'uefi-sheng',
            'LLM-Docs',
        }
        self.assertTrue(required <= paths)
        self.assertTrue(all(len(item['commit']) == 40 for item in manifest['components']))
        self.assertEqual(len(manifest['workspace']['inputs_sha256']), 64)
        # Ath12kWifi __pycache__ noise must be filtered out by untracked_policy.
        ath = next(item for item in manifest['components'] if item['path'] == 'UniXNU-sheng/drivers/Ath12kWifi')
        self.assertEqual(ath['untracked_files'], [])

    def test_workspace_inputs_and_untracked_drift_are_detected(self):
        base = {
            'workspace': {
                'commit': 'root-old',
                'inputs_sha256': 'aaa',
                'tracked_worktree_dirty': False,
                'untracked_files': [],
            },
            'components': [
                {'path': 'UniXNU', 'commit': 'a', 'tracked_worktree_dirty': False, 'untracked_files': []},
            ],
        }
        # Advancing root commit alone (e.g. committing refreshed manifest) stays clean if inputs match.
        same_inputs = {
            'workspace': {
                'commit': 'root-new',
                'inputs_sha256': 'aaa',
                'tracked_worktree_dirty': False,
                'untracked_files': [],
            },
            'components': [
                {'path': 'UniXNU', 'commit': 'a', 'tracked_worktree_dirty': False, 'untracked_files': []},
            ],
        }
        self.assertEqual(TOOL.compare_commits(base, same_inputs), [])
        self.assertEqual(
            TOOL.compare_commits(base, same_inputs, strict_root_commit=True),
            ['workspace commit: root-old -> root-new'],
        )

        # Mutating workspace inputs, tracked diff, or untracked files fails --check.
        mutated = {
            'workspace': {
                'commit': 'root-new',
                'inputs_sha256': 'bbb',
                'tracked_worktree_dirty': True,
                'tracked_diff_sha256': 'diff1',
                'untracked_files': ['scripts/rogue.py'],
                'untracked_sha256': 'u1',
            },
            'components': [
                {
                    'path': 'UniXNU',
                    'commit': 'b',
                    'tracked_worktree_dirty': False,
                    'untracked_files': ['out/extra.bin'],
                    'untracked_sha256': 'cu1',
                },
            ],
        }
        errors = TOOL.compare_commits(base, mutated)
        self.assertTrue(any('workspace inputs_sha256' in e for e in errors))
        self.assertTrue(any('workspace tracked_worktree_dirty' in e for e in errors))
        self.assertTrue(any('workspace: tracked worktree diff changed' in e for e in errors))
        self.assertTrue(any('workspace untracked_files' in e for e in errors))
        self.assertTrue(any('UniXNU: a -> b' in e for e in errors))
        self.assertTrue(any('UniXNU: untracked_files' in e for e in errors))

    def test_untracked_content_hash_and_pycache_policy_in_real_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            repo.mkdir()
            _git(repo, 'init')
            _git(repo, 'config', 'user.name', 'Test User')
            _git(repo, 'config', 'user.email', 'test@example.com')
            (repo / 'scripts').mkdir()
            (repo / 'scripts' / 'a.py').write_text('print(1)\n')
            _git(repo, 'add', 'scripts/a.py')
            _git(repo, 'commit', '-m', 'init')

            # __pycache__ / .pyc / .DS_Store ignored cleanly
            (repo / 'scripts' / '__pycache__').mkdir()
            (repo / 'scripts' / '__pycache__' / 'a.cpython-313.pyc').write_bytes(b'\x00\x01')
            (repo / '.DS_Store').write_bytes(b'ds')
            files, digest = TOOL.collect_untracked(repo)
            self.assertEqual(files, [])
            self.assertIsNone(digest)

            # Real untracked artifact is captured and content-hashed
            (repo / 'extra.bin').write_bytes(b'v1')
            files1, digest1 = TOOL.collect_untracked(repo)
            self.assertEqual(files1, ['extra.bin'])
            self.assertIsNotNone(digest1)
            (repo / 'extra.bin').write_bytes(b'v2')
            files2, digest2 = TOOL.collect_untracked(repo)
            self.assertEqual(files2, ['extra.bin'])
            self.assertNotEqual(digest1, digest2)

            # Workspace input hash changes when a tracked file is edited OR committed,
            # but excludes the manifest file itself.
            h1 = TOOL.hash_workspace_inputs(repo, {TOOL.MANIFEST_RELPATH})
            (repo / 'manifest').mkdir()
            (repo / TOOL.MANIFEST_RELPATH).write_text('{}\n')
            _git(repo, 'add', TOOL.MANIFEST_RELPATH)
            h_with_manifest = TOOL.hash_workspace_inputs(repo, {TOOL.MANIFEST_RELPATH})
            self.assertEqual(h1, h_with_manifest)

            (repo / 'scripts' / 'a.py').write_text('print(2)\n')
            h2 = TOOL.hash_workspace_inputs(repo, {TOOL.MANIFEST_RELPATH})
            self.assertNotEqual(h1, h2)


if __name__ == '__main__':
    unittest.main()
