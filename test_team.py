import json
import os
from pathlib import Path
import socket
import socketserver
import tempfile
import threading
import unittest

import mirror
import team


class TeamTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.engine = mirror.Mirror(root=self.root)
        self.roles = {"11001": "viewer", "11002": "requester", "11003": "reviewer"}

    def call(self, uid, op, *args):
        return team.handle(self.engine, self.roles, uid, dict(op=op, args=list(args)))

    def test_roles(self):
        self.assertTrue(self.call(11001, "inventory")["demo"])
        for uid in [11001, 11003, 999]:
            for op in team.REQUEST:
                with self.assertRaises(PermissionError):
                    self.call(uid, op, "checkout")
        with self.assertRaises(PermissionError):
            self.call(11001, "diagnose", "edge", "load")
        with self.assertRaises(PermissionError):
            self.call(999, "inventory")
        with self.assertRaises(ValueError):
            team.handle(self.engine, self.roles, 11001, dict(op="inventory", args=[], uid=11003))

    def test_distinct_actors(self):
        ticket = self.call(11002, "request_restart", "checkout")
        args = ("service", ticket, "checkout", "shop.service")
        with self.assertRaises(PermissionError):
            self.call(11002, "approve", *args)
        self.assertEqual(self.call(11003, "approve", *args), "verified")
        with self.assertRaises(ValueError):
            self.call(11003, "approve", *args)
        audit = {e["task"]: e["actor_uid"] for e in self.call(11001, "timeline") if e["ticket"] == ticket}
        self.assertEqual((audit["requested"], audit["approved"]), (11002, 11003))

    def test_role_change_and_revocation(self):
        ticket = self.call(11002, "request_restart", "checkout")
        self.roles["11002"] = "reviewer"
        for uid in (11002, 11003):
            with self.assertRaises(PermissionError):
                self.call(uid, "approve", "service", ticket, "checkout", "shop.service")
        del self.roles["11002"]
        with self.assertRaises(PermissionError):
            self.call(11003, "approve", "service", ticket, "checkout", "shop.service")

    def test_no_legacy_approval(self):
        ticket = self.engine.request("checkout")
        with self.assertRaises(PermissionError):
            self.call(11003, "approve", "service", ticket, "checkout", "shop.service")

    def test_invalid_policy(self):
        policy = self.root/"roles.json"
        for text in ['{"11001":"viewer","11001":"reviewer"}', '{"11001":"admin"}',
                     '{"0":"viewer"}', '{"65534":"reviewer"}', '{}']:
            policy.write_text(text)
            with self.assertRaises(ValueError):
                team.load_roles(policy)
        policy.write_text(json.dumps(self.roles))
        policy.chmod(0o666)
        with self.assertRaises(PermissionError):
            team.load_roles(policy)

    @unittest.skipUnless(hasattr(socket, "SO_PEERCRED") and os.getuid() not in (0, 65534),
                         "Requires unprivileged Linux")
    def test_peer_credentials(self):
        path = self.root/"test.sock"
        policy = self.root/"roles.json"
        policy.write_text(json.dumps({str(os.getuid()): "viewer"}))
        with socketserver.UnixStreamServer(str(path), team.Handler) as server:
            server.engine, server.policy = self.engine, policy
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.assertTrue(team.client(path, "inventory")["demo"])
                with self.assertRaises(ValueError):
                    team.client(path, "request_restart", "checkout")
                policy.write_text(json.dumps({str(os.getuid()): "requester"}))
                ticket = team.client(path, "request_restart", "checkout")
                policy.write_text(json.dumps({str(os.getuid()): "reviewer"}))
                with self.assertRaises(ValueError):
                    team.client(path, "approve", "service", ticket, "checkout", "shop.service")
                with socket.socket(socket.AF_UNIX) as sock:
                    sock.connect(str(path))
                    sock.sendall(b'{"op":"inventory","args":[],"uid":11002}\n')
                    self.assertIn("error", json.loads(sock.recv(4096)))
            finally:
                server.shutdown()
                thread.join()
