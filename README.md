# Bootstrap

A Python runtime for a process that an LLM can revise while carrying it out.
The process and retained knowledge live in an RDF graph, serialized as Turtle.
A mutable seed identifies where to enter the graph. Each completed cycle starts
fresh context from the latest saved seed and graph.

## How it works

1. The runtime supplies fixed instructions and tool definitions, followed by the
   current seed and graph.
2. The model interprets the graph and uses tools. One cycle may contain many model
   calls and tool calls.
3. The model can save graph and seed changes together as atomic revisions.
4. When the model calls `finish_cycle`, the runtime either stops or starts a fresh
   cycle, subject to the operator's limits.

Only the saved seed and graph carry information into a fresh cycle. The runtime
keeps an execution log, but does not automatically feed it back to the model.
The model chooses whether to retain a tool result, revise its procedure, ask the
human, continue working, or finish. There is no required graph update per cycle.

The initial graph is deliberately small:

```mermaid
flowchart TD
    Bootstrap --> Orient
    Orient --> Act
    Act --> Preserve
    Preserve --> Act
    Preserve --> Finish
    Finish -->|Fresh context if continuing| Bootstrap
```

`Orient` chooses a contribution. `Act` performs it. `Preserve` retains consequential
information and may revise the process. `Finish` requests a fresh cycle or stops.
The model can replace this entire graph and the seed, including the entry node.
The runtime requires valid nonempty Turtle and a nonempty seed, not this ontology
or path. This is an experimental architecture; its practical value is under study.

## Install

Python 3.11+ on Linux. In your selected conda environment or virtual environment:

```bash
python -m pip install -e .
```

The package uses Hatchling. The runtime dependencies are OpenAI's Python SDK and
RDFLib. Credentials and a model ID are supplied by the operator.

## Controlled local run

Copy `runtime.example.toml` to ignored `runtime.toml`, set `model` to your API model
ID, and remove `worker_user` for same-user testing. Set the API key in the environment
variable named by `api_key_env` (default `OPENAI_API_KEY`).

```bash
python -m bootstrap init --local --workspace .
python -m bootstrap inspect --local --workspace .
python -m bootstrap run --local --workspace . --config runtime.toml
```

Local mode refuses root and provides no user isolation. Use it for controlled tests.
The normal deployment described below runs tools as a separate unprivileged account.

Paths to initial inputs can be selected explicitly:

```bash
python -m bootstrap run --local --config runtime.toml \
  --instructions instructions.txt --seed bootstrap.txt --graph graph.ttl
```

Initial graph, seed, and instruction paths resolve from `--workspace`. Once the state
is initialized, later invocations load the saved revision rather than reimporting the
initial files. Use a new `--state-dir` for an independent experiment. `inspect` prints
the active revision. `run` initializes an absent state directory automatically.

## Tools

| Tool | Effect |
| --- | --- |
| `read_state` | Read the saved graph, seed, and revision |
| `update_state` | Save additions/removals or a replacement graph, and optionally a new seed |
| `shell` | Run Bash under the worker identity with captured output and a timeout |
| `ask_human` | Ask in the terminal; edit your answer and press Enter |
| `finish_cycle` | Bootstrap the next cycle from saved state, or stop |

Graph patches contain Turtle triples with their own prefixes. Removals must match
existing triples; blank-node edits use a complete graph replacement. Updates name
the expected revision so stale edits fail without overwriting newer work. Atomic
updates pair the seed and graph. Existing revisions remain in the state directory.

The active files are `.bootstrap/current/graph.ttl` and
`.bootstrap/current/bootstrap.txt`. `current` points to a saved revision directory;
one atomic pointer switch activates both files together. Earlier pairs and revision
metadata remain in `.bootstrap/revisions/`. The root `graph.ttl` and `bootstrap.txt`
are initial inputs. Use `update_state` to change active state while preserving its
revision history. Relative RDF links resolve from the original graph location,
recorded through a Turtle base declaration.

