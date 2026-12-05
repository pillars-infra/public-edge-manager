import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('release_identity', ROOT/'scripts/release_identity.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class ReleaseIdentityTest(unittest.TestCase):
    def test_new_owner_and_exact_tag_identity(self):
        actual = module.identity('pillars-infra/public-edge-manager', 'refs/tags/v0.8.16-rc.1')
        self.assertEqual(actual, 'https://github.com/pillars-infra/public-edge-manager/.github/workflows/release.yml@refs/tags/v0.8.16-rc.1')
        self.assertNotIn('public-edge/public-edge-manager', actual)

    def test_non_tag_and_malformed_repository_reject(self):
        for repo, ref in [('owner/repo', 'refs/heads/main'), ('owner/repo/extra', 'refs/tags/v1.0.0'), ('owner/repo', 'refs/tags/v1.0.0/other'), ('', 'refs/tags/v1.0.0')]:
            with self.assertRaises(ValueError):
                module.identity(repo, ref)
