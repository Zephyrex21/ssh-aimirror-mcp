import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mirror import Mirror

IMAGE = "sha256:" + "a" * 64
ID = "b" * 64
EXITED = f"/shop {ID} {IMAGE} exited"
RUNNING = EXITED.replace("exited", "running")


class Operations(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.spec = dict(service="shop.service", container="shop", expected_image=IMAGE,
                         allow_start=True, kubernetes=dict(context="local", namespace="test",
                                                          deployment="shop"))
        self.engine = self.config()

    def config(self):
        path = self.root / "policy.json"
        path.write_text(json.dumps({"stage": self.spec}))
        return Mirror(path, self.root)

    def ticket(self):
        return self.engine.request_start("stage")["ticket"]

    @patch("mirror.ssh", side_effect=[EXITED, EXITED, ID, RUNNING])
    def test_verified(self, ssh):
        ticket = self.ticket()
        with self.assertRaises(ValueError):
            self.engine.decide_start(ticket, "stage", "d"*64, True)
        self.assertEqual(self.engine.decide_start(ticket, "stage", ID, True), "verified")
        with self.assertRaises(ValueError):
            self.engine.decide_start(ticket, "stage", ID, True)
        self.assertEqual(ssh.call_count, 4)
        self.assertEqual(ssh.call_args_list[2].args, ("stage", "docker container start "+ID))

    @patch("mirror.ssh", side_effect=[EXITED, EXITED, OSError()])
    def test_uncertain(self, ssh):
        ticket = self.ticket()
        self.assertEqual(self.engine.decide_start(ticket, "stage", ID, True), "unknown")
        with self.assertRaises(ValueError):
            self.engine.decide_start(ticket, "stage", ID, True)

    def test_changed_target(self):
        for replacement in (RUNNING, EXITED.replace(ID, "e"*64),
                            EXITED.replace(IMAGE, "sha256:"+"f"*64), OSError()):
            with patch("mirror.ssh", side_effect=[EXITED, replacement]) as ssh:
                self.assertEqual(self.engine.decide_start(self.ticket(), "stage", ID, True), "cancelled")
                self.assertEqual(ssh.call_count, 2)

    @patch("mirror.ssh", return_value=EXITED)
    def test_deny_and_expire(self, ssh):
        ticket = self.ticket()
        self.assertEqual(self.engine.decide_start(ticket, "stage", ID, False), "denied")
        with self.assertRaises(ValueError):
            self.engine.decide_start(ticket, "stage", ID, True)
        with patch("mirror.time.time", return_value=10):
            ticket = self.ticket()
        with self.assertRaises(ValueError):
            self.engine.decide_start(ticket, "stage", ID, True)
        self.assertEqual(ssh.call_count, 2)

    @patch("mirror.ssh")
    def test_default_deny(self, ssh):
        del self.spec["allow_start"]
        with self.assertRaises(ValueError):
            self.config().request_start("stage")
        ssh.assert_not_called()

    @patch("mirror.ssh", side_effect=["2|2|3|3|3|3|3", "3|2|3|3|3|3|3", "2|2|3|3|2|2|3",
                                     "2|2|0||||", "internal-secret"])
    def test_rollout(self, ssh):
        self.assertEqual([self.engine.rollout("stage")["status"] for _ in range(5)],
                         ["ready", "pending", "pending", "scaled to zero", "unavailable"])
        self.assertNotIn("internal-secret", str(self.engine.history()))
        self.assertIn("--context=local --namespace=test get deployment shop", ssh.call_args.args[1])

    def test_invalid_context(self):
        self.spec["kubernetes"]["context"] = "test;id"
        with self.assertRaises(ValueError):
            self.config()

    def test_evidence(self):
        result = Mirror(root=self.root).investigate("checkout")
        self.assertEqual(len(result["findings"]), 2)
        self.assertEqual(result["deployment"], "mismatch")
