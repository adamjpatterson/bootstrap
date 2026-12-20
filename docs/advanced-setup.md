# Advanced setup: separate-user execution

This preliminary Linux guide records the setup used for the first separate-user
trial. The Host runs as root and launches tools under an unprivileged worker
through `runuser`. They share a protected Python installation. No separate worker
service is required.

Use a disposable entity first. This separates Unix identities; it does not sandbox
network access or prevent the worker from reading other files accessible to its
account.

## Install and create the worker

Choose an unused account name and installation paths. Inspect existing accounts
or installations rather than repeating setup over them.

```bash
sudo useradd --system --user-group --create-home \
  --home-dir /var/lib/bootstrap-worker \
  --shell /usr/sbin/nologin bootstrap-worker

sudo /usr/bin/python3 -m venv /opt/bootstrap-graph/venv
sudo /opt/bootstrap-graph/venv/bin/python -m pip install \
  'bootstrap-graph==0.2.0'

sudo install -d -o root -g root -m 755 \
  /srv/bootstrap-graph \
  /srv/bootstrap-graph/boundary-test

sudo install -d -o bootstrap-worker -g bootstrap-worker -m 700 \
  /srv/bootstrap-graph/boundary-test/state \
  /srv/bootstrap-graph/boundary-test/work

sudo install -d -o root -g root -m 700 /var/log/bootstrap-graph
```

The worker needs no password, interactive login, or sudo membership. Keep the
application, interpreter, and dependencies outside worker-writable locations.
See [Separate-user deployment](deployment.md) for the ownership model.

## Configure and initialize

```bash
sudo tee /srv/bootstrap-graph/boundary-test/runtime.toml >/dev/null <<'EOF'
model = "gpt-6.2-sol"
api_key_env = "OPENAI_API_KEY"
reasoning_effort = "medium"
worker_user = "bootstrap-worker"
log_dir = "/var/log/bootstrap-graph/boundary-test"

[limits]
max_cycles = 2
max_calls = 12
max_calls_per_cycle = 6
min_call_interval = 2.0
max_output_tokens = 4096
max_input_bytes = 1000000
human_timeout = 0.0
EOF

sudo chmod 600 /srv/bootstrap-graph/boundary-test/runtime.toml

cd /opt/bootstrap-graph
sudo /opt/bootstrap-graph/venv/bin/python -I -m bootstrap_graph \
  init --home /srv/bootstrap-graph/boundary-test
```

`init` prepares the Operator inputs without creating active state or making API
calls. The first `run` initializes state. Select a model available to your account;
the example records the trial configuration. Limits apply per invocation.
See [Configuration](configuration.md) for details.

## Verify permissions before supplying credentials

Inspect the worker's groups:

```bash
id bootstrap-worker
```

The following check uses a dummy credential and the actual worker launcher.
It does not call the API.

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

## Run a bounded live trial

With `OPENAI_API_KEY` exported in your operator shell:

```bash
sudo --preserve-env=OPENAI_API_KEY \
  /opt/bootstrap-graph/venv/bin/python -I -m bootstrap_graph \
  run --home /srv/bootstrap-graph/boundary-test --verbose
```

Your sudo policy must permit preserving that variable. Do not put the key in
command arguments or worker-readable files. The Host receives it; the worker's
allowlisted environment excludes it. This command makes paid API calls.

The current graph is under the entity's `state/current/`. Records go to the
Host-only log directory. Inspect protected artifacts using sudo rather than
loosening permissions. Tool results remain available within the current cycle.

## Observations and remaining questions

The initial trial below used version 0.1.2 and Markdown instructions. The setup
commands above target graph-form instructions in 0.2.0. A subsequent candidate
run passed its permission checks and completed a two-cycle handoff in eight API
calls. It was a functional smoke test, not a controlled comparison with Markdown.

In one two-cycle run, the model used only `read_state`, `update_state`, and
`finish_cycle`. Cycle one created a structured pending inquiry and revised
`q:Orient` to select it. Cycle two recorded its structural check, removed the
completed pending action, and stopped. Reviewing all three graph snapshots
confirmed those changes and their revision chain. No shell calls appeared in
the displayed tool sequence.

Together with the permission checks, this supports continuation through the
current graph without recovering earlier execution logs. It does not establish
improved reasoning on a difficult task.

Earlier revisions remain readable because the worker owns `state/`, and the
workspace persists across cycles. This deployment therefore does not force every
future continuation to depend exclusively on the current graph. Hiding earlier
revisions requires a further state-access change. Rollback and stricter graph-only
trials remain open design questions.
