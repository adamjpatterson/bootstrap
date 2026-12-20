# Using Bootstrap Graph

Run these commands with Bootstrap Graph installed and its Python environment activated.
The [README](../README.md#try-it) covers installation and a first run.

## Choose an inquiry

The starting graph asks the model to investigate how its graph can support
continued inquiry. It chooses a concrete question and may ask you for input.

To review the inputs and choose a purpose before creating state:

```bash
bootstrap-graph init --local --home .entities/inquiry-01
```

Edit `q:Purpose` in that home's `initial-graph.ttl`, then run:

```bash
bootstrap-graph run --local --home .entities/inquiry-01
```

The purpose becomes part of the model's mutable Process graph. Alternatively,
pass an external starting graph with `--graph` when creating a new entity; that
source must be readable by the worker.

The starting process is:

<img src="diagrams/workflow-reflect-split-720x840.svg" alt="Starting graph workflow" width="360" height="420">

The dashed arrow shows the Host starting another cycle when continuation is
requested and limits permit. It is not a `q:next` relationship in the graph.

`q:Orient` chooses work. `q:Act` takes one tool action, then `q:Reflect` calls
`reflect` with a self-authored prompt about its result. The Host acknowledges the
call and inserts the prompt under the chosen allowed message role (by default,
`user`). The next model response chooses another action or proceeds to
`q:Preserve`. The originating call stays in context so the model can see that
it authored the prompt.
Preservation saves consequential findings and process revisions, checks update
results, and resolves failed or conflicting writes. It can return to `q:Act`
for further work or proceed to `q:Finish`, which calls `finish_cycle`. A successful save does not require another revision simply to
record the save. The graph guides reflection-tool use; the Host does not require
the model to use it.
The model can change these operations, their relationships, and the entry-point
target. Existing entities keep their saved procedures; this starting workflow
applies when initializing from the revised template.

## Host execution cycle

The Host processes tool calls within a cycle and starts fresh context when the
model requests continuation and limits permit.

![Execution cycle](diagrams/runtime-graph-entry-780x800.svg)

The dashed arrow represents a new cycle using the saved graph. The preceding conversation and tool results are not included.

## Create another entity

Each home keeps independent state, instructions, configuration, records, and a
default workspace:

```bash
bootstrap-graph run --local --home .entities/inquiry-01
```

Review the [default configuration](../src/bootstrap_graph/templates/runtime.example.toml) before the first run. If the home has no
`runtime.toml`, `run` uses the local configuration template if present, otherwise
the bundled default, initializes missing state and instructions, and starts immediately. Existing files are
preserved. An explicit `--config` is used directly and is not copied; a missing
explicit configuration is an error. Resume requires an existing configuration.

After creation, edit the entity's `runtime.toml` to change its settings.
`init` creates the Operator inputs without active state or API calls. `run`
initializes missing Process state from those inputs and starts execution.
The example configuration omits `worker_user` for local testing. The API key is read from the environment variable
named by `api_key_env`, normally `OPENAI_API_KEY`.

The Host has no container dependency. It currently uses OpenAI's Responses API,
RDFLib, and Linux process tools. Hatchling builds the Python package.

## Templates and active files

| Packaged default | Operator copy inside an entity home | How it is used |
| --- | --- | --- |
| `bootstrap.md` | `bootstrap.md` | Prepended to the Host graph for each invocation |
| `system.ttl` | `system.ttl` | Host operating instructions |
| `graph.ttl` | `initial-graph.ttl` | Starting Process graph, used only when state is absent |
| `runtime.example.toml` | `runtime.toml` | Model and execution configuration |

These inputs are exposed by `init` or a first `run`; existing files are preserved.
Use `init` to edit them before the first `run` initializes state.
The model changes the live Process graph through `update_state`, not by editing
`initial-graph.ttl`. Editing the starting copy does not reset an existing entity.

A local `system.ttl`, `graph.ttl`, or `runtime.example.toml` can override the
packaged starting default. `bootstrap.md` uses its entity copy, falling back to
the packaged default when missing; it has no working-directory override.
Explicit `--graph` and `--system-graph` select starting source files. External
Process graph sources are read and validated by the worker. The saved starting
copy preserves their base IRI so relative links retain their original meaning.

Existing legacy `instructions.md` files remain supported and are not converted
automatically. Developed older entities missing an initial-graph copy are not
backfilled from their current graph. See [Host instruction graph](host-graph.md)
for instruction selection and explicit adoption.

`state/current` points to a directory under `state/revisions/`. Each saved update
creates a revision containing the graph and metadata. One atomic pointer
switch activates the revision. It does not end the cycle.

Graph patches are parsed and serialized by RDFLib, which can change Turtle layout
and ordering. Complete graph replacements can retain the supplied layout. Relative
RDF links resolve from the initial graph location through its saved base declaration.

The Host loads fixed instructions and configuration when a command starts.
Changes to those files apply on a later invocation; an explicit resume restores
the paused cycle's original instructions.

## Tools available to the model

The Host supplies tool names, descriptions, and JSON argument schemas through
the API. The graph guides when and why to use them. See the [tool reference](tools.md)
for arguments, example calls, results, and failure behavior.

| Tool | Effect |
| --- | --- |
| `read_state` | Read the saved graph and revision |
| `update_state` | Save graph additions/removals or a replacement graph |
| `shell` | Run Bash in the configured workspace, with a timeout and captured output |
| `ask_human` | Ask a terminal question; Enter submits the answer |
| `reflect` | Queue a self-authored prompt under an allowed message role for the next model request |
| `finish_cycle` | Start a fresh cycle or stop, after saving needed information |

`read_state` and `update_state` return the exact graph snapshot path, shell
workspace, entity home, and current records directory in `locations`. Use those
paths to find files rather than rediscovering the directory layout.

Updates identify the expected revision so stale edits fail instead of replacing
newer work. Turtle patches include their own prefixes and remove exact triples.
Blank-node edits use a complete graph replacement.

The shell uses a small, fixed environment. Its `PATH` searches the Host
interpreter’s directory first, making the selected environment’s Python and
RDFLib available to shell commands. Additional task tools
must be installed where the worker can use them. Shell scripts can use installed
browser automation; a persistent Playwright tool is not bundled.

Human prompts wait for Enter by default. Ctrl-D on an empty line skips a question.
Set `human_timeout` to positive seconds to time out before typing begins; zero
disables that timer. Once typing begins, the timer stops. Noninteractive runs return
`unavailable`. The model decides what human input to retain in the graph.

## Control usage

The [configuration reference](configuration.md) describes every setting, its
built-in default, accepted values, path resolution, and behavior when resuming.
Review [runtime.example.toml](../src/bootstrap_graph/templates/runtime.example.toml) before a first run.

`max_cycles` is a ceiling: the model can stop sooner. Limits reset when you start
another invocation, including an explicit resume. The SDK does not automatically
retry failed requests. Cost also depends on the model, input size, and provider
billing; these controls are not an exact dollar budget.

## Watch a run

Add `--verbose` for live terminal progress:

```bash
bootstrap-graph run --local --home .entities/inquiry-03 --verbose
```

Progress shows cycle boundaries, API requests and responses, tool calls, shell
commands and bounded output, revision IDs and update reasons, and stop or pause
reasons. Updates appear at request, response, and tool boundaries. Large graphs
and raw API responses are not printed.

The display is rendered from the same events saved in `events.jsonl`. Progress
and model text go to stderr in verbose mode; the final JSON status remains on
stdout. Saved events retain the tool results even when their terminal display is
shortened. Without the flag, the normal terminal behavior is unchanged.

## Inspect a run

The terminal prints the invocation's records directory. Inside it:

- `events.jsonl` records model responses and usage, tool arguments and results,
  cycle boundaries, and stopping reasons.
- `checkpoint.json` preserves in-cycle conversation for diagnosis or a supported resume.

Compare the current revision with its parent to see graph changes. To print the
current graph and revision metadata:

```bash
bootstrap-graph inspect --local --home .bootstrap
```

Logs can contain task data and human answers. Entity homes are local activity;
they are not part of the published package. The Host does not intentionally
log API credentials.

## Completed and paused cycles

A **completed cycle** ends with `finish_cycle`. If another cycle follows, its
context contains the saved graph, without the preceding conversation or
tool results. The prior transcript remains on disk as a record.

A **paused cycle** has unfinished work. A call limit, oversized input, API error,
incomplete response, or ordinary response without `finish_cycle` can cause a pause.
A normal run starts fresh from saved graph state; it does not resume that transcript.

To continue a supported pause explicitly, use the records path printed by that run:

```bash
bootstrap-graph run --local --home .bootstrap \
  --resume .bootstrap/records/INVOCATION
```

Resume retains the original instructions, conversation, and completed tool results.
It does not rerun completed tools. The model, execution identity, and saved graph
must match. Matching state can be resumed after relocating its home.
Unfinished tool calls and interrupted or incomplete responses need inspection
rather than automatic replay.

| Final reason | Meaning |
| --- | --- |
| `model_requested_stop` | The model called `finish_cycle` and chose to stop |
| `cycle_limit` | A cycle finished, but the operator's cycle ceiling prevents another |
| `cycle_call_limit` | The current cycle reached its model-call allowance |
| `run_call_limit` | This invocation reached its total model-call allowance |
| `input_size_limit` | The next request would exceed the configured input-size limit |
| `api_error` / `incomplete_response` | The API call failed or did not complete |
| `response_without_finish_cycle` | The model returned without a cycle-completion call |

Exit status is 0 for a completed run, 2 for a pause, 1 for a configuration or startup
error, and 130 for interruption. Reported calls and cycles belong to that invocation. The `cycles` count includes
a cycle that started but paused before completion.

## Select files and workspaces

The default shell workspace is `<home>/work/`. To use an existing project:

```bash
bootstrap-graph run --local --home .bootstrap --workspace /path/to/project
```

Or set `workspace` in the entity configuration. Relative configured `workspace`
and `log_dir` paths resolve from that configuration file's directory.

Command-line paths resolve from the directory where the command is invoked:

```bash
bootstrap-graph init --local --home .entities/another \
  --system-graph system.ttl --graph graph.ttl
```

`--config` and `--system-graph` select operator files. `--instructions` selects
legacy Markdown instructions; it cannot be combined with `--system-graph`. `--state-dir` and `--log-dir`
override storage locations; otherwise all state and records live under the home.

## Graph entry convention

The Host instruction graph starts at `host:Bootstrap` and connects to the editable
process through this relationship:

```turtle
@prefix q: <urn:bootstrap:> .
q:Process q:entryPoint q:Bootstrap .
q:Bootstrap a q:Operation ; q:procedure "Read the purpose and choose work." .
```

The Host requires exactly one entry-point IRI from `urn:bootstrap:Process`,
targeting a node declared as `urn:bootstrap:Operation` with exactly one nonempty
literal `urn:bootstrap:procedure`. The model may rename or replace that operation
by updating the target and its definition together. It is not asked to rename it.
Other operations and relationships remain editable.

## Migrate an existing entity

Older entities used a separate editable bootstrap command. They require explicit
migration; normal `init` or `run` commands do not convert them. Back up the entity
home first, preserving symlinks, and review its current graph and old bootstrap
command. Move any instructions that should survive from that command into graph
procedures before migration. Choose an entry operation already declared in the
graph with a nonempty procedure.

For this older state-format migration, prepare Markdown instructions for
graph-only execution, incorporating any Operator-specific requirements. The
[legacy instruction fixture](../tests/fixtures/instructions.md) preserves the
previous wording as a reference. Then run:

```bash
bootstrap-graph migrate --local --home .entities/inquiry-01 \
  --entry-point urn:bootstrap:Bootstrap --instructions instructions.md
```

Migration replaces that home's fixed instructions with the selected file and
creates a graph-only revision pointing to the selected operation. It preserves
historical revisions, their bootstrap files, and execution records. A rejected
migration restores the prior instructions once the Host confirms the old revision
is still active.

The Host records a pending migration in `.migration.json` before changing files.
If interrupted or unable to confirm the outcome, it blocks `init` and `run`.
Rerun the same `migrate` command to reconcile the saved transaction: a committed
migration keeps the new instructions; an uncommitted one restores the old
instructions and asks you to retry. If the active state matches neither outcome,
the Host leaves execution blocked for inspection. Do not delete the pending file
to bypass recovery.

The old editable bootstrap files inside saved revisions are distinct from the
Operator-owned `bootstrap.md` in the entity home. Migration makes no API calls.
Resume of an older paused transcript is rejected;
use the older Host version to finish it, or migrate and start fresh. Do not copy
old tool-call history into a new graph-only cycle.

After the state-format migration, use
[explicit Host-graph adoption](host-graph.md#adopt-the-host-graph-in-an-existing-entity)
if you want graph-form instructions. These are separate operations: adopting the
Host graph does not migrate the editable state format or revise its process.
