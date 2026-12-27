"""Optional Linux team broker. Run the broker under a dedicated service account."""
import argparse
import copy
import json
import os
from pathlib import Path
import re
import socket
import socketserver
import stat
import struct
import sys

import mirror
import rollback

PASSIVE = {"inventory": 0, "analyze_impact": 1, "timeline": 0, "incidents": 0}
ACTIVE = {"cloud_status": 1, "diagnose": 2, "investigate": 1, "check_rollout": 1, "verify_deployment": 1,
          "verify_rollback": 2}
REQUEST = {"request_restart": 1, "request_container_start": 1, "request_rollback": 1}
DECISIONS = {"service": "requested", "container": "start requested", "rollback": "rollback requested"}
ROLES = {"viewer": PASSIVE, "requester": {**PASSIVE, **ACTIVE, **REQUEST},
         "reviewer": {**PASSIVE, **ACTIVE, "approve": 4, "deny": 4}}
LIMIT = 4096


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field")
        result[key] = value
    return result


def load_roles(path):
    with path.open() as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.geteuid())
                or info.st_mode & 0o022):
            raise PermissionError("Unsafe role file")
        roles = json.load(stream, object_pairs_hook=unique)
    if not isinstance(roles, dict) or not roles or any(
            not re.fullmatch("[1-9][0-9]{0,9}", uid) or int(uid) >= 4294967295
            or uid == "65534" or role not in ROLES for uid, role in roles.items()):
        raise ValueError("Invalid UID or role")
    return roles


def handle(engine, roles, uid, payload):
    if not isinstance(payload, dict) or set(payload) != {"op", "args"}:
        raise ValueError("Invalid message")
    op, args = payload["op"], payload["args"]
    permissions = ROLES.get(roles.get(str(uid)), {})
    if not isinstance(op, str) or op not in permissions:
        raise PermissionError("Operation not permitted")
    if (not isinstance(args, list) or len(args) != permissions[op]
            or any(not isinstance(v, str) or len(v) > 128 for v in args)):
        raise ValueError("Invalid arguments")
    session = copy.copy(engine)
    session.actor_uid = uid
    if op not in ("approve", "deny"):
        return mirror.dispatch(session, op, *args)
    kind, ticket, host, target = args
    with session.connect() as db:
        row = db.execute("""SELECT actor_uid FROM events JOIN event_actor ON event_id=events.id
            WHERE task=? AND ticket=? AND host=? AND result=?""",
                         (DECISIONS.get(kind), ticket, host, target)).fetchone()
    if not row or row[0] == uid or roles.get(str(row[0])) != "requester":
        raise PermissionError("A distinct authorized requester is required")
    approve = op == "approve"
    if kind == "rollback":
        return rollback.Rollback(session, host, mirror.ssh).decide(ticket, target, approve)
    decide = session.decide_start if kind == "container" else session.decide
    return decide(ticket, host, target, approve)


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        creds = self.connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("iII"))
        _, uid, _ = struct.unpack("iII", creds)
        try:
            raw = self.rfile.readline(LIMIT+1)
            if len(raw) > LIMIT or not raw.endswith(b"\n"):
                raise ValueError("Invalid frame")
            body = json.loads(raw, object_pairs_hook=unique)
            roles = load_roles(self.server.policy)
            response = {"result": handle(self.server.engine, roles, uid, body)}
        except PermissionError:
            response = {"error": "Access denied"}
        except (ValueError, TypeError, OSError, RecursionError, KeyError):
            response = {"error": "Invalid request, policy or target state. Check the audit timeline."}
        self.wfile.write(json.dumps(response).encode()+b"\n")


def client(path, op, *args):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(100)
        sock.connect(str(path))
        sock.sendall(json.dumps({"op": op, "args": args}).encode()+b"\n")
        with sock.makefile("rb") as stream:
            result = json.loads(stream.readline())
    if "error" in result:
        raise ValueError(result["error"])
    return result["result"]


def broker(path, policy, engine):
    if not hasattr(socket, "SO_PEERCRED") or not sys.platform.startswith("linux"):
        raise RuntimeError("Linux peer credentials required")
    folder = path.parent.stat()
    if folder.st_uid != os.geteuid() or folder.st_mode & 0o022:
        raise PermissionError("Use a broker-owned socket directory without group or public write access")
    load_roles(policy)
    # Fail on existing paths, including stale sockets. Never unlink someone else's socket.
    with socketserver.UnixStreamServer(str(path), Handler) as server:
        try:
            os.chmod(path, 0o660)
            server.engine, server.policy = engine, policy
            server.serve_forever()
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["broker", "mcp", "timeline", "inventory", "approve", "deny"])
    parser.add_argument("args", nargs="*")
    parser.add_argument("--socket", required=True, type=Path)
    parser.add_argument("--roles", type=Path)
    parser.add_argument("--config", type=Path)
    options = parser.parse_args()
    if options.mode == "broker":
        if not options.roles or os.geteuid() == 0:
            parser.error("Use a non-root broker account and --roles")
        os.umask(0o077)
        broker(options.socket, options.roles, mirror.Mirror(options.config))
    elif options.mode == "mcp":
        mirror.serve(remote=lambda op, *args: client(options.socket, op, *args))
    else:
        try:
            print(json.dumps(client(options.socket, options.mode, *options.args), indent=2))
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
