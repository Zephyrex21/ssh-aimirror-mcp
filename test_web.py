import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError


class WebTests(unittest.TestCase):
    def start(self, *args):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        proc = subprocess.Popen([sys.executable, "mirror.py", "dashboard", "--port", "18787", *args],
                                env=dict(os.environ, MIRROR_HOME=root.name),
                                stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait, 3)
        self.addCleanup(proc.terminate)
        for _ in range(50):
            if proc.poll() is not None:
                self.fail("Dashboard stopped")
            try:
                self.get("/")
                return
            except OSError:
                time.sleep(.05)
        self.fail("Dashboard startup timeout")

    def get(self, path, method="GET", headers=None):
        req = Request("http://127.0.0.1:18787"+path, method=method, headers=headers or {})
        with urlopen(req, timeout=2) as response:
            return response.read()

    def post(self, path):
        return self.get(path, "POST", {"X-Demo": "1"})

    def test_demo(self):
        self.start()
        self.assertIn(b"Scan fleet", self.get("/app.js"))
        with self.assertRaises(HTTPError):
            self.get("/scan", "POST")
        self.post("/scan")
        self.post("/request")
        ticket = json.loads(self.get("/state"))["events"][0]["ticket"]
        self.post("/approve/"+ticket)
        self.assertEqual(json.loads(self.get("/state"))["events"][0]["result"], "active")
        with self.assertRaises(HTTPError):
            self.post("/approve/"+ticket)

    def test_live(self):
        self.start("--config", "hosts.example.json")
        self.assertFalse(json.loads(self.get("/state"))["demo"])
        with self.assertRaises(HTTPError) as err:
            self.post("/scan")
        self.assertEqual(err.exception.code, 403)
