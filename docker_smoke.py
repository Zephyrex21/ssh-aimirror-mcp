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
