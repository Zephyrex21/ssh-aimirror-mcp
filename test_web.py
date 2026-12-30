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
        proc = subprocess.Popen([sys.executable, "mirror.py", "sso-dashboard" if "--sso-policy" in args else "dashboard", "--port", "18787", *args],
                                env=dict(os.environ, MIRROR_HOME=root.name),
                                stderr=subprocess.DEVNULL)
        self.addCleanup(proc.wait, 3)
        self.addCleanup(proc.terminate)
        for _ in range(50):
            if proc.poll() is not None:
                self.fail("Dashboard stopped")
            try:
                self.get("/", headers=getattr(self, "initial_headers", None))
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

    def test_port_in_use_names_port_and_suggests_option(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.start()
        result = subprocess.run(
            [sys.executable, "mirror.py", "dashboard", "--port", "18787"],
            env=dict(os.environ, MIRROR_HOME=root.name),
            capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        output = (result.stdout + result.stderr).strip()
        self.assertNotIn("Traceback", output)
        self.assertEqual(len(output.splitlines()), 1, output)
        self.assertIn("18787", output)
        self.assertIn("--port", output)

    def test_live(self):
        self.start("--config", "hosts.example.json")
        self.assertFalse(json.loads(self.get("/state"))["demo"])
        with self.assertRaises(HTTPError) as err:
            self.post("/scan")
        self.assertEqual(err.exception.code, 403)

    def sso(self):
        from pathlib import Path
        import secrets
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)/"sso.json"
        key = secrets.token_hex(32)
        path.write_text(json.dumps({"proxy_key":key, "subjects":["user-1"]}))
        path.chmod(0o600)
        self.initial_headers = {"X-Mirror-Key":key, "X-Mirror-Subject":"user-1"}
        self.start("--config", "hosts.example.json", "--sso-policy", str(path))
        return path

    def test_sso_rejects_direct_and_spoofed_access(self):
        self.sso()
        for route in ["/", "/state", "/app.js"]:
            for headers in [{}, {"X-Mirror-Subject":"user-1"},
                            {**self.initial_headers, "X-Mirror-Key":"invalid"},
                            {**self.initial_headers, "X-Mirror-Subject":"user-2"}]:
                with self.assertRaises(HTTPError) as exc:
                    self.get(route, headers=headers)
                self.assertEqual(exc.exception.code, 403)
        with self.assertRaises(HTTPError):
            self.get("/scan", "POST", {**self.initial_headers,"X-Demo":"1"})

    def test_sso_revoke(self):
        path = self.sso()
        state = json.loads(self.get("/state", headers=self.initial_headers))
        self.assertFalse(state["demo"])
        self.assertNotIn("restart", str(state["hosts"]))
        path.write_text(path.read_text().replace("user-1","user-2"))
        with self.assertRaises(HTTPError):
            self.get("/state", headers=self.initial_headers)
        path.unlink()
        with self.assertRaises(HTTPError):
            self.get("/state", headers=self.initial_headers)
