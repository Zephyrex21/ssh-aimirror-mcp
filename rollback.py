"""Operator-approved image rollback for one pinned Kubernetes Deployment."""
import json
import re
import secrets
import sqlite3
import time

DIGEST = r"[a-z0-9][a-z0-9._/-]{0,220}@sha256:[a-f0-9]{64}"
UID = r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}"
FIELDS = ("metadata.uid", "metadata.resourceVersion", "metadata.generation",
          "spec.template.spec.containers[0].name", "spec.template.spec.containers[0].image",
          "spec.paused", "spec.replicas", "status.observedGeneration", "status.updatedReplicas",
          "status.availableReplicas", "status.readyReplicas", "status.replicas")


def valid(policy):
    return (isinstance(policy, dict) and set(policy) == {"uid", "container", "current", "previous"}
            and all(isinstance(v, str) for v in policy.values())
            and re.fullmatch(UID, policy["uid"])
            and re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", policy["container"])
            and all(re.fullmatch(DIGEST, policy[k]) for k in ("current", "previous"))
            and policy["current"] != policy["previous"]
            and policy["current"].split("@")[0] == policy["previous"].split("@")[0])


class Rollback:
    def __init__(self, engine, host, transport):
        spec = engine.hosts.get(host, {})
        if engine.demo or "rollback" not in spec:
            raise ValueError("Rollback disabled")
        self.engine, self.host, self.transport = engine, host, transport
        self.policy = spec["rollback"]
        target = spec["kubernetes"]
        self.prefix = (f"kubectl --request-timeout=7s --context={target['context']} "
                       f"--namespace={target['namespace']} ")
        self.resource = "deployment " + target["deployment"]
        self.output = " -o jsonpath='" + "|".join("{."+k+"}" for k in FIELDS) + "'"

    def observe(self, patch=None):
        if patch is None:
            cmd = "get " + self.resource
        else:
            payload = json.dumps(patch, separators=(",", ":"))
            cmd = "patch " + self.resource + " --type=json -p '" + payload + "'"
        parts = self.transport(self.host, self.prefix + cmd + self.output).split("|")
        p = self.policy
        if (len(parts) != len(FIELDS) or parts[0] != p["uid"] or parts[3] != p["container"]
                or parts[4] not in (p["current"], p["previous"]) or parts[5] not in ("", "false")
                or not re.fullmatch("[0-9]{1,32}", parts[1])
                or any(not re.fullmatch("[0-9]{0,18}", v) for v in parts[2:3]+parts[6:])
                or not int(parts[2] or 0) or not int(parts[6] or 0)):
            raise ValueError("Deployment identity, image, scale or state outside policy")
        return parts

    def request(self):
        self.engine.record(self.host, "checking", "rollback eligibility")
        state = self.observe()
        if state[4] != self.policy["current"]:
            raise ValueError("Already on previous image")
        ticket = secrets.token_hex(12)
        self.engine.record(self.host, "rollback requested", state[1], ticket)
        return dict(ticket=ticket, host=self.host, resource_version=state[1],
                    deployment=self.engine.hosts[self.host]["kubernetes"], **self.policy)

    def decide(self, ticket, version, approve):
        with self.engine.connect() as db:
            row = db.execute("SELECT at,host,result FROM events WHERE task='rollback requested' "
                             "AND ticket=?", (ticket,)).fetchone()
        if not row or row[1:] != (self.host, version) or not 0 <= time.time()-row[0] < 300:
            raise ValueError("Invalid or expired rollback ticket")
        try:
            self.engine.record(self.host, "approved" if approve else "denied", version, ticket)
        except sqlite3.IntegrityError:
            raise ValueError("Already decided") from None
        if not approve:
            return "denied"
        outcome = "cancelled"
        p = self.policy
        try:
            state = self.observe()
            if state[1] == version and state[4] == p["current"]:
                base = "/spec/template/spec/containers/0/"
                tests = [("/metadata/uid", p["uid"]), ("/metadata/resourceVersion", version),
                         (base+"name", p["container"]), (base+"image", p["current"])]
                patch = [dict(op="test", path=k, value=v) for k, v in tests]
                patch.append(dict(op="replace", path=base+"image", value=p["previous"]))
                self.engine.record(self.host, "rollback dispatch", p["previous"], ticket)
                outcome = "unknown"
                updated = self.observe(patch)
                if updated[4] == p["previous"] and int(updated[2]) == int(state[2])+1:
                    outcome = "submitted"
                    self.engine.record(self.host, "rollback generation", updated[2], ticket)
        except (OSError, ValueError):
            # After dispatch, a timeout cannot tell us whether the API applied the patch.
            pass
        self.engine.record(self.host, "rollback "+outcome, version, ticket)
        return outcome

    def verify(self, ticket):
        with self.engine.connect() as db:
            row = db.execute("SELECT result FROM events WHERE task='rollback generation' "
                             "AND host=? AND ticket=?", (self.host, ticket)).fetchone()
        if not row:
            raise ValueError("No acknowledged rollback for this ticket")
        state = self.observe()
        result = "changed"
        if state[2] == row[0] and state[4] == self.policy["previous"]:
            result = "ready" if state[7] == row[0] and all(
                n == state[6] for n in state[8:]) else "pending"
        self.engine.record(self.host, "rollback verification", result, ticket)
        return result
