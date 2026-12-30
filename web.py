import errno
import os
import re
import hmac
import stat
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def policy(path):
    with path.open() as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077):
            raise PermissionError("SSO policy must be private and owned by the dashboard account")
        value = json.load(stream)
    if (not isinstance(value, dict) or set(value) != {"proxy_key", "subjects"}
            or not isinstance(value["proxy_key"], str)
            or not re.fullmatch("[a-f0-9]{64}", value["proxy_key"])
            or not isinstance(value["subjects"], list) or not value["subjects"]
            or any(not isinstance(user, str) or not re.fullmatch("[A-Za-z0-9._:@|-]{1,200}", user)
                   for user in value["subjects"])):
        raise ValueError("Invalid SSO policy")
    return value


def authorized(headers, path):
    try:
        config = policy(path)
        keys = headers.get_all("X-Mirror-Key", [])
        users = headers.get_all("X-Mirror-Subject", [])
        return (len(keys) == len(users) == 1
                and hmac.compare_digest(keys[0], config["proxy_key"])
                and users[0] in config["subjects"])
    except (ValueError, OSError, TypeError, RecursionError):
        return False


class PortInUseError(RuntimeError):
    """Raised when the dashboard cannot bind its port."""


def dashboard(engine, port, sso_policy=None):
    if sso_policy is not None:
        if engine.demo:
            raise ValueError("SSO mode requires live configuration")
        policy(sso_policy)
    # Only the synthetic demo has HTTP actions. Live mode is loopback only.
    class Handler(BaseHTTPRequestHandler):
        def reply(self, body, mime="application/json"):
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            hosts = self.headers.get_all("Host", [])
            return (len(hosts) == 1 and hosts[0] in (f"localhost:{port}", f"127.0.0.1:{port}")
                    and (sso_policy is None or authorized(self.headers, sso_policy)))

        def do_GET(self):
            if not self.allowed():
                return self.send_error(403)
            if self.path == "/state":
                snapshot = engine.snapshot()
                if sso_policy is not None:
                    # Limit the viewer to display fields. Keep ticket IDs and policy details private.
                    snapshot["hosts"] = {
                        name: {k: v for k, v in spec.items() if k in ("service", "depends_on")}
                        for name, spec in snapshot["hosts"].items()}
                    for event in snapshot["events"]:
                        if event.get("ticket"):
                            event.update(ticket=None, result="restricted")
                self.reply(json.dumps(snapshot).encode())
            elif self.path in ("/", "/app.js"):
                html = self.path == "/"
                self.reply(Path(__file__).with_name("index.html" if html else "app.js").read_bytes(),
                           "text/html" if html else "text/javascript")
            else:
                self.send_error(404)

        def do_POST(self):
            if not engine.demo or not self.allowed() or self.headers.get("X-Demo") != "1":
                return self.send_error(403)
            try:
                if self.path == "/scan":
                    for host in engine.hosts:
                        for task in ("disk", "load", "containers", "service"):
                            engine.check(host, task)
                        engine.deployment(host)
                elif self.path == "/request":
                    engine.request("checkout")
                elif self.path.startswith(("/approve/", "/deny/")):
                    engine.decide(self.path.split("/")[-1], "checkout", "shop.service",
                                  self.path.startswith("/approve/"))
                else:
                    return self.send_error(404)
            except ValueError as exc:
                return self.send_error(409, str(exc))
            self.reply(b'{}')

    try:
        server = HTTPServer(("0.0.0.0" if engine.demo and os.getenv("DEMO_CONTAINER") == "1" else "127.0.0.1", port), Handler)
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            raise PortInUseError(f"Port {port} is already in use. Choose another port with --port.") from None
        raise
    server.serve_forever()
