"""Run in CI against the isolated dashboard container built by the workflow."""
import json
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch

from mirror import Mirror


def local_inspect(host, command):
    assert host == "fixture"
    assert command == "docker container inspect --format '{{.Name}} {{.Image}} {{.State.Status}}' mirror-ci"
    import shlex
    return subprocess.check_output(shlex.split(command), text=True).strip()


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    path = root / "hosts.json"
    image = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}",
                                     "mirror-demo"], text=True).strip()
    path.write_text(json.dumps({"fixture": dict(service="fixture.service", container="mirror-ci",
                                                 expected_image=image)}))
    with patch("mirror.ssh", local_inspect):
        result = Mirror(path, root).deployment("fixture")
        assert result["status"] == "match", result


def fixture_ssh(host, command):
    import shlex
    assert host == "fixture"
    args = shlex.split(command)
    if args[:3] == ["docker", "container", "start"]:
        assert args[3:] == [container_id]
    else:
        assert args[:3] == ["docker", "container", "inspect"] and args[-1] == "mirror-recovery"
    return subprocess.check_output(args, text=True).strip()


# Use a disposable local container to exercise the reviewed start path.
container_id = subprocess.check_output(
    ["docker", "run", "-d", "--name", "mirror-recovery", "mirror-demo"], text=True).strip()
try:
    subprocess.run(["docker", "stop", "-t", "1", container_id], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root / "policy.json"
        path.write_text(json.dumps({"fixture": dict(service="fixture.service",
                        container="mirror-recovery", expected_image=image, allow_start=True)}))
        engine = Mirror(path, root)
        with patch("mirror.ssh", fixture_ssh):
            request = engine.request_start("fixture")
            assert request["container_id"] == container_id
            assert engine.decide_start(request["ticket"], "fixture", container_id, True) == "verified"
finally:
    subprocess.run(["docker", "rm", "-f", container_id], check=True)
