"""CI-only. Exercise production kubectl arguments on a disposable kind cluster."""
import json
from pathlib import Path
import shlex
import subprocess
import tempfile

from mirror import Mirror
from rollback import Rollback


def run(*args, payload=None):
    return subprocess.check_output(args, text=True, input=payload).strip()


def local(host, cmd):
    assert host == "fixture"
    args = shlex.split(cmd)
    assert args[0] == "kubectl" and "--context=kind-mirror-ci" in args
    return run(*args)


if __name__ == "__main__":
    kube = ["kubectl", "--context=kind-mirror-ci", "--namespace=default"]
    # Kind imports tagged images without populating CRI repoDigests on some versions.
    ctr = ["docker", "exec", "mirror-ci-control-plane", "ctr", "-n", "k8s.io", "images"]
    images = [line.split() for line in run(*ctr, "ls").splitlines()]
    pause = next(row for row in images if "/pause:" in row[0] and row[2].startswith("sha256:"))
    known = pause[0].rsplit(":", 1)[0] + "@" + pause[2]
    if not any(row[0] == known for row in images):
        run(*ctr, "tag", pause[0], known)
    invalid = known.split("@")[0] + "@sha256:" + "f"*64
    # Establish the known-good revision before introducing drift.
    labels = {"app": "fixture"}
    container = dict(name="fixture", image=known, imagePullPolicy="Never")
    spec = dict(apiVersion="apps/v1", kind="Deployment", metadata=dict(name="fixture"),
                spec=dict(replicas=1, selector=dict(matchLabels=labels),
                          template=dict(metadata=dict(labels=labels), spec=dict(containers=[container]))))
    run(*kube, "create", "-f", "-", payload=json.dumps(spec))
    wait = [*kube, "rollout", "status", "deployment/fixture", "--timeout=90s"]
    run(*wait)
    uid = run(*kube, "get", "deployment", "fixture", "-o", "jsonpath={.metadata.uid}")
    run(*kube, "set", "image", "deployment/fixture", "fixture="+invalid)
    run(*kube, "wait", "deployment/fixture", "--for=jsonpath={.status.observedGeneration}=2",
        "--timeout=45s")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        config = root/"hosts.json"
        policy = dict(uid=uid, container="fixture", current=invalid, previous=known)
        target = dict(context="kind-mirror-ci", namespace="default", deployment="fixture")
        config.write_text(json.dumps({"fixture": dict(service="fixture.service",
                                                      kubernetes=target, rollback=policy)}))
        action = Rollback(Mirror(config, root), "fixture", local)
        stale = action.request()
        run(*kube, "annotate", "deployment/fixture", "review=changed")
        assert action.decide(stale["ticket"], stale["resource_version"], True) == "cancelled"
        request = action.request()
        ticket = request["ticket"]
        assert action.decide(ticket, request["resource_version"], True) == "submitted"
        run(*wait)
        assert action.verify(ticket) == "ready"
        print("Verified pinned rollback and stale ticket refusal")
