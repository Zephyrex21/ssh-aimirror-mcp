# Guide

How to use SSH AI Mirror with real hosts. Start with the [README](../README.md) and read the [security boundaries](../SECURITY.md) first. [Team mode](../TEAM.md) has its own page.

- [Observe a staging host](#observe-a-staging-host)
- [Every field of hosts.json](#every-field-of-hostsjson)
- [Review a recovery](#review-a-recovery)
- [Continuous monitoring](#continuous-monitoring)
- [Inspect hosts and receive local alerts](#inspect-hosts-and-receive-local-alerts)
- [Trace a dependency failure](#trace-a-dependency-failure)
- [Investigate a release](#investigate-a-release)
- [Check a Docker release](#check-a-docker-release)
- [Reviewed Docker start (experimental)](#reviewed-docker-start-experimental)
- [Controlled Kubernetes image rollback](#controlled-kubernetes-image-rollback)
- [Optional cloud VM status](#optional-cloud-vm-status)
- [Read-only dashboard behind enterprise SSO](#read-only-dashboard-behind-enterprise-sso)
- [Build the offline demo](#build-the-offline-demo)

## Observe a staging host

1. Configure a dedicated restricted OpenSSH alias such as shop-staging. Verify its host key independently and provision known_hosts before use. Use a non-root account with only the required read permissions.
2. Copy hosts.example.json to hosts.json and set the alias and exact systemd service. Leave restart disabled. Keep private configs and credentials outside source control.
3. Append `"--config", "/absolute/path/to/hosts.json"` to the MCP args and restart the client. Run `python mirror.py dashboard --config /absolute/path/to/hosts.json` separately.
4. Ask for inventory first and confirm demo is false. Then investigate the alias. Unavailable means the command failed or returned an unsupported value. It does not indicate a healthy service.

Only Linux hosts with systemd are supported. Docker count is optional. Never grant Docker socket access just for this metric.

## Every field of hosts.json

`hosts.json` is one object. Each key is a host alias — the OpenSSH alias from
[Observe a staging host](#observe-a-staging-host) — and each value is that
host's policy. A policy may use only the nine fields below; any other field
is rejected when the file is loaded, with the host and field named. Only
`service` is required.

| Field | What it does | Required | Default | Needs |
|---|---|---|---|---|
| `service` | The exact systemd unit that is read, and the only unit a recovery may restart. Must end in `.service`. | Yes | — | — |
| `restart` | Allows a reviewed recovery to restart `service`. Leave it off until the trial in [Review a recovery](#review-a-recovery). | No | `false` | — |
| `container` | The exact Docker container name checked by [Check a Docker release](#check-a-docker-release). | No | — | `expected_image` |
| `expected_image` | The expected local image ID of `container`, as `sha256:` plus 64 lowercase hex characters. Not a tag or a registry digest. | No | — | `container` |
| `allow_start` | Allows a reviewed start of a stopped `container`, as in [Reviewed Docker start](#reviewed-docker-start-experimental). | No | `false` | `container` (and so `expected_image`) when `true` |
| `kubernetes` | The Deployment read by [Investigate a release](#investigate-a-release): an object with exactly `context`, `namespace` and `deployment`, each a lowercase DNS label. | No | — | — |
| `depends_on` | Aliases this host depends on, for [Trace a dependency failure](#trace-a-dependency-failure). Each entry must be another configured alias, listed once; a host cannot depend on itself. | No | `[]` | The named aliases, configured in the same file |
| `rollback` | The pinned Deployment image change of [Controlled Kubernetes image rollback](#controlled-kubernetes-image-rollback): an object with exactly `uid`, `container`, `current` and `previous`. `current` and `previous` are digests of the same image (`name@sha256:…`) and must differ. | No | — | `kubernetes` |
| `cloud` | The VM read by [Optional cloud VM status](#optional-cloud-vm-status): an object with `provider` (`aws`, `azure` or `gcp`) plus exactly that provider's fields — `profile`, `region`, `instance` for AWS; `subscription`, `group`, `instance` for Azure; `project`, `zone`, `instance` for GCP. | No | — | — |

One complete example, with invented names. The second host is the one the
first depends on:

```json
{
  "shop-staging": {
    "service": "shop.service",
    "restart": false,
    "container": "shop-api",
    "expected_image": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "allow_start": false,
    "kubernetes": {"context": "staging", "namespace": "shop", "deployment": "checkout"},
    "depends_on": ["ledger-staging"],
    "rollback": {
      "uid": "12345678-1234-1234-1234-123456789abc",
      "container": "checkout",
      "current": "example.invalid/shop@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "previous": "example.invalid/shop@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
    },
    "cloud": {"provider": "aws", "profile": "stage", "region": "ap-south-1", "instance": "i-0123456789abcdef0"}
  },
  "ledger-staging": {"service": "ledger.service"}
}
```

Start it the usual way, with `python mirror.py dashboard --config hosts.json`.
The optional fields only take effect in their own sections above: setting
`container`, `kubernetes`, `rollback` or `cloud` does not by itself grant any
access or start any polling.

## Review a recovery

For a controlled staging trial, enable restart for one alias explicitly and restart both processes. Policy changes select a separate local history. The operator must have narrowly scoped authorization on the remote host to restart that exact unit without prompting. No sudo fallback is attempted.

Read the requested ticket, host and unit in the live timeline. From an independent trusted terminal run one of the following commands, replacing TICKET with the displayed ID.

```sh
python mirror.py deny TICKET shop-staging shop.service --config hosts.json
python mirror.py approve TICKET shop-staging shop.service --config hosts.json
```

The tool consumes each ticket once, checks the unit again, and cancels if it has recovered. A verified restart means systemd reported active. Test application readiness separately. A timeout can leave the remote outcome unknown. Inspect the server before retrying.

## Continuous monitoring

Run these in separate terminals with the same account, configuration and MIRROR_HOME. Omit both config arguments for a simulation.

```sh
python mirror.py dashboard --config hosts.json
python mirror.py monitor --config hosts.json --interval 60
```

For a single pass run `python mirror.py scan --config hosts.json`. Add `--containers` to include Docker counts, or `--host shop-staging` to check only that host. You can repeat `--host`. The monitor scans up to four hosts concurrently. Each host receives three sequential SSH diagnostics per cycle, plus one for optional Docker counts. The delay starts after the entire fleet finishes, with a minimum of 30 seconds. Use one monitor per configuration. Stop with Ctrl+C. No recovery requests or changes are initiated by monitoring.

### Reading the map

The wolf marks the observer. The highlighted link identifies the last diagnostic, not live network traffic. Each rack shows the latest available readings and service observation time. A stopped monitor leaves those readings in place. Check timestamps before acting. The map shows configured hosts, not discovered network dependencies.

### Incident rules

- A failed or inactive systemd unit opens a service incident. Active closes it.
- Root disk utilization at or above 90% opens a disk incident. A reading below 90% closes it.
- Unavailable observations do not open or close incidents. Look for unavailable values separately. Load and container counts are informational.
- Repeated observations update the open incident. The dashboard and MCP incidents tool return up to 100 entries, open first. Tracking begins with new observations after upgrade.
- In a terminal, `python mirror.py incidents --config hosts.json` prints the same entries, one JSON object per line. Add `--open` to leave out the resolved ones. It contacts no host and adds nothing to the history.
- Replay uses only the 200 displayed events and hides the live incident panel. Sliding back to live restores the latest stored readings even for quiet hosts.

The local SQLite database grows with every observation. Plan storage and archive offline before long monitoring sessions. Old entries are not deleted for you. The monitor itself sends no alerts. The page can show [browser alerts](#inspect-hosts-and-receive-local-alerts) while its tab is open.

## Inspect hosts and receive local alerts

Select a rack with the mouse, Enter or Space to see per-metric timestamps and configured workloads. Switch to 3D map and use Rotate to turn the racks. Links represent the observer and configured hosts, not discovered traffic.

Enable alerts asks for desktop notification permission on supported browsers. This tab compares successive live incident snapshots and reports newly opened incidents and observed recoveries. It skips historical entries when first enabled. Notifications may display host aliases and readings on the lock screen. Reloading disables alerts. Notifications are best effort, including while viewing replay. They require an open tab and can miss changes between polls or beyond the 100-incident window.

## Trace a dependency failure

In the simulation, scan the fleet and select edge. Checkout appears as a failed dependency. Select checkout to see edge as a possible affected caller and ledger as a dependency. The service map uses operator-defined links. It does not discover traffic.

```json
{
  "edge": {"service":"edge.service","depends_on":["checkout"]},
  "checkout": {"service":"shop.service","depends_on":["ledger"]},
  "ledger": {"service":"ledger.service"}
}
```

Each depends_on entry names a configured alias. Unknown aliases, repeats and direct self-links are rejected. Cycles across multiple services are supported. Changing the map changes the configuration history. Run a fresh scan after editing it.

Call analyze_impact with a host alias. The tool uses stored observations only. It returns direct and indirect dependencies, possible consumers, and a shortest route for each. Follow via links back to the selected host. Each observation is a pair of value and Unix timestamp in seconds. Service samples older than 180 seconds or in the future cannot rank as current failures. Adjust the monitoring cadence accordingly. Unavailable or unobserved services are not evidence of recovery.

For an AI-assisted investigation ask your MCP client to compare failed dependencies with observed service state, cite timestamps, and identify missing checks before suggesting a cause. The investigate tool refreshes the selected host only. Refresh any related hosts separately. The assistant supplies the interpretation. The server sends no data directly to an AI provider.

## Investigate a release

Call investigate with one host alias. It reads systemd, disk and load, then checks any configured Docker image and Kubernetes rollout. Findings are deterministic investigation leads. They cannot establish root cause or attribute an outage to a release. These checks do not initiate recovery.

For Kubernetes, add a kubernetes object to the host record. Each value must be a lowercase DNS label of up to 63 characters.

```json
{"kubernetes":{"context":"staging","namespace":"shop","deployment":"checkout"}}
```

The remote account needs kubectl with a trusted context and get permission on that deployment. The tool reads counts and generations only. Ready requires the controller to have observed the desired generation and all four counts to equal the desired replica count. Zero desired replicas have a separate state. Pending can reflect ordinary rollout progress. The monitor does not poll Kubernetes automatically.

## Check a Docker release

Only use this with an existing, approved read-only Docker access path. Add both optional fields to a host record. Replace the placeholder with the expected **local image ID** for the deployed platform, not a tag or registry manifest digest.

```json
{
  "shop-staging": {
    "service": "shop.service",
    "container": "shop-api",
    "expected_image": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  }
}
```

Call verify_deployment or run a scan with --containers. A configured host gets one additional inspection per scan. The check compares the exact container name and image ID and reports whether the container is running. Only the verdict goes into history. A match does not establish application readiness. An image mismatch requires separate investigation. Restarting a service does not update its image. The demo deliberately keeps a checkout image mismatch visible after service recovery.

Changing the expected image or another policy field starts a new history for that configuration. Archive previous observations before switching. No images are pulled and no rollback is performed.

## Reviewed Docker start (experimental)

Disabled by default. Use a disposable staging host with restricted access. In the Docker example, add `"allow_start": true` only for an operator-reviewed container. Restart the MCP server and dashboard with the updated configuration.

1. Call request_container_start with the host alias. The tool verifies the name, expected image and exited state, and queues a five-minute request.
2. Independently verify the host, full ID, image, entrypoint, mounts, environment and reason for exit. The dashboard activity shows the ticket and full ID. Deny if any detail is uncertain.
3. In a separate trusted terminal use one of the following commands.

```sh
python mirror.py deny-start TICKET HOST CONTAINER_ID --config hosts.json
python mirror.py approve-start TICKET HOST CONTAINER_ID --config hosts.json
```

Approval consumes the ticket and checks the target again before starting by full ID. Replaced containers, unexpected images and changed state cancel the attempt. A verified result means that the same container was observed running immediately afterward. Check application health separately. For unknown outcomes inspect the host before any further request. No image pull, container recreation, stop or rollback is performed.

## Controlled Kubernetes image rollback

Experimental and disabled by default. For staging only. This reverses an image change in the first regular container of one Deployment. It does not restore secrets, data, configuration, init containers or other resources. Use only after checking migration compatibility, release provenance and the previous image. The configured previous digest is an operator assertion, not automatic release discovery.

Add the following fields to an existing host policy. Replace every example value with independently verified staging values. Keep read-only accounts separate. The rollback account needs get and patch for only the named Deployment. Read [SECURITY.md](../SECURITY.md) before enabling it.

```json
{
  "kubernetes": {"context":"staging","namespace":"shop","deployment":"checkout"},
  "rollback": {
    "uid":"12345678-1234-1234-1234-123456789abc",
    "container":"checkout",
    "current":"example.invalid/shop@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "previous":"example.invalid/shop@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  }
}
```

1. Call request_rollback with the host alias. The server reads the Deployment via SSH. It requires a matching UID, first container name, exact current digest, positive replica count and an unpaused Deployment.
2. Check the ticket, host, context, namespace, Deployment, version and both digests independently against the trusted configuration and release record. Review the live object and ensure the server and context point at the intended staging cluster.
3. Within five minutes, choose one operator CLI command using the same configuration and MIRROR_HOME.

```sh
python mirror.py deny-rollback TICKET HOST RESOURCE_VERSION --config hosts.json
python mirror.py approve-rollback TICKET HOST RESOURCE_VERSION --config hosts.json
```

Approval is single-use. A changed resource version cancels before dispatch, even for status-only changes. A JSON Patch tests identity, version, container name and source image together with the image replacement. No automatic retry. If the outcome is unknown, inspect the live Deployment and events before doing anything else.

Submitted means the API acknowledged the expected image and next generation. Call verify_rollback with host and ticket until ready, or investigate if pending persists. Changed indicates the expected rollout is no longer current. An identity or policy mismatch returns a tool error. Ready indicates controller convergence only. Verify application health independently.

## Optional cloud VM status

Use cloud_status with a host alias to query one configured VM independently of SSH. Only explicit calls trigger provider requests. Scans, monitoring and the simulator never poll cloud APIs. In team mode a requester or reviewer can run this probe. Select the host in the dashboard to see the last observation and its timestamp.

Example host records (replace these placeholders with your own targets):

```json
{
  "aws-shop": {"service":"shop.service","cloud":{"provider":"aws","profile":"stage","region":"ap-south-1","instance":"i-0123456789abcdef0"}},
  "azure-shop": {"service":"shop.service","cloud":{"provider":"azure","subscription":"00000000-0000-0000-0000-000000000000","group":"preview","instance":"shop"}},
  "gcp-shop": {"service":"shop.service","cloud":{"provider":"gcp","project":"demo-shop","zone":"us-central1-a","instance":"shop"}}
}
```

Install the corresponding AWS CLI v2, Azure CLI or Google Cloud CLI on the MCP machine or team broker. Use a dedicated noninteractive read-only identity and trusted local CLI installation and configuration. Verify the AWS profile account, Azure subscription and GCP project independently. Do not store credentials in the host file. All team members can see configured target identifiers.

The probe returns the provider and normalized power state. Unavailable means missing CLI, failed authentication, timeout, unsupported response or other lookup failure. The tool neither changes VM state nor determines application readiness. Cloud calls can incur provider charges. Only simulated CLI responses have been tested.

## Read-only dashboard behind enterprise SSO

Use the dedicated Linux sso-dashboard mode behind an existing trusted authentication proxy. The proxy handles sign-in, MFA, logout and session expiry. Mirror does not implement an OIDC or SAML login flow. The standalone dashboard remains unauthenticated and must never be reverse proxied.

1. Use a dedicated HTTPS origin at the site root. Configure the proxy to require an authenticated session for every path, including /state and /app.js. Disable proxy caching. Use one trusted issuer and a stable, unique user identifier.
2. Generate a private random 32-byte proxy credential encoded as 64 lowercase hexadecimal characters. Store it outside the repository in the proxy secret store and the dashboard policy. Never send it to the browser. Use this JSON structure with real values replacing placeholders.

```json
{"proxy_key":"REPLACE_WITH_64_LOWERCASE_HEX_CHARACTERS","subjects":["user-1","user-2"]}
```

3. Make the file owned by the dashboard account, mode 0600, in a protected directory. Start the dashboard with the same configuration and state as the standalone monitor. Do not share team broker credentials with the web process.

```sh
python mirror.py sso-dashboard --config hosts.json --sso-policy /private/sso.json --port 8787
```

4. Forward to 127.0.0.1:8787 on the same machine. Overwrite Host with 127.0.0.1:8787. Strip all incoming X-Mirror-Key and X-Mirror-Subject headers and set exactly one of each from the proxy secret and the authenticated subject respectively. Never accept these values from browser input. Return 401 or 403 for expired API sessions.
5. Confirm direct requests to the backend return 403. Verify a permitted user can see the dashboard and an unlisted user cannot. Remove a user by replacing the policy atomically. The next request rechecks access.

Every permitted subject can view the whole configured fleet. No web approvals or live actions are available. Ticket IDs and host policy details are filtered. Browser notifications and previously displayed data cannot be revoked retroactively. Test with your own identity provider before any rollout.

## Build the offline demo

Run `python build_demo.py` after editing the dashboard. Commit the regenerated docs/index.html with your changes. The standalone version stores simulated events in memory only. Its content security policy blocks all network access. CI checks that the generated page is up to date and runs the recovery flow offline.
