"""CI only. Exercise real Linux UID boundaries with a synthetic fleet."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        root.chmod(0o750)
        for name in ("mirror.py", "rollback.py", "team.py", "cloud_vm.py"):
            shutil.copyfile(name, root/name)
            (root/name).chmod(0o640)
        policy = root/"roles.json"
        policy.write_text(json.dumps({"43001": "viewer", "43002": "requester", "43003": "reviewer"}))
        policy.chmod(0o600)
        sock = root/"team.sock"
        cmd = ["/usr/bin/python3", "-I", "-c",
               "import sys,runpy;sys.path.insert(0,'.');runpy.run_path('team.py',run_name='__main__')"]
        broker = subprocess.Popen(cmd+["broker", "--roles", str(policy), "--socket", str(sock)],
                                  cwd=tmp, env=dict(os.environ, MIRROR_HOME=str(root/"private")))
        try:
            for _ in range(100):
                if sock.exists():
                    break
                time.sleep(.05)
            assert sock.exists()

            def call(uid, *args, denied=False):
                command = ["sudo", "-n", "setpriv", "--reuid", str(uid), "--regid", str(os.getgid()),
                           "--clear-groups", "--no-new-privs", *cmd, *args, "--socket", str(sock)]
                response = subprocess.run(command, cwd=tmp, text=True, capture_output=True, timeout=10)
                if denied:
                    assert response.returncode and "Access denied" in response.stderr, response.stderr
                else:
                    assert response.returncode == 0, response.stderr
                    return json.loads(response.stdout)

            assert call(43001, "inventory")["demo"]
            call(43004, "inventory", denied=True)
            # A synthetic requester submits over the same socket API used by MCP.
            request = ["sudo", "-n", "setpriv", "--reuid", "43002", "--regid", str(os.getgid()),
                       "--clear-groups", "--no-new-privs", "/usr/bin/python3", "-I", "-c",
                       "import sys;sys.path.insert(0,'.');import team;"
                       "print(team.client('team.sock','request_restart','checkout'))"]
            ticket = subprocess.check_output(request, cwd=tmp, text=True).strip()
            args = ("approve", "service", ticket, "checkout", "shop.service")
            call(43002, *args, denied=True)
            assert call(43003, *args) == "verified"
            events = call(43001, "timeline")
            assert {(e["task"], e["actor_uid"]) for e in events if e["ticket"] == ticket} >= {
                ("requested", 43002), ("approved", 43003)}
            print("Verified separate requester, reviewer and viewer UIDs")
        finally:
            broker.terminate()
            broker.wait(timeout=5)
