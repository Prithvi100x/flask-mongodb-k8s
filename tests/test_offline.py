"""No cluster, pip install, or external network needed."""
import json
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "scripts"))
import storage
import verify


class Documents(unittest.TestCase):
    def test_local_override(self):
        self.assertEqual(storage.mongo_uri({}), "mongodb://localhost:27017/")
        self.assertEqual(storage.mongo_uri({"MONGODB_URI": "mongodb://local/"}), "mongodb://local/")

    def test_authenticated_uri(self):
        env = {"MONGO_USERNAME": "a@b", "MONGO_PASSWORD": "a+b/% #"}
        self.assertEqual(storage.mongo_uri(env),
                         "mongodb://a%40b:a%2Bb%2F%25+%23@mongo:27017/flask_db?authSource=flask_db")

    def test_missing_credentials(self):
        for key in ["MONGO_USERNAME", "MONGO_PASSWORD"]:
            with self.assertRaises(ValueError):
                storage.mongo_uri({key: "only"})

    def test_bad_payloads_do_not_write(self):
        collection = Mock()
        for obj in [[], 1, False, None, "text"]:
            self.assertEqual(storage.insert(collection, obj)[1], 400)
        collection.insert_one.assert_not_called()

    def test_write_receipt(self):
        collection = Mock()
        doc = {"sampleKey": "sampleValue"}
        self.assertEqual(storage.insert(collection, doc), ({"status": "Data inserted"}, 201))
        collection.insert_one.assert_called_once_with(doc)

    def test_read_excludes_id(self):
        collection = Mock()
        collection.find.return_value = iter([{"a": 1}])
        self.assertEqual(storage.read_all(collection), [{"a": 1}])
        collection.find.assert_called_once_with({}, {"_id": 0})


class Configuration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = {}
        for path in sorted((ROOT / "k8s").rglob("*.yaml*")):
            raw = subprocess.check_output(
                ["kubectl", "patch", "--local", "--type=merge", "-p", "{}", "-o", "json", "-f", "-"],
                input=path.read_bytes())
            cls.items[path.name.split("-")[0]] = json.loads(raw)
        cls.pods = [cls.items[key]["spec"]["template"]["spec"] for key in ("06", "07")]
        cls.mongo, cls.flask = [pod["containers"][0] for pod in cls.pods]

    def test_resources_and_namespace(self):
        self.assertEqual(len(self.items), 11)
        namespace = self.items["00"]["metadata"]["name"]
        for resource in self.items.values():
            if resource["kind"] not in ("Namespace", "PersistentVolume"):
                self.assertEqual(resource["metadata"]["namespace"], namespace)

    def test_requests_limits(self):
        for container in (self.mongo, self.flask):
            self.assertEqual(container["resources"], {
                "requests": {"cpu": "200m", "memory": "250M"},
                "limits": {"cpu": "500m", "memory": "500M"}})

    def test_services(self):
        for service, workload in [("05", "06"), ("08", "07")]:
            svc = self.items[service]["spec"]
            pod = self.items[workload]["spec"]["template"]
            self.assertEqual(svc["selector"], pod["metadata"]["labels"])
            self.assertEqual(svc["ports"][0]["targetPort"],
                             pod["spec"]["containers"][0]["ports"][0]["containerPort"])
        self.assertEqual(self.items["05"]["spec"]["clusterIP"], "None")
        self.assertEqual(self.items["05"]["spec"].get("type", "ClusterIP"), "ClusterIP")
        self.assertEqual(self.items["08"]["spec"]["type"], "NodePort")
        host = next(e["value"] for e in self.flask["env"] if e["name"] == "MONGO_HOST")
        self.assertEqual(host, self.items["05"]["metadata"]["name"])
        self.assertEqual(host, self.items["06"]["spec"]["serviceName"])

    def test_access_and_secrets(self):
        secret = self.items["01"]
        self.assertEqual(secret["stringData"]["app-password"], "__APP_PASSWORD__")
        self.assertEqual(secret["stringData"]["root-password"], "__ROOT_PASSWORD__")
        for container in (self.mongo, self.flask):
            for env in container["env"]:
                if "valueFrom" in env:
                    ref = env["valueFrom"]["secretKeyRef"]
                    self.assertEqual(ref["name"], secret["metadata"]["name"])
                    self.assertIn(ref["key"], secret["stringData"])
                    if container is self.flask:
                        self.assertTrue(ref["key"].startswith("app-"))
        self.assertIn('role: "readWrite", db: "flask_db"', self.items["02"]["data"]["create-app-user.js"])

    def test_storage(self):
        pv, pvc = self.items["03"], self.items["04"]
        self.assertEqual(pv["spec"]["claimRef"]["name"], pvc["metadata"]["name"])
        self.assertEqual(pvc["spec"]["volumeName"], pv["metadata"]["name"])
        self.assertEqual(pv["spec"]["capacity"], pvc["spec"]["resources"]["requests"])
        self.assertEqual(pv["spec"]["storageClassName"], pvc["spec"]["storageClassName"])
        volumes = {v["name"]: v for v in self.pods[0]["volumes"]}
        name = next(m["name"] for m in self.mongo["volumeMounts"] if m["mountPath"] == "/data/db")
        self.assertEqual(volumes[name]["persistentVolumeClaim"]["claimName"], pvc["metadata"]["name"])
        self.assertEqual(volumes["init"]["configMap"]["name"], self.items["02"]["metadata"]["name"])

    def test_scaling(self):
        spec = self.items["09"]["spec"]
        self.assertEqual(spec["scaleTargetRef"]["name"], self.items["07"]["metadata"]["name"])
        self.assertEqual(self.items["07"]["spec"]["replicas"], 2)
        self.assertEqual((spec["minReplicas"], spec["maxReplicas"]), (2, 5))
        self.assertEqual(spec["metrics"][0]["resource"],
                         {"name": "cpu", "target": {"type": "Utilization", "averageUtilization": 70}})

    def test_deployment_image_override(self):
        for image in [self.flask["image"], "flask-mongo-app:test"]:
            with self.subTest(image=image):
                result = subprocess.check_output(
                    ["bash", "scripts/deploy.sh", "--render", image], cwd=ROOT)
                self.assertIn("image: " + image, result.decode())
                self.assertIn("imagePullPolicy: IfNotPresent", result.decode())

    def test_shell_syntax(self):
        for path in [ROOT / "Run.command", *ROOT.glob("scripts/*.sh")]:
            subprocess.run(["bash", "-n", str(path)], check=True)


