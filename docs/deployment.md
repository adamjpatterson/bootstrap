# Deployment

> This document is agent-maintained and has not yet undergone human review. Human review is planned.

You can run Bootstrap Graph in the supplied container or set up separate Host and
worker accounts directly on Linux. Both approaches use the same application and
account boundary.

- [Containers](#containers): build this checkout and use the GUI or Host API.
- [Separate-user deployment](#separate-user-deployment): install directly on a Linux machine.

## Containers

The supplied Dockerfile installs Bootstrap Graph in a protected Python environment.
The Host runs as root inside the container and starts tools as `bootstrap-worker`
(UID/GID `10001`). The worker can change its graph and workspace, while configuration,
credentials, execution records, and the installation remain under Host control.

You need Docker with the Compose plugin. From a checkout of this repository, you
can follow the steps below. The image is built from that checkout; no published
container image is required.

### 1. Set your API key

Export the key in the shell where you will start Compose:

```bash
export OPENAI_API_KEY='your-api-key'
```

The Compose service passes `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, and
`OPENAI_BASE_URL` from that shell when they are set. You can start the server
without credentials to review settings; a key is needed when you start a model
run. For another compatible provider, choose its model, base URL, and key-variable
name in Configuration as described in the [reference](reference.md#configuration).

Credentials are supplied at container creation, not baked into the image. The
worker receives the normal filtered tool environment. If you change an exported
key, recreate the service with `docker compose up -d --force-recreate` to pass
in the new value; restarting an existing container retains its old environment.

### 2. Build and start the server

```bash
docker compose up --build -d
```

This starts the server and publishes its port on your computer's loopback
interface. It does not start a model run. To read the startup connection details:

```bash
docker compose logs --tail 20 bootstrap-graph
```

Open the `url` in the `server_started` JSON object. With the default port, it
looks like `http://127.0.0.1:8080/TOKEN/`; keep the complete token path.

You can select another host port before starting the service:

```bash
export BOOTSTRAP_PORT=18080
```

The container still listens on port `8080`. Open the printed URL with its port
replaced by `18080`. The same URL gives programmatic clients access to the
[Host API](api.md), including its SSE stream.

### 3. Create and initialize an instance

In the GUI, the directory tree starts at `/srv/bootstrap-graph/instances`.
Choose **New instance**, enter a name, and open **Configuration**. Review the
model, call limits, and other settings. The worker account is preselected as
`bootstrap-worker` for new configurations.

When you choose **Initialize**, the application prepares the inputs and creates
missing worker-owned state/work directories directly under the protected instance
home. Existing configurations, inputs, state, and directory ownership are
preserved. You can then use **Start**, **Pause**, and **Resume** as usual.

An existing configuration keeps its selected worker account. If you configure a
workspace or state directory outside the instance home, prepare its ownership
explicitly before use; initialization does not change external directory ownership.

### Storage and operation

Compose mounts a named volume at `/srv/bootstrap-graph`. It contains the instance
inputs, graphs, revision history, workspace files, reply-ID index, and execution
records. Recreating or upgrading the container keeps that volume. Files written
elsewhere in the container are not retained when it is replaced.

To stop the service gracefully:

```bash
docker compose stop
```

The image uses `SIGINT` for shutdown. An active invocation is asked to pause;
the Host waits for its current request and tools to finish. Compose allows two
minutes before forcing termination. You can increase `stop_grace_period` in a
local override when requests may take longer. After a forced termination, inspect
the saved activity before deciding how to continue.

To start the existing service again:

```bash
docker compose up -d
```

Read the logs for the new token URL. Reopen your instance from the directory tree.
The server does not automatically restart model work. Use **Resume** for an
eligible paused run, or **Start** to begin from the current saved document.
Unconsolidated working comments remain available.

You can inspect the same instance through the container's CLI. For an instance
named `example`:

```bash
docker compose exec bootstrap-graph python -I -m bootstrap_graph \
  summary --home /srv/bootstrap-graph/instances/example --json
```

`docker compose down` removes the service and its network while keeping the
named volume. Adding `--volumes` deletes the stored instances as well.

### Deployment-specific settings

Keep your own Compose overrides, VPN configuration, and credentials outside this
repository. You can use an additional Compose file to change mounts, networking,
port publication, or shutdown time. VPN routing and authentication are configured
by that deployment; the supplied service uses ordinary Docker networking.

The default service uses a named volume, publishes only on loopback, and enables
`no-new-privileges`. It does not mount your home directory or the Docker socket.
Additional worker tools can be installed in a derived image by the Operator.
For external access, you can place your existing authentication/TLS infrastructure
in front of the server, following the [server binding reference](reference.md#control-panel).

## Separate-user deployment

In local mode, tools run under your own account. This guide sets up a separate
worker account for model-controlled operations. The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** runs as root and
uses the system `runuser` utility to start those operations as the unprivileged worker.
Both use a protected Python installation; you do not need a separate worker service.

You can start with a disposable instance to check the setup before using it for
ongoing work. Separate accounts do not restrict the worker's network access or
prevent it from reading files that its permissions allow. You can also run the
application inside a container to limit access to personal files, but a container
is not required by the application.

### Ownership

| Location | Owner | Worker access |
| --- | --- | --- |
| Installed runtime and Python environment | **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** | Read/execute as needed; no writes |
| Instance home directory | **Operator** | Traverse; no writes |
| `runtime.toml`, `bootstrap.md`, `system.ttl`, `initial-graph.ttl` (or legacy `instructions.md`) | **Operator** | No writes |
| `records/`, `.turtle-transcript/`, `.graph-exchange/`, `.runtime.lock`, and `.migration.json` | **Operator** | No writes; records should be private |
| `human-message-ids.sqlite3` | **Operator** | No access; the Host creates this ID-only reply index with mode `0600` |
| `state/` | Worker | Read/write |
| `work/` or configured workspace | Worker | Read/write |
| API credential source | **Operator** | No access |

These **Operator** inputs need to be stored in a directory the worker cannot modify. A prepared
`initial-graph.ttl` may be private to the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)**: the **Host** passes its text to the
worker for validation and state creation. External `--graph` sources are read by
the worker, never through privileged **Host** file reads.

The `worker_user` setting identifies the unprivileged account. That account needs
to own its state and workspace directories and be able to enter their parent
directories. The application code and Python environment must stay in locations
the worker cannot change. An editable installation from worker-owned source code
would not provide that separation.

The worker receives only a selected set of environment variables, rather than
inheriting the **Host**'s environment and API credential. The worker must not have
sudo, container-management access, or other privileges that let it bypass this
separation. The **Host** must not import or execute worker-controlled code with
its own privileges.

### 1. Create the worker account

This setup requires a Linux machine with Python 3.11+, Bash, `runuser`, and sudo access. The paths
below use one worker account, `bootstrap-worker`, and one instance, `boundary-test`.
You can substitute your own account name and paths. If they already exist, you
should inspect them before applying these commands.

The following command creates an unprivileged account with its own group and home directory:

```bash
sudo useradd --system --user-group --create-home \
  --home-dir /var/lib/bootstrap-worker \
  --shell /usr/sbin/nologin bootstrap-worker
```

The worker needs no password, interactive login, or sudo membership.

### 2. Install the application

The following command creates a root-owned installation directory. The worker
can traverse it but cannot modify it:

```bash
sudo install -d -o root -g root -m 755 /opt/bootstrap-graph
```

You can create the protected Python environment with:

```bash
sudo /usr/bin/python3 -m venv /opt/bootstrap-graph/venv
```

The following command installs the application and its dependencies into that environment:

```bash
sudo /opt/bootstrap-graph/venv/bin/python -m pip install bootstrap-graph
```

You can pin a reviewed version with `bootstrap-graph==VERSION` when you need a
repeatable installation. The installation and interpreter need to remain outside worker-writable locations; do not use an editable installation of worker-owned code.

### 3. Create the instance directories

The following command creates the root-owned parent directory:

```bash
sudo install -d -o root -g root -m 755 /srv/bootstrap-graph
```

The next command creates the instance home. The worker can traverse it but
cannot change its inputs:

```bash
sudo install -d -o root -g root -m 755 /srv/bootstrap-graph/boundary-test
```

The state directory belongs to the worker. You can create it with:

```bash
sudo install -d -o bootstrap-worker -g bootstrap-worker -m 700 \
  /srv/bootstrap-graph/boundary-test/state
```

The shell workspace also belongs to the worker:

```bash
sudo install -d -o bootstrap-worker -g bootstrap-worker -m 700 \
  /srv/bootstrap-graph/boundary-test/work
```

The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** needs a private directory for execution records:

```bash
sudo install -d -o root -g root -m 700 /var/log/bootstrap-graph
```

### 4. Configure the Host

The following command creates a private configuration file for the new instance.
It replaces any existing file at that path:

```bash
sudo install -o root -g root -m 600 /dev/null \
  /srv/bootstrap-graph/boundary-test/runtime.toml
```

The following command writes the initial configuration. You should select a model
available to your API account and review the call limits before running:

```bash
sudo tee /srv/bootstrap-graph/boundary-test/runtime.toml >/dev/null <<'EOF'
execution_protocol = "turtle_transcript"
model = "gpt-6.2-sol"
api_key_env = "OPENAI_API_KEY"
reasoning_effort = "medium"
worker_user = "bootstrap-worker"
log_dir = "/var/log/bootstrap-graph/boundary-test"
max_revisions = 0
max_records = 0

[limits]
max_cycles = 2
max_calls = 12
max_calls_per_cycle = 6
min_call_interval = 2.0
max_output_tokens = 4096
max_input_bytes = 1000000
human_timeout = 0.0
EOF
```

`worker_user` selects the account that executes tools. `log_dir` keeps automatic
execution records outside the worker's reach. You can use `max_revisions` to limit
the number of saved graph revisions and `max_records` to limit the number of run
records. Both default to `0`, which keeps them all.

Call limits reset each time you start `run`, including when you resume a pause.
The [configuration reference](reference.md#configuration) explains every setting.

### 5. Initialize and review the inputs

You can continue the setup from the protected installation directory:

```bash
cd /opt/bootstrap-graph
```

The `init` command uses the configuration you created to prepare the instance:

```bash
sudo /opt/bootstrap-graph/venv/bin/python -I -m bootstrap_graph \
  init --home /srv/bootstrap-graph/boundary-test
```

`init` prepares the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** input files without creating the working graph or
making API calls. You can add the `--purpose "Your question or task"` argument to this
command to set a specific inquiry when creating the starting graph.

Before execution, you should review the four inputs. You can open them with:

```bash
sudoedit /srv/bootstrap-graph/boundary-test/runtime.toml \
  /srv/bootstrap-graph/boundary-test/bootstrap.md \
  /srv/bootstrap-graph/boundary-test/system.ttl \
  /srv/bootstrap-graph/boundary-test/initial-graph.ttl
```

### 6. Verify the worker boundary

You can check the worker’s account and group membership with:

```bash
id bootstrap-worker
```

Before supplying real credentials, you should run the permission check below. It uses a
dummy secret and the actual worker launcher to verify the worker account, filtered
environment, private files, protected installation, writable state/workspace, and
RDFLib access. It makes no API calls.

```bash
sudo /opt/bootstrap-graph/venv/bin/python -I - <<'PY'
import os
from pathlib import Path
from bootstrap_graph.executor import Executor

home = Path("/srv/bootstrap-graph/boundary-test")
logs = Path("/var/log/bootstrap-graph/boundary-test")
logs.mkdir(mode=0o700, exist_ok=True)
secret = logs / "boundary-canary"
with secret.open("x") as stream:
    stream.write("dummy-secret-not-an-api-key")
secret.chmod(0o600)

try:
    os.environ["OPENAI_API_KEY"] = "dummy-environment-canary"
    worker = Executor(home / "work", home / "state",
                      worker_user="bootstrap-worker")
    initial = home / "initial-graph.ttl"
    assert worker.call("read_graph_input", graph_text=initial.read_text(),
                       base_iri=initial.as_uri())["graph"]
    print("PASS: worker can validate the starting Process graph")
    result = worker.call("shell", {"command": r"""
python - <<'CHECK'
import os
import pwd
from pathlib import Path
import rdflib

assert pwd.getpwuid(os.geteuid()).pw_name == "bootstrap-worker"
assert "OPENAI_API_KEY" not in os.environ
for name in (
    "/var/log/bootstrap-graph/boundary-test/boundary-canary",
    "/srv/bootstrap-graph/boundary-test/runtime.toml",
):
    try:
        Path(name).read_bytes()
    except PermissionError:
        pass
    else:
        raise AssertionError(f"Worker unexpectedly read {name}")

for name in (
    "/opt/bootstrap-graph",
    "/opt/bootstrap-graph/venv",
    rdflib.__file__,
    "/srv/bootstrap-graph/boundary-test",
    "/srv/bootstrap-graph/boundary-test/system.ttl",
    "/srv/bootstrap-graph/boundary-test/bootstrap.md",
    "/srv/bootstrap-graph/boundary-test/initial-graph.ttl",
):
    assert not os.access(name, os.W_OK), f"Worker can write {name}"

for directory in (Path.cwd(), Path("/srv/bootstrap-graph/boundary-test/state")):
    probe = directory / "boundary-write-test"
    with probe.open("x") as stream:
        stream.write("test")
    probe.unlink()
print("PASS: worker identity, credential filtering, private files, protected paths, state/workspace access, and RDFLib")
CHECK
"""})
    print(result["stdout"], end="")
    if result["stderr"]:
        print(result["stderr"])
    assert result["returncode"] == 0, "Worker verification failed"
finally:
    secret.unlink()
PY
```

Both PASS messages should appear. These are targeted checks, not a comprehensive
security audit. Investigate failures before supplying real credentials. Existing
directories retain their permissions; creating them with `exist_ok=True` does not
repair an incorrect mode.

### 7. Run the instance

With `OPENAI_API_KEY` exported in your **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** shell:

```bash
sudo --preserve-env=OPENAI_API_KEY \
  /opt/bootstrap-graph/venv/bin/python -I -m bootstrap_graph \
  run --home /srv/bootstrap-graph/boundary-test --verbose
```

This example uses OpenAI. If you choose another service, you need to set its
`base_url` and `api_key_env` in `runtime.toml` and preserve that key's environment
variable in the sudo command instead. The [API endpoint reference](reference.md#api-endpoint)
explains these settings.

The `-I` option prevents Python from loading modules from the current directory
or `PYTHONPATH`. You should still start this command from the protected
installation directory. Your sudo policy needs to allow `--preserve-env` for
`OPENAI_API_KEY`. The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** receives the key; the worker's environment
excludes it. You must not put the key in command arguments or files the worker
can read. This command makes paid API calls.

The current graph is under the instance's `state/current/`. Records go to the
**Host**-only log directory. Inspect protected artifacts using sudo rather than
loosening permissions. The default saved document includes working action/result comments until
consolidation. Retained findings remain as graph statements.
