# Separate-user deployment

Local mode runs tools under the account starting the application. In this Linux
setup, the Host runs as root and uses `/usr/bin/runuser` to launch model-controlled
operations under an unprivileged worker. They share a protected Python installation;
no separate worker service is required.

Use a disposable instance first. User separation does not restrict network access
or other files readable by the worker. A container can enclose the application to
limit access to personal files; it is not an application dependency.

## Ownership

| Location | Owner | Worker access |
| --- | --- | --- |
| Installed runtime and Python environment | Operator | Read/execute as needed; no writes |
| Instance home directory | Operator | Traverse; no writes |
| `runtime.toml`, `bootstrap.md`, `system.ttl`, `initial-graph.ttl` (or legacy `instructions.md`) | Operator | No writes |
| `records/`, `.runtime.lock`, and `.migration.json` | Operator | No writes; records should be private |
| `state/` | Worker | Read/write |
| `work/` or configured workspace | Worker | Read/write |
| API credential source | Operator | No access |

Keep these Operator inputs in a directory the worker cannot modify. A prepared
`initial-graph.ttl` may be private to the Host: the Host passes its text to the
worker for validation and state creation. External `--graph` sources are read by
the worker, never through privileged Host file reads.

Set `worker_user` in the instance's configuration to the unprivileged account.
Precreate its state and workspace directories with worker ownership, and give the
worker traversal access through the parent directories. Keep runtime code and its
interpreter environment outside worker-writable locations; an editable installation
from the worker's source tree would not provide that boundary.

The worker environment is allowlisted rather than inherited from the API process.
Do not grant the worker sudo, container-management access, or capabilities that
bypass the intended user separation. Avoid privileged imports or execution of
worker-controlled code in the Host itself.

## 1. Create the worker account

Use a Linux machine with Python 3.11+, Bash, `runuser`, and sudo access. The paths
below use one worker account, `bootstrap-worker`, and one instance, `boundary-test`.
Choose unused names and paths; inspect existing installations before changing them.

Create an unprivileged account with its own group and home directory:

```bash
sudo useradd --system --user-group --create-home \
  --home-dir /var/lib/bootstrap-worker \
  --shell /usr/sbin/nologin bootstrap-worker
```

The worker needs no password, interactive login, or sudo membership.

## 2. Install the application

Create a root-owned installation directory that the worker can traverse but cannot
modify:

```bash
sudo install -d -o root -g root -m 755 /opt/bootstrap-graph
```

Create a protected Python environment:

```bash
sudo /usr/bin/python3 -m venv /opt/bootstrap-graph/venv
```

Install the application and dependencies into that environment:

```bash
sudo /opt/bootstrap-graph/venv/bin/python -m pip install 'bootstrap-graph==0.2.0'
```

Use the version you intend to deploy. Keep the installation and interpreter outside
worker-writable locations; do not use an editable installation of worker-owned code.

## 3. Create the instance directories

Create the root-owned parent directory:

```bash
sudo install -d -o root -g root -m 755 /srv/bootstrap-graph
```

Create the instance home. The worker can traverse it but cannot change its inputs:

```bash
sudo install -d -o root -g root -m 755 /srv/bootstrap-graph/boundary-test
```

Create the worker-owned state directory:

```bash
sudo install -d -o bootstrap-worker -g bootstrap-worker -m 700 \
  /srv/bootstrap-graph/boundary-test/state
```

Create the worker-owned shell workspace:

```bash
sudo install -d -o bootstrap-worker -g bootstrap-worker -m 700 \
  /srv/bootstrap-graph/boundary-test/work
```

Create a private parent directory for Host records:

```bash
sudo install -d -o root -g root -m 700 /var/log/bootstrap-graph
```

## 4. Configure the Host

Create a private configuration file. Run this only for the new instance; it
replaces any existing file at that path:

```bash
sudo install -o root -g root -m 600 /dev/null \
  /srv/bootstrap-graph/boundary-test/runtime.toml
```

Write the initial configuration. Choose a model available to your API account and
review the call limits before running:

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

`worker_user` selects the account for tool execution. `log_dir` keeps automatic
records outside the worker's reach. `max_revisions` limits saved graph snapshots;
`max_records` limits invocation records. Both default to `0`, keeping all archives.
Call limits apply per invocation. See the
[configuration reference](reference.md#configuration) for every setting.

## 5. Initialize and review the inputs

Switch to the protected installation directory:

```bash
cd /opt/bootstrap-graph
```

Initialize the instance using the configuration you created:

```bash
sudo /opt/bootstrap-graph/venv/bin/python -I -m bootstrap_graph \
  init --home /srv/bootstrap-graph/boundary-test
```

`init` prepares the Operator inputs without creating active state or making API
calls. To set a specific inquiry, add `--purpose "Your question or task"` to this
command when creating the starting graph.

Review the four inputs before execution:

```bash
sudoedit /srv/bootstrap-graph/boundary-test/runtime.toml \
  /srv/bootstrap-graph/boundary-test/bootstrap.md \
  /srv/bootstrap-graph/boundary-test/system.ttl \
  /srv/bootstrap-graph/boundary-test/initial-graph.ttl
```

## 6. Verify the worker boundary

Inspect the worker's groups:

```bash
id bootstrap-worker
```

Run the permission check below before supplying real credentials. It uses a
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

With `OPENAI_API_KEY` exported in your operator shell:

```bash
sudo --preserve-env=OPENAI_API_KEY \
  /opt/bootstrap-graph/venv/bin/python -I -m bootstrap_graph \
  run --home /srv/bootstrap-graph/boundary-test --verbose
```

`-I` excludes the current directory and `PYTHONPATH` from Python module discovery.
Start from the protected installation directory. Your sudo policy must permit
preserving the credential variable. Do not put the key in
command arguments or worker-readable files. The Host receives it; the worker's
allowlisted environment excludes it. This command makes paid API calls.

The current graph is under the instance's `state/current/`. Records go to the
Host-only log directory. Inspect protected artifacts using sudo rather than
loosening permissions. Tool results remain available within the current cycle.
