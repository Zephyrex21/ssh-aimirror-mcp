import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import cloud_vm
import mirror
import team

AWS = dict(provider="aws", profile="stage", region="ap-south-1", instance="i-0123456789abcdef0")
AZURE = dict(provider="azure", subscription="00000000-0000-0000-0000-000000000000",
             group="preview", instance="shop")
GCP = dict(provider="gcp", project="demo-shop", zone="us-central1-a", instance="shop")


class CloudTests(unittest.TestCase):
    @patch("cloud_vm.subprocess.check_output")
    def test_providers(self, run):
        for spec, cli, response, state in [(AWS, "aws", b"running", "running"),
                                            (AZURE, "az", b"PowerState/deallocated", "deallocated"),
                                            (GCP, "gcloud", b"TERMINATED", "terminated")]:
            run.return_value = response
            self.assertEqual(cloud_vm.status(spec), state)
            args = run.call_args.args[0]
            self.assertEqual(args[0], cli)
            self.assertIn(spec["instance"], args)
            self.assertEqual(run.call_args.kwargs["timeout"], 12)

    @patch("cloud_vm.subprocess.check_output")
    def test_invalid(self, run):
        for spec in [None, {}, dict(AWS, profile="--debug"), dict(AZURE, group="a;b"),
                     dict(GCP, project="--help"), dict(AWS, token="private")]:
            with self.assertRaises(ValueError):
                cloud_vm.status(spec)
        run.assert_not_called()

    @patch("cloud_vm.subprocess.check_output", side_effect=[
        b"running\nstopped", OSError(), subprocess.TimeoutExpired("test", 12), b"private"])
    def test_errors(self, run):
        for _ in range(4):
            self.assertEqual(cloud_vm.status(AWS), "unavailable")

    @patch("cloud_vm.subprocess.check_output", return_value=b"RUNNING")
    def test_permissions_and_snapshot(self, run):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/"hosts.json"
            path.write_text(json.dumps({"shop": dict(service="shop.service", cloud=GCP)}))
            engine = mirror.Mirror(path, root)
            payload = dict(op="cloud_status", args=["shop"])
            with self.assertRaises(PermissionError):
                team.handle(engine, {"10":"viewer"}, 10, payload)
            run.assert_not_called()
            team.handle(engine, {"10":"requester"}, 10, payload)
            self.assertEqual(engine.snapshot()["latest"]["shop"]["cloud"]["result"], "running")
