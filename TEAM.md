# Linux team mode

Team mode gives separate Linux accounts access to the same fleet through a local Unix socket. It is optional and experimental. Start with the simulator. The broker reads the connecting process's UID using Linux SO_PEERCRED. It never accepts an identity or role from the client.

| Capability | Viewer | Requester | Reviewer |
|---|---|---|---|
| Inventory, timeline, incidents and stored impact evidence | Yes | Yes | Yes |
| Run diagnostics and verification | No | Yes | Yes |
| Submit restart, container start or rollback requests | No | Yes | No |
| Approve or deny another user's request through the CLI | No | No | Yes |

The MCP tool list is shared. The broker checks every call and rejects unauthorized operations. No approval tool is available through MCP. All members can read the entire fleet inventory and history. Use separate brokers for separate trust domains.

## Prepare a staging broker

1. Use a dedicated unprivileged Linux service account. It alone owns the SSH configuration, trusted application code, private state and host policy. Do not give clients shell access as this account. Use a separate private MIRROR_HOME directory with mode 0700. Do not share the state with the standalone CLI or dashboard.
2. Use distinct, stable local UIDs for human reviewers, viewers and requesting agents. Do not run agents under the reviewer identity. Map each UID to exactly one role in a service-owned or root-owned JSON file outside the repository. Protect this file and parent directories against client writes. Example IDs must be replaced.
3. Use a directory such as /run/ssh-mirror owned by the broker account and a client group, mode 2750. Group inheritance lets members reach the broker's 0660 socket. Only the broker should be able to create or replace files there. Give clients a separate trusted read-only installation of the code.

```json
{"11001":"viewer","11002":"requester","11003":"reviewer"}
```

Run the simulator under the broker account.

```sh
python team.py broker --roles /etc/ssh-mirror/roles.json --socket /run/ssh-mirror/team.sock
```

For staging, append `--config /etc/ssh-mirror/hosts.json` to the broker command only. Missing configuration starts the simulator. Verify the inventory and demo flag before each trial. Roles are reloaded on every call. Replace the policy atomically. Removing a role blocks subsequent calls but cannot recall an operation already dispatched. Do not reuse UIDs. Stop the broker before removing a confirmed stale socket.

## Connect and review

Configure the MCP client's command as the absolute path to the Python interpreter with MCP installed. Use the following arguments under the requester or viewer UID.

```json
["/opt/ssh-mirror/team.py","mcp","--socket","/run/ssh-mirror/team.sock"]
```

Ask the requester to submit a restart for checkout in the simulator. Under a separate reviewer UID, inspect inventory and timeline, compare the requesting actor_uid, host, target, ticket and policy with the intended change, then approve or deny.

```sh
python team.py inventory --socket /run/ssh-mirror/team.sock
python team.py timeline --socket /run/ssh-mirror/team.sock
python team.py approve service TICKET checkout shop.service --socket /run/ssh-mirror/team.sock
```

Replace approve with deny to reject. The four decision arguments are action type, ticket, host and target. For container use the full container ID. For rollback use the Kubernetes resource version. Verify the trusted image policy independently. Decisions retain the five-minute deadline and target checks from the standalone workflow. Tickets without a recorded team requester are ineligible. A reviewer cannot approve a request from the same UID even after a role change. The requester must still be authorized.

## Boundaries

Only local Linux clients are supported. Do not forward the socket or expose the unauthenticated dashboard. UID authentication trusts the host, the broker, the socket path and the separation of OS accounts. A shared login cannot identify individual people. The broker processes one call at a time. Slow diagnostics may delay reviews. Recheck the audit history after any client timeout. Event rows identify their actor, but the database is mutable by its owner and is not a full access log. An administrator or the broker account can bypass these controls. This preview does not implement SSO, per-host permissions or remote web login.
