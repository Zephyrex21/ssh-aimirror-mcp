import json
from pathlib import Path
import shlex
import tempfile
import unittest
from unittest.mock import Mock, patch

from mirror import Mirror
from rollback import Rollback

UID = "12345678-1234-1234-1234-123456789abc"
CURRENT = "example.invalid/shop@sha256:" + "a"*64
OLD = "example.invalid/shop@sha256:" + "b"*64
FIRST = f"{UID}|10|3|shop|{CURRENT}||2|3|2|2|2|2"
UPDATED = f"{UID}|11|4|shop|{OLD}|false|2|3|2|2|2|2"
READY = UPDATED.replace("false|2|3", "false|2|4")


class TestRollback(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.policy = dict(uid=UID, container="shop", current=CURRENT, previous=OLD)
        self.transport = Mock(return_value=FIRST)
        self.engine = self.config()
        self.action = Rollback(self.engine, "stage", self.transport)

    def config(self):
        path = self.root/"hosts.json"
        target = dict(context="staging", namespace="store", deployment="api")
        path.write_text(json.dumps({"stage": dict(service="api.service", kubernetes=target,
                                                 rollback=self.policy)}))
        return Mirror(path, self.root)

    def test_policy(self):
        with self.assertRaises(ValueError):
            Rollback(Mirror(root=self.root), "edge", self.transport)
        for value in (CURRENT, "shop:latest", "other/"+OLD, OLD+"'", OLD+";id"):
            self.policy["previous"] = value
            with self.assertRaises(ValueError):
                self.config()
        self.transport.assert_not_called()

    def test_deny_and_replay(self):
        ticket = self.action.request()["ticket"]
        self.assertEqual(self.action.decide(ticket, "10", False), "denied")
        with self.assertRaises(ValueError):
            self.action.decide(ticket, "10", True)
        self.assertEqual(self.transport.call_count, 1)

    def test_expiry_and_binding(self):
        with patch("rollback.time.time", return_value=100):
            ticket = self.action.request()["ticket"]
            with self.assertRaises(ValueError):
                self.action.decide(ticket, "11", True)
        with self.assertRaises(ValueError):
            self.action.decide(ticket, "10", True)
        self.assertEqual(self.transport.call_count, 1)

    def test_drift(self):
        for changed in (FIRST.replace("|10|", "|20|"), FIRST.replace(UID, "other"),
                        FIRST.replace(CURRENT, OLD), FIRST.replace("||", "|true|"),
                        FIRST.replace("shop|", "changed|"), "bad"):
            self.transport.reset_mock()
            self.transport.side_effect = [FIRST, changed]
            ticket = self.action.request()["ticket"]
            self.assertEqual(self.action.decide(ticket, "10", True), "cancelled")
            self.assertEqual(self.transport.call_count, 2)

    def test_timeout(self):
        self.transport.side_effect = [FIRST, FIRST, OSError()]
        ticket = self.action.request()["ticket"]
        self.assertEqual(self.action.decide(ticket, "10", True), "unknown")
        with self.assertRaises(ValueError):
            self.action.decide(ticket, "10", True)
        with self.assertRaises(ValueError):
            self.action.verify(ticket)

    def test_patch_and_verification(self):
        self.transport.side_effect = [FIRST, FIRST, UPDATED, UPDATED, READY,
                                      READY.replace("|11|4|", "|12|5|")]
        ticket = self.action.request()["ticket"]
        self.assertEqual(self.action.decide(ticket, "10", True), "submitted")
        args = shlex.split(self.transport.call_args.args[1])
        ops = json.loads(args[args.index("-p")+1])
        self.assertEqual([op["op"] for op in ops], ["test"]*4+["replace"])
        self.assertEqual([op["value"] for op in ops], [UID, "10", "shop", CURRENT, OLD])
        self.assertEqual(ops[-1]["path"], "/spec/template/spec/containers/0/image")
        self.assertEqual([self.action.verify(ticket) for _ in range(3)], ["pending","ready","changed"])
