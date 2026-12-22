# Separate-user deployment

In local mode, tools run under your own account. This guide sets up a separate
worker account for model-controlled operations. The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** runs as root and
uses `/usr/bin/runuser` to start those operations as the unprivileged worker.
Both use a protected Python installation; you do not need a separate worker service.

You can start with a disposable instance to check the setup before using it for
ongoing work. Separate accounts do not restrict the worker's network access or
prevent it from reading files that its permissions allow. You can also run the
application inside a container to limit access to personal files, but a container
is not required by the application.

## Ownership

| Location | Owner | Worker access |
| --- | --- | --- |
| Installed runtime and Python environment | **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** | Read/execute as needed; no writes |
| Instance home directory | **Operator** | Traverse; no writes |
| `runtime.toml`, `bootstrap.md`, `system.ttl`, `initial-graph.ttl` (or legacy `instructions.md`) | **Operator** | No writes |
| `records/`, `.runtime.lock`, and `.migration.json` | **Operator** | No writes; records should be private |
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

## 1. Create the worker account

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

## 2. Install the application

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
sudo /opt/bootstrap-graph/venv/bin/python -m pip install 'bootstrap-graph==0.2.0'
```

You can replace the version number with the version you intend to deploy. The
installation and interpreter need to remain outside worker-writable locations; do not use an editable installation of worker-owned code.

## 3. Create the instance directories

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

## 4. Configure the Host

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

## 5. Initialize and review the inputs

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

## 6. Verify the worker boundary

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

## 7. Run the instance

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
loosening permissions. Tool results remain available within the current cycle.
