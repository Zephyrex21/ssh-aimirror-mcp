# Preview security boundaries

Standalone mode is for a single operator. For the optional Linux broker, see [team mode](TEAM.md). Use only with trusted local processes and a trusted SSH configuration. An agent with shell access as the operator could invoke the CLI, edit files or use SSH directly. CLI approval separates the MCP interface from the decision, but cannot isolate users sharing an OS account. Keep mutations disabled in that environment.

Live HTTP is loopback-only and exposes history to local processes. Never proxy it publicly. Only the simulator accepts HTTP actions. Use a private MIRROR_HOME directory. SQLite history contains aliases, units, tickets and observations, grows until archived by the operator and is editable by the owner. It is not tamper-evident. Live readings persist without expiry. Replay uses the latest 200 events and may show missing or stale data.

Protect SSH aliases against edits during pending requests. Tickets bind the alias and unit, not changes to external SSH configuration. Verify host identities independently. Incidents and monitoring results could be misleading if a host is compromised. Remote stdout is limited to 8 KiB per call and validated against metric formats. Remote stderr is discarded. Do not use production credentials for trials.

Report sensitive issues privately to the maintainer. Avoid posting credentials, internal hostnames, screenshots or raw operational logs in public issues.

Starting an existing container runs its configured entrypoint with its original privileges and mounts. Matching the image ID cannot validate those settings. Only opt in for pre-reviewed workloads with a trusted operator, restricted SSH account and tightly scoped Docker access. Never grant general Docker access to enable this feature. The final state check and start are separate operations. Coordinate with other operators and orchestrators. For Kubernetes, use a trusted kubeconfig and plugins, with read permission limited to the named Deployment.

Kubernetes rollback is an opt-in staging workflow for a trusted local operator. Anyone with the same shell credentials can bypass the CLI. This is not multi-user access control. Restrict kubectl patch permission with resourceNames and enforce workload and image restrictions at admission. Do not grant patch on a cluster that depends on this CLI as its only safeguard. Treat the trusted policy, SSH configuration, kubeconfig and SQLite state as security-sensitive. Only use a verified previous image that remains compatible with current data.
