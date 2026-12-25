"""Exercise the rendered chart, including Kubernetes node-field constraints."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("helm"), "Helm is required for chart rendering")
class ChartPlacementTests(unittest.TestCase):
    def terms(self, names):
        rendered = subprocess.check_output([
            "helm", "template", "placement-test", str(ROOT),
            "-f", str(ROOT / "examples/values-example.yaml"), "--set", "enabled=true", "--set-json", f"workload.nodeNames={json.dumps(names)}",
        ], text=True)
        workload = next(obj for obj in yaml.safe_load_all(rendered)
                        if obj and obj.get("kind") == "DaemonSet"
                        and obj["metadata"]["name"] == "public-edge-manager")
        return workload["spec"]["template"]["spec"]["affinity"]["nodeAffinity"][
            "requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]

    def test_explicit_nodes_are_independent_alternatives(self):
        for names in (["authority-a"], ["authority-a", "authority-b"]):
            with self.subTest(names=names):
                terms = self.terms(names)
                self.assertEqual(len(terms), len(names))
                for term, name in zip(terms, names):
                    self.assertNotIn("matchExpressions", term)
                    self.assertEqual(term["matchFields"], [{
                        "key": "metadata.name", "operator": "In", "values": [name]}])

    def test_empty_node_names_preserves_discovery_placement(self):
        terms = self.terms([])
        self.assertEqual(len(terms), 1)
        self.assertNotIn("matchFields", terms[0])
        self.assertEqual(terms[0]["matchExpressions"][0]["values"], ["true"])


@unittest.skipUnless(shutil.which("helm"), "Helm is required for chart rendering")
class PinnedTopologyTests(unittest.TestCase):
    NODE_TAINTS = {"node.kubernetes.io/not-ready", "node.kubernetes.io/unreachable"}

    def tolerations(self, *args):
        output = subprocess.check_output([
            "helm", "template", "pinned-test", str(ROOT),
            "-f", str(ROOT / "tests/transfer-topology-values.yaml"),
            "-s", "templates/transfer-topology.yaml", *args,
        ], text=True)
        pods = {item["metadata"]["name"]: item["spec"]["template"]["spec"]
                for item in yaml.safe_load_all(output) if item and item["kind"] == "Deployment"}
        self.assertEqual(set(pods), {"public-edge-manager-hidden-primary", "public-edge-manager-secondary-edge-us"})
        self.assertTrue(all(pod["nodeName"] for pod in pods.values()))
        return [pod["tolerations"] for pod in pods.values()]

    def test_pinned_pods_are_not_evicted_from_their_only_node(self):
        expected = [{"key": key, "operator": "Exists", "effect": "NoExecute"}
                    for key in sorted(self.NODE_TAINTS)]
        for tolerations in self.tolerations():
            self.assertEqual(tolerations, expected)

    def test_workload_tolerations_are_kept_without_restoring_eviction(self):
        dedicated = {"key": "dedicated", "operator": "Exists", "effect": "NoSchedule"}
        draining = {"key": "draining", "operator": "Exists", "effect": "NoExecute", "tolerationSeconds": 30}
        finite = {"key": "node.kubernetes.io/unreachable", "operator": "Exists",
                  "effect": "NoExecute", "tolerationSeconds": 300}
        for tolerations in self.tolerations(
                "--set-json", f"workload.tolerations={json.dumps([dedicated, draining, finite])}"):
            self.assertIn(dedicated, tolerations)
            self.assertIn(draining, tolerations)
            self.assertNotIn(finite, tolerations)
            self.assertLessEqual(self.NODE_TAINTS, {item["key"] for item in tolerations})


@unittest.skipUnless(shutil.which("helm"), "Helm is required for chart rendering")
class EntryPlacementTests(unittest.TestCase):
    def render(self, *args):
        output = subprocess.check_output([
            "helm", "template", "entry-test", str(ROOT),
            "-f", str(ROOT / "examples/values-example.yaml"), "--set", "enabled=true",
            "-s", "templates/redirector.yaml", *args,
        ], text=True)
        return {item["kind"]: item["spec"] for item in yaml.safe_load_all(output) if item}

    def test_existing_proxy_owns_host_listeners(self):
        args = ("--set", "redirector.mode=behind-proxy", "--set-json",
                'redirector.sniRoutes={"entry.test":{"host":"baseline","port":443}}',
                "--set-json", 'redirector.runtimeSni={"entry.test":{"green":{"host":"alternate","port":443}}}')
        for discovery in ("true", "false"):
            docs = self.render(*args, "--set", f"discovery.enabled={discovery}")
            self.assertEqual(set(docs), {"Deployment", "Service"})
            svc, deployment = docs["Service"], docs["Deployment"]
            self.assertEqual(svc["type"], "ClusterIP")
            self.assertEqual(svc["ports"][0]["port"], 8443)
            self.assertEqual(svc["selector"], deployment["template"]["metadata"]["labels"])
            pod = deployment["template"]["spec"]
            self.assertFalse(pod.get("hostNetwork"))
            self.assertFalse(pod["automountServiceAccountToken"])
            container = pod["containers"][0]
            self.assertEqual(container["ports"], [{"name":"https","containerPort":8443,"protocol":"TCP"}])
            self.assertIn({"name":"REDIRECTOR_MODE","value":"behind-proxy"}, container["env"])
            self.assertTrue(container["volumeMounts"][0]["readOnly"])

    def test_node_mode_retains_public_ports(self):
        docs = self.render("--set", "discovery.enabled=true")
        pod = docs["DaemonSet"]["template"]["spec"]
        self.assertTrue(pod["hostNetwork"])
        self.assertEqual([p["hostPort"] for p in pod["containers"][0]["ports"]], [80, 443])
