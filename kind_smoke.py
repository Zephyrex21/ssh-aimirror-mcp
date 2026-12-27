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
    images = json.loads(run("docker", "exec", "mirror-ci-control-plane",
                            "crictl", "images", "-o", "json"))["images"]
    known = next(d for image in images for d in (image.get("repoDigests") or [])
                 if "/pause@sha256:" in d)
    invalid = known.split("@")[0] + "@sha256:" + "f"*64
    # Establish the known-good revision before introducing drift.
    spec = json.loads(run(*kube, "create", "deployment", "fixture", "--image="+known,
                          "--dry-run=client", "-o", "json"))
    container = spec["spec"]["template"]["spec"]["containers"][0]
    container.update(name="fixture", imagePullPolicy="Never")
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