class Measurement(unittest.TestCase):
    def setUp(self):
        self.fixture = {"ActualQPS": 3.0, "ActualDuration": 300000000000,
                        "RetCodes": {"200": 898, "503": 1, "-1": 1},
                        "DurationHistogram": {"Percentiles": [{"Percentile": 99, "Value": 0.025}]}}

    def test_report_in_mixed_log(self):
        log = '{"level":"info"}\n' + json.dumps(self.fixture, indent=2) + "\nend"
        self.assertEqual(verify.parse_fortio(log), (900, 2, 3.0, 25.0))

    def test_fortio_receipt_inside_json(self):
        report = json.dumps(self.fixture, indent=2)
        receipt = "Successfully wrote 7725 bytes of Json data to stdout\n"
        mixed = report.replace('  "RetCodes"', receipt + '  "RetCodes"')
        self.assertEqual(verify.parse_fortio(mixed), (900, 2, 3.0, 25.0))

    def test_missing_results_rejected(self):
        with self.assertRaises(RuntimeError):
            verify.parse_fortio("connection failed")

    def test_short_run_rejected(self):
        self.fixture["ActualDuration"] = 2000000
        with self.assertRaises(RuntimeError):
            verify.parse_fortio(json.dumps(self.fixture))

    def test_missing_cpu_is_unknown(self):
        with patch.object(verify, "get", side_effect=[{}, {"spec": {"replicas": 2}, "status": {}}]):
            self.assertEqual(verify.sample(), (None, 2, 0))

    def test_replica_cap(self):
        with patch.object(verify, "get", side_effect=[{}, {"spec": {"replicas": 6}, "status": {}}]):
            with self.assertRaises(RuntimeError):
                verify.sample()

    def test_scale_down_waits_for_termination(self):
        status = {"status": {"currentReplicas": 2, "desiredReplicas": 2}}
        pods = [{"metadata": {}}, {"metadata": {}}]
        terminating = {"metadata": {"deletionTimestamp": "2026-12-22T07:18:01Z"}}
        with patch.object(verify, "get", return_value=status), patch.object(verify, "kubectl") as command:
            command.return_value = json.dumps({"items": pods + [terminating]})
            self.assertFalse(verify.settled())
            command.return_value = json.dumps({"items": pods})
            self.assertTrue(verify.settled())

    def simulate_load(self, peak, errors):
        self.fixture["RetCodes"] = {"200": 900 - errors, "503": errors}
        def fake_command(*args):
            if args[0] == "create":
                return "pod/test-load"
            if args[0] == "logs":
                return json.dumps(self.fixture)
            return ""
        phases = [{"status": {"phase": p}} for p in ("Running", "Succeeded", "Succeeded")]
        readings = [(4, 2, 2), (115, peak, peak), (80, peak, peak), (5, 2, 2)]
        with tempfile.TemporaryDirectory() as temp, patch.object(verify, "OUT", Path(temp)), \
                patch.object(verify, "settled", return_value=True), \
                patch.object(verify, "get", side_effect=phases), \
                patch.object(verify, "sample", side_effect=readings), \
                patch.object(verify, "kubectl", side_effect=fake_command) as command, \
                patch.object(verify.time, "sleep"), patch.object(verify, "record"), patch("builtins.print"):
            try:
                verify.load_test()
            finally:
                command.assert_called_with("delete", "pod/test-load", "--ignore-not-found", "--wait=false")

    def test_simulated_scale_cycle(self):
        self.simulate_load(5, 0)

    def test_simulated_no_scale_out(self):
        with self.assertRaisesRegex(RuntimeError, "scale-out"):
            self.simulate_load(2, 0)

    def test_partial_scale_out_is_reported(self):
        with self.assertRaisesRegex(RuntimeError, "five ready"):
            self.simulate_load(4, 0)

    def test_simulated_traffic_errors(self):
        with self.assertRaisesRegex(RuntimeError, "failed calls"):
            self.simulate_load(5, 1)


if __name__ == "__main__":
    unittest.main()
