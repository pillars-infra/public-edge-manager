import importlib.util
import io
import tarfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('pin_release_chart', Path(__file__).resolve().parents[1] / 'scripts/pin_release_chart.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
IMAGE = 'ghcr.io/customer/public-edge-manager'
DIGEST = 'sha256:' + 'b' * 64
VALUES = 'image:\n  repository: old/image\n  digest: ""\n  tag: "1.0.0"\nother:\n  digest: retain\n'


def archive(values):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode='w:gz') as tar:
        item = tarfile.TarInfo('public-edge-manager/values.yaml')
        data = values.encode()
        item.size = len(data)
        tar.addfile(item, io.BytesIO(data))
    return output.getvalue()


class ReleaseChartTests(unittest.TestCase):
    def test_pin_changes_only_controller_identity(self):
        pinned = module.pin(VALUES, IMAGE, DIGEST)
        self.assertIn('repository: "' + IMAGE + '"', pinned)
        self.assertIn('digest: "' + DIGEST + '"', pinned)
        self.assertIn('other:\n  digest: retain', pinned)
        module.verify(archive(pinned), IMAGE, DIGEST)

    def test_package_cannot_retain_old_controller(self):
        with self.assertRaisesRegex(ValueError, 'does not match'):
            module.verify(archive(VALUES), IMAGE, DIGEST)
        with self.assertRaises(ValueError):
            module.pin('other: value\n', IMAGE, DIGEST)
