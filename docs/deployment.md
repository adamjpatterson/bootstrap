# Separate-user deployment

The [local mode](../README.md#try-it) runs tools as the person starting the command.
Separate-user deployment places model-controlled tools under an unprivileged worker
account while the runtime owns credentials and API-call controls.

The current implementation targets Linux. The runtime runs as root and launches
worker operations through `/usr/bin/runuser`. All model-controlled reads and writes,
including initial graph loading, graph updates, and shell commands, run as the
configured worker. There is no separate worker service or queue.

## Ownership

| Location | Owner | Worker access |
| --- | --- | --- |
| Installed runtime and Python environment | Runtime administrator | Read/execute as needed; no writes |
| Entity home directory | Runtime administrator | Traverse; no writes |
| `runtime.toml`, `bootstrap.md`, `system.ttl`, `initial-graph.ttl` (or legacy `instructions.md`) | Runtime administrator | No writes |
| `records/`, `.runtime.lock`, and `.migration.json` | Runtime administrator | No writes; records should be private |
| `state/` | Worker | Read/write |
| `work/` or configured workspace | Worker | Read/write |
| API credential source | Runtime administrator | No access |

Keep these Operator inputs in a directory the worker cannot modify. A prepared
`initial-graph.ttl` may be private to the Host: the Host passes its text to the
worker for validation and state creation. External `--graph` sources are read by
the worker, never through privileged Host file reads.

Set `worker_user` in the entity's configuration to the unprivileged account.
Precreate its state and workspace directories with worker ownership, and give the
worker traversal access through the parent directories. Keep runtime code and its
interpreter environment outside worker-writable locations; an editable installation
from the worker's source tree would not provide that boundary.

The worker environment is allowlisted rather than inherited from the API process.
Do not grant the worker sudo, container-management access, or capabilities that
bypass the intended user separation. Avoid privileged imports or execution of
worker-controlled code in the runtime itself.

## Start the runtime

Once the accounts, ownerships, configuration, fixed instructions, and starting
Process graph are prepared, start from a trusted directory using the protected interpreter:

```bash
/opt/bootstrap-graph/venv/bin/python -I -m bootstrap_graph run --home /srv/bootstrap-graph/entity
```

`-I` excludes the current directory and `PYTHONPATH` from Python's module discovery.
Supply the API key to the runtime environment. The model receives tools for revising
its graph; runtime configuration and credentials remain operator-controlled.

A container can enclose the whole application to limit access to other host files.
It is an optional deployment boundary, not a runtime dependency.

## Verification

The preliminary [advanced setup guide](advanced-setup.md) provides installation,
account creation, permission checks, and bounded live-run commands.

Before using real credentials, check the account boundary with a dummy secret:
the worker must not be able to read it, alter runtime files, or bypass the model-call
controls. Check the configured worker's actual groups and permissions.

The automated suite exercises local execution and privileged launch construction.
It does not provision accounts or establish that a particular deployment's ownership,
capabilities, and mounts are correct. API integration and live graph revisions have
been exercised separately, as described in the [example](handoff-example.md).

One separate-user deployment has passed the targeted permission checks and
two-cycle trial described in the advanced setup guide. Verify each new deployment
independently.
