import os
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


def dashboard(engine, port):
    # Only the synthetic demo has HTTP actions. Live mode is loopback only.
    class Handler(BaseHTTPRequestHandler):
        def reply(self, body, mime="application/json"):
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            return self.headers.get("Host") in (f"localhost:{port}", f"127.0.0.1:{port}")

        def do_GET(self):
            if not self.allowed():
                return self.send_error(403)
            if self.path == "/state":
                self.reply(json.dumps(dict(demo=engine.demo, hosts=engine.hosts,
                                           events=engine.history())).encode())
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

    HTTPServer(("0.0.0.0" if engine.demo and os.getenv("DEMO_CONTAINER") == "1" else "127.0.0.1", port), Handler).serve_forever()
