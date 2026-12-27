# Preview security boundaries

This is a single-operator tool. Use only with trusted local processes and a trusted SSH configuration. An agent with shell access as the operator could invoke the CLI, edit files or use SSH directly. CLI approval separates the MCP interface from the decision, but cannot isolate users sharing an OS account. Keep mutations disabled in that environment.

Live HTTP is loopback-only and exposes history to local processes. Never proxy it publicly. Only the simulator accepts HTTP actions. Use a private MIRROR_HOME directory. SQLite history contains aliases, units, tickets and observations, grows until archived by the operator and is editable by the owner. It is not tamper-evident. Live readings persist without expiry. Replay uses the latest 200 events and may show missing or stale data.

Protect SSH aliases against edits during pending requests. Tickets bind the alias and unit, not changes to external SSH configuration. Verify host identities independently. Incidents and monitoring results could be misleading if a host is compromised. Remote stdout is limited to 8 KiB per call and validated against metric formats. Remote stderr is discarded. Do not use production credentials for trials.

Report sensitive issues privately to the maintainer. Avoid posting credentials, internal hostnames, screenshots or raw operational logs in public issues.
