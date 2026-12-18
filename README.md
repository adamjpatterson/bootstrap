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
The model chooses what to retain, how to revise its procedure, whether to ask the
human, and when to finish. The fixed instructions ask it to develop the graph each
cycle through additions, revisions, connections, consolidation, or removal, including
changes to the process guiding its own development. These choices belong to the
model; the runtime does not impose a particular edit or graph structure.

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

Each entity has a configurable home directory. The default is `.bootstrap/`:

```text
.bootstrap/
├── runtime.toml          Operator configuration
├── instructions.md       Fixed instructions for this entity
├── state/
│   ├── current → revisions/<revision>
│   └── revisions/        Saved graph-and-seed pairs
├── records/              Invocation logs and checkpoints
└── work/                 Default shell workspace
```

Create the home and copy the example configuration into it. Set `model` to your
API model ID and set the environment variable named by `api_key_env` (default
`OPENAI_API_KEY`). Same-user testing uses `--local` and no `worker_user` setting.

```bash
mkdir -p .bootstrap
cp runtime.example.toml .bootstrap/runtime.toml
python -m bootstrap init --local
python -m bootstrap inspect --local
python -m bootstrap run --local
```

`init` imports the starting graph and seed, copies `instructions.md` into the home
if absent, and creates the workspace. `run` also initializes an absent state.
Subsequent runs use saved state and the home's instructions and configuration.
The root graph, seed, and instructions are starting templates; edit the entity's
`instructions.md` to change its fixed instructions for future invocations.

Select another entity with `--home`:

```bash
python -m bootstrap run --local --home .entities/first
```

Set up its `runtime.toml` in the same way. Homes keep separate state, records, and
default workspaces. To work in an existing project, set `workspace` in the entity's
configuration or pass `--workspace`. A relative configured workspace resolves from
the configuration file, so `workspace = ".."` selects the home's parent directory.

Local mode refuses root and provides no user isolation. Use it for controlled tests.
The normal deployment described below runs tools as a separate unprivileged account.

Initial input files can be selected explicitly:

```bash
python -m bootstrap init --local --home .entities/first \
  --instructions instructions.md --seed bootstrap.txt --graph graph.ttl
```

Command-line paths resolve from the directory where you invoke the command, not
from the shell workspace. `--config`, `--instructions`, `--state-dir`, and `--log-dir`
can override the home's defaults. An explicit configuration or instruction file
can remain outside the home when sharing operator settings across entities.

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

The active files are `.bootstrap/state/current/graph.ttl` and
`.bootstrap/state/current/bootstrap.txt`. `current` points to a saved revision directory;
one atomic pointer switch activates both files together. Earlier pairs and revision
metadata remain in `.bootstrap/state/revisions/`. The root `graph.ttl` and `bootstrap.txt`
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
python -m bootstrap run --local --home .bootstrap --resume .bootstrap/records/INVOCATION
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
worker-writable directories. The runtime owns the entity home, `runtime.toml`,
`instructions.md`, and `records/`; the worker owns only `state/` and `work/` (or its
configured workspace). Give the worker traversal access to the home without write
access to it. Precreate the worker-owned directories with the appropriate ownership.
Keep API credentials accessible only to the runtime. The worker must not have sudo, container-management sockets, access
to the credential source, or privilege-bypassing capabilities. Do not install the
production runtime editable from a worker-writable source tree.

For example, after accounts, ownerships, installation, and initial state are configured:

```bash
/opt/bootstrap/venv/bin/python -I -m bootstrap run \
  --home /srv/bootstrap/entity
```

A container can enclose the entire application without becoming an application
dependency. The runtime controls API calls; the model controls its seed and graph.

## Logs and development

Logs default to the selected home's `records/` directory. Select another protected
directory using `--log-dir` or `log_dir` in the config; a configured relative path
resolves from the configuration file.
Each invocation records input snapshots, model outputs and usage, tool calls and
results, revision IDs, and completion or pause reasons. A checkpoint preserves
in-cycle input for diagnosis. Logs can contain sensitive task data; they are not
publication artifacts. No API key is intentionally logged. A runtime-owned lock in the
entity home prevents concurrent invocations of that entity, independently of the
records directory.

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
