# SSH AI Mirror MCP

Watch an AI assistant investigate a Linux service, review its proposed restart and check the result. Run the demo without a model, keys or servers.

**Preview · Python 3.12 · OpenSSH · MCP over stdio · Apache 2.0**

## Try the simulated incident

From the repository root, start the dashboard with the Python standard library.

```sh
python mirror.py dashboard
```

Or build the demo-only container.

```sh
docker build -t ssh-mirror . && docker run --rm -p 127.0.0.1:8787:8787 ssh-mirror
```

Open [the local dashboard](http://127.0.0.1:8787). Choose **Scan fleet**. Checkout has failed. Request a restart and deny it once. Request it again and approve. The checkout rack turns green after verification. Drag the activity slider back to inspect earlier observations. To repeat from scratch, use a fresh MIRROR_HOME directory or recreate the container.

## Connect an assistant

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Use absolute paths in your MCP client configuration. The example runs the simulation.

```json
{
  "mcpServers": {
    "ssh-mirror": {
      "command": "/path/to/ssh-aimirror-mcp/.venv/bin/python",
      "args": ["/path/to/ssh-aimirror-mcp/mirror.py", "mcp"]
    }
  }
}
```

Ask the assistant to investigate checkout, compare it with edge, and request a restart if checkout has failed. Keep the dashboard running under the same local account. The dashboard refreshes the event history every 1.5 seconds. It shows observations from tool calls and does not poll servers independently.

| Tool | Output |
|---|---|
| inventory | Host aliases, service units and restart policy |
| investigate | Unit state, root disk usage and one-minute load |
| diagnose | One metric, including optional running Docker count |
| request_restart | A five-minute review ticket for an inactive or failed unit |
| timeline | Latest 200 events with timestamps and ticket IDs |

## Observe a staging host

1. Configure a dedicated restricted OpenSSH alias such as shop-staging. Verify its host key independently and provision known_hosts before use. Use a non-root account with only the required read permissions.
2. Copy hosts.example.json to hosts.json and set the alias and exact systemd service. Leave restart disabled. Keep private configs and credentials outside source control.
3. Append `"--config", "/absolute/path/to/hosts.json"` to the MCP args and restart the client. Run `python mirror.py dashboard --config /absolute/path/to/hosts.json` separately.
4. Ask for inventory first and confirm demo is false. Then investigate the alias. Unavailable means the command failed or returned an unsupported value. It does not indicate a healthy service.

Only Linux hosts with systemd are supported. Docker count is optional. Never grant Docker socket access just for this metric.

## Review a recovery

For a controlled staging trial, enable restart for one alias explicitly and restart both processes. Policy changes select a separate local history. The operator must have narrowly scoped authorization on the remote host to restart that exact unit without prompting. No sudo fallback is attempted.

Read the requested ticket, host and unit in the live timeline. From an independent trusted terminal run one of the following commands, replacing TICKET with the displayed ID.

```sh
python mirror.py deny TICKET shop-staging shop.service --config hosts.json
python mirror.py approve TICKET shop-staging shop.service --config hosts.json
```

The tool consumes each ticket once, checks the unit again, and cancels if it has recovered. A verified restart means systemd reported active. Test application readiness separately. A timeout can leave the remote outcome unknown. Inspect the server before retrying.

## Development

Run `python -m unittest -v` after installing requirements. For the browser smoke test install Playwright and Chromium with `python -m pip install playwright && python -m playwright install chromium`, then run `python browser_smoke.py`.

See [security boundaries](SECURITY.md). Planned work includes authenticated multi-user review, persistent host snapshots, application readiness probes, deployment comparisons, container lifecycle controls and Kubernetes support. Contributions should include tests and synthetic examples only.