Shell tools can run Python and browser automation installed for the worker. A
persistent Playwright tool is not included in this first implementation.

## Operator controls

`runtime.example.toml` documents the model, worker identity, and limits:

- Maximum cycles per invocation, total model calls, and model calls per cycle.
- Minimum interval between the start of every API call, including calls within a cycle.
- Maximum output tokens per call and serialized input bytes per request.
- Shell timeout, output capture limit, and human inactivity timeout.

The SDK does not automatically retry failed API requests. Limits reset when the
operator starts a new invocation. These bounds control usage, not an exact dollar
budget; cost also depends on the selected model, input size, and provider billing.

A cycle limit stops after a completed cycle. A call limit, incomplete API response,
API error, oversized input, or response without `finish_cycle` pauses execution and
preserves the transcript in logs. Continue a paused cycle explicitly:

```bash
python -m bootstrap run --local --config runtime.toml --resume /path/to/records-directory
```

Resume preserves the original instructions, conversation, and completed tool results;
it does not rerun those tools. It requires the same model, execution identity, and
saved graph/seed revision. A new invocation grants a fresh bounded call allowance
from the current configuration. The resumed cycle counts as its first cycle; after
completion, subsequent cycles use fresh context as usual. New logs link to the
original records. Unfinished tool calls and interrupted or incomplete responses
require inspection rather than automatic replay.

Without `--resume`, a run starts from saved graph state. Exit status is 0 for a
completed run, 2 for a pause, 1 for configuration errors, and 130 for interruption.

Human prompts wait for your answer and submit it when you press Enter. Standard
terminal editing is available; Ctrl-D on an empty line skips the question. `human_timeout = 0` is the
default. Set a positive number of seconds to enable an inactivity timeout, which
stops once typing begins. Prompts return `answered`, `timeout`, or `unavailable`.
Noninteractive runs return unavailable instead of waiting. Human input persists
across fresh cycles only if the model saves it in the graph.

## Separate-user deployment

Run the runtime as root and set `worker_user` to a fixed unprivileged Linux account.
It launches each worker tool with `runuser`; there is no worker service or queue.
All model-controlled reads and writes, including initial input reads and graph edits,
run under that identity. The worker environment excludes the runtime's credentials.

Install the package and its Python environment in a root-owned location outside
worker-writable directories. Keep the fixed instruction file, runtime configuration,
credential source, and logs there too. The working directory and mutable state belong
to the worker. The worker must not have sudo, container-management sockets, access
to the credential source, or privilege-bypassing capabilities. Do not install the
production runtime editable from a worker-writable source tree.

For example, after those accounts, ownerships, and installation are configured:

```bash
/opt/bootstrap/venv/bin/python -I -m bootstrap run \
  --workspace /srv/bootstrap/work \
  --config /etc/bootstrap/runtime.toml \
  --instructions /etc/bootstrap/instructions.txt
```

A container can enclose the entire application without becoming an application
dependency. The runtime controls API calls; the model controls its seed and graph.

## Logs and development

Runtime logs default to `~/.local/state/graph-bootstrap/`, outside the workspace.
Select another protected directory using `--log-dir` or `log_dir` in the config.
Each invocation records input snapshots, model outputs and usage, tool calls and
results, revision IDs, and completion or pause reasons. A checkpoint preserves
in-cycle input for diagnosis. Logs can contain sensitive task data; they are not
publication artifacts. No API key is intentionally logged. Use the same log directory
for runtimes sharing state so the runtime lock prevents concurrent execution.

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s tests -v
python -m hatchling build
```

Tests verify state changes, fresh context, revision conflicts, failed writes, tool
execution, environment filtering, and call limits. Scripted model tests establish
runtime behavior; live tests observe what the model chooses. See [MAINTENANCE.md](MAINTENANCE.md)
for development details. The earlier conversational prototype is preserved in Git.

## License

[MIT](LICENSE).
