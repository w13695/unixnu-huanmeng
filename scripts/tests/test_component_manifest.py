import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    'generate_component_manifest', ROOT / 'scripts/perf-suite/generate_component_manifest.py'
)
TOOL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TOOL)


class ComponentManifestTest(unittest.TestCase):
    def test_current_workspace_has_required_components(self):
        manifest = TOOL.build_manifest(ROOT)
        paths = {item['path'] for item in manifest['components']}
        self.assertTrue({'UniXNU', 'UniXNU-sheng', 'UniXNU-sm8550-common',
                         'UniXNU/drivers/Adreno740', 'UniXNU/drivers/AdrenoMetal',
                         'NativeMetal', 'uefi-sheng'} <= paths)
        self.assertTrue(all(len(item['commit']) == 40 for item in manifest['components']))

    def test_component_drift_is_reported_without_root_commit_check(self):
        actual = {'workspace': {'commit': 'root-new'}, 'components': [{'path': 'UniXNU', 'commit': 'b'}]}
        expected = {'workspace': {'commit': 'root-old'}, 'components': [{'path': 'UniXNU', 'commit': 'a'}]}
        errors = TOOL.compare_commits(expected, actual)
        self.assertEqual(errors, ['UniXNU: a -> b'])


if __name__ == '__main__':
    unittest.main()
