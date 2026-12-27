import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from mirror import Mirror


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.m = Mirror(root=self.root)

    def live(self, restart=False, unit="shop.service"):
        path = self.root / "hosts.json"
        path.write_text(json.dumps({"shop": {"service": unit, "restart": restart}}))
        return Mirror(path, self.root)

    def test_policy(self):
        with self.assertRaises(ValueError):
            self.live().request("shop")
        for unit in ["a;id.service", "-x.service", "bad name.service"]:
            with self.assertRaises(ValueError):
                self.live(unit=unit)
        for args in [("edge", "exec"), ("other", "load")]:
            with self.assertRaises(ValueError):
                self.m.check(*args)

    def test_recovery(self):
        ticket = self.m.request("checkout")
        for host, unit in [("edge", "shop.service"), ("checkout", "other.service")]:
            with self.assertRaises(ValueError):
                self.m.decide(ticket, host, unit, True)
        self.assertEqual(self.m.decide(ticket, "checkout", "shop.service", True), "verified")
        with self.assertRaises(ValueError):
            self.m.decide(ticket, "checkout", "shop.service", True)
        self.assertEqual(self.m.check("checkout", "service"), "active")

    def test_expired(self):
        with patch("mirror.time.time", return_value=100):
            ticket = self.m.request("checkout")
        with self.assertRaises(ValueError):
            self.m.decide(ticket, "checkout", "shop.service", True)

    def test_denied(self):
        ticket = self.m.request("checkout")
        self.m.decide(ticket, "checkout", "shop.service", False)
        with self.assertRaises(ValueError):
            self.m.decide(ticket, "checkout", "shop.service", True)

    @patch("mirror.ssh", side_effect=["failed", "active"])
    def test_recovered_before_approval(self, ssh):
        m = self.live(True)
        self.assertEqual(m.decide(m.request("shop"), "shop", "shop.service", True), "cancelled")
        self.assertEqual(ssh.call_count, 2)

    @patch("mirror.ssh", side_effect=["failed", "failed", "", "failed"])
    def test_failed_verification(self, ssh):
        m = self.live(True)
        self.assertEqual(m.decide(m.request("shop"), "shop", "shop.service", True), "unverified")
        ssh.assert_any_call("shop", "systemctl --no-ask-password restart shop.service")

    @patch("mirror.ssh", side_effect=["password=private", OSError(), "123456abcdef\nEND", "65%"])
    def test_output(self, ssh):
        m = self.live()
        self.assertEqual([m.check("shop", k) for k in ("service", "load", "containers", "disk")],
                         ["unavailable", "unavailable", "1", "65%"])
        self.assertNotIn("private", str(m.history()))

    def test_protocol(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def run():
            params = StdioServerParameters(command=sys.executable, args=["mirror.py", "mcp"],
                                           env={"MIRROR_HOME": str(self.root)})
            async with stdio_client(params) as streams, ClientSession(*streams) as client:
                await client.initialize()
                names = {t.name for t in (await client.list_tools()).tools}
                self.assertEqual(names, {"inventory", "diagnose", "request_restart", "timeline", "investigate"})
                result = await client.call_tool("investigate", {"host": "checkout"})
                self.assertFalse(result.isError)
                self.assertIn("failed", str(result))
        asyncio.run(run())
