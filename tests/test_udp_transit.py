import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(shutil.which('helm'), 'Helm required')
class UDPTransitTests(unittest.TestCase):
    def render(self, *args):
        return subprocess.run(['helm','template','transit',str(ROOT),'-f',str(ROOT/'examples/udp-transit.yaml'),*args],capture_output=True,text=True)

    def test_opt_in_and_explicit_edges(self):
        default=subprocess.run(['helm','template','transit',str(ROOT)],capture_output=True,text=True,check=True)
        self.assertNotIn('name: public-edge-transit-',default.stdout)
        p=self.render(); self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn('UDP4-LISTEN:30444,fork,reuseaddr',p.stdout)
        self.assertIn('hostPort: 30444, protocol: UDP',p.stdout)
        self.assertIn('values: ["edge-a"]',p.stdout)
        self.assertIn('values: ["edge-b"]',p.stdout)
        self.assertNotIn('kind: Secret',p.stdout)

    def test_invalid_or_unscoped_route_rejected(self):
        for key,value in [('nodeNames','null'),('allowedSourceCIDRs','null'),('listenPort','80'),('upstreamPort','65536'),('upstreamHost','bad;exec'),('name','../bad')]:
            with self.subTest(key=key):
                p=self.render('--set',f'udpTransit.routes[0].{key}={value}')
                self.assertNotEqual(p.returncode,0,p.stdout)
