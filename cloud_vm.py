"""Fixed read-only CLI probes using the local operator's cloud profiles."""
import re
import subprocess

LABEL = r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}"
FIELDS = {
    "aws": dict(profile=LABEL, region=r"[a-z]{2}(?:-[a-z]+)+-[0-9]+",
                instance=r"i-(?:[a-f0-9]{8}|[a-f0-9]{17})"),
    "azure": dict(subscription=r"[A-Fa-f0-9]{8}(?:-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}",
                  group=LABEL, instance=LABEL),
    "gcp": dict(project=r"[a-z][a-z0-9-]{4,28}[a-z0-9]", zone=r"[a-z]+-[a-z]+[0-9]+-[a-z]",
                instance=r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?"),
}
STATES = {
    "aws": "pending running shutting-down terminated stopping stopped",
    "azure": "starting running stopping stopped deallocating deallocated unknown hibernated",
    "gcp": "provisioning staging running stopping stopped suspending suspended repairing terminated pending",
}


def valid(spec):
    if not isinstance(spec, dict) or not isinstance(spec.get("provider"), str):
        return False
    fields = FIELDS.get(spec["provider"])
    return bool(fields and set(spec) == set(fields) | {"provider"} and all(
        isinstance(spec[k], str) and re.fullmatch(pattern, spec[k])
        for k, pattern in fields.items()))


def status(spec):
    if not valid(spec):
        raise ValueError("No valid cloud target")
    provider = spec["provider"]
    name = spec["instance"]
    if provider == "aws":
        args = ["aws", "ec2", "describe-instances", "--profile", spec["profile"],
                "--region", spec["region"], "--instance-ids", name, "--no-cli-pager",
                "--query", "Reservations[].Instances[].State.Name", "--output", "text"]
    elif provider == "azure":
        args = ["az", "vm", "get-instance-view", "--subscription", spec["subscription"],
                "--resource-group", spec["group"], "--name", name, "--only-show-errors",
                "--query", "instanceView.statuses[?starts_with(code, 'PowerState/')].code",
                "--output", "tsv"]
    else:
        args = ["gcloud", "compute", "instances", "describe", name, "--project", spec["project"],
                "--zone", spec["zone"], "--quiet", "--format=value(status)"]
    try:
        raw = subprocess.check_output(args, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      timeout=12).decode("ascii").strip()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return "unavailable"
    if provider == "azure":
        if not raw.startswith("PowerState/"):
            return "unavailable"
        raw = raw.split("/", 1)[1]
    state = raw.lower()
    return state if state in STATES[provider].split() else "unavailable"
