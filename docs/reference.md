# Operator reference

This reference explains the commands, arguments, configuration, tools, and execution behavior.
The [README](../README.md#try-it) provides the short installation and first-run
workflow. The command examples assume Bootstrap Graph is installed in your
selected Python environment. The application targets Linux and uses Bash for shell tools.

## Contents

- [Commands](#commands)
- [Command-line arguments](#command-line-arguments)
- [Configuration](#configuration)
- [Tools](#tools)
- [Execution behavior](#execution-behavior)

## Commands

```text
bootstrap-graph COMMAND [OPTIONS]
python -m bootstrap_graph COMMAND [OPTIONS]
```

Both entry points accept the same commands. You can use the `--local` argument
for controlled tests under your own account. For
[separate-user deployment](deployment.md), you need to configure `worker_user`
and start the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** as root. Commands other than `run` make no
model requests and do not require an API key or configured model.

| Command | Purpose |
| --- | --- |
| `init` | Create **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** inputs for review and editing; do not create active state |
| `run` | Initialize missing Process state and start model execution, or explicitly resume a supported pause |
| `inspect` | Print the current saved **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** and revision metadata as JSON |
| `migrate` | Explicitly convert legacy state with an editable bootstrap command to graph-only state |
| `adopt-system-graph` | Install graph-form **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** for an existing graph-only instance |

### `init`

```bash
bootstrap-graph init --local --home .bootstrap
```

The `init` command creates missing **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** inputs: `bootstrap.md`, `system.ttl`,
`initial-graph.ttl`, and `runtime.toml`. Existing files are preserved. An explicit
`--config` is read directly instead of copying a configuration into the home.
This command does not create active Process state, call the model, or require an
API key. The [instance files](#instance-files) section explains each input's role.

Before the first `run`, you should review the inputs. You can select the model
and limits in `runtime.toml` and set the initial purpose with `init --purpose`.
The default purpose asks the model to investigate how its graph can support
continued inquiry. You can provide alternative inputs with the `--graph` argument
for a worker-readable starting graph, `--system-graph` for a **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)**, or
`--instructions` for legacy Markdown instructions. Existing starting copies are not overwritten.

A different home creates independent inputs and later state:

```bash
bootstrap-graph init --local --home .instances/inquiry-01
```

### `run`

After setting the environment variable named by `api_key_env`, normally
`OPENAI_API_KEY`, you can start the instance with:

```bash
bootstrap-graph run --local --home .bootstrap --verbose
```

The `run` command loads **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** and configuration, initializes missing
Process state, and begins model requests. It expects you to have used `init` and
reviewed the inputs first. Missing configuration or instructions produce errors
rather than being recreated. Existing active state is preserved; later normal
invocations start fresh context from the saved **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**. Editing `initial-graph.ttl` does not
replace active state.

`--workspace` selects the shell working directory. `--state-dir` and `--log-dir`
select storage locations. To continue a supported paused transcript instead of
starting fresh, you can provide its records directory with `--resume`:

```bash
bootstrap-graph run --local --home .bootstrap \
  --resume .bootstrap/records/INVOCATION
```

Resume retains the original instructions and completed tool results. See
[completed and paused cycles](#completed-and-paused-cycles) for eligibility,
limits, and outcomes. `--system-graph` cannot be combined with `--resume`.

### `inspect`

```bash
bootstrap-graph inspect --local --home .bootstrap
```

The `inspect` command prints the current saved graph, revision metadata, and location metadata
as JSON. Active state must already exist: `init` alone only creates inputs.
This does not print execution logs or call the model. `--state-dir` selects an
alternate state directory; `--workspace` affects its returned workspace metadata.

### `migrate`

The `migrate` command requires `--entry-point` and `--instructions`. It is for the
older state format, not for a new instance or routine graph updates.

Older instances used a separate editable bootstrap command. They require explicit
migration; normal `init` or `run` commands do not convert them. Before migrating,
you should back up the instance home with its symlinks intact and review the
current graph and old bootstrap command. Any instructions you want to preserve from that command need to be
represented as graph procedures before migration. The entry operation you choose
must already be declared in the graph with a nonempty procedure.

This older state-format migration also needs Markdown instructions for graph-only
execution, incorporating any **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**-specific requirements. The
[legacy instruction fixture](../tests/fixtures/instructions.md) preserves the
previous wording as a reference. Once those inputs are ready, you can run:

```bash
bootstrap-graph migrate --local --home .instances/inquiry-01 \
  --entry-point urn:bootstrap:Bootstrap --instructions instructions.md
```

The example selects an operation from an older graph. Your argument needs to
identify an operation actually declared in that instance; new default graphs enter at `urn:bootstrap:Orient`.

Migration replaces that home's fixed instructions with the selected file and
creates a graph-only revision pointing to the selected operation. It preserves
execution records; older snapshots and their bootstrap files are subject to
[revision retention](#revision-retention). A rejected
migration restores the prior instructions once the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** confirms the old revision
is still active.

The **Host** records a pending migration in `.migration.json` before changing files.
If interrupted or unable to confirm the outcome, it blocks `init` and `run`.
You can rerun the same `migrate` command to reconcile the saved transaction: a committed
migration keeps the new instructions; an uncommitted one restores the old
instructions and asks you to retry. If the active state matches neither outcome,
the **Host** leaves execution blocked for inspection. Do not delete the pending file
to bypass recovery.

The old editable bootstrap files inside saved revisions are distinct from the
**Operator**-owned `bootstrap.md` in the instance home. Migration makes no API calls.
Resume of an older paused transcript is rejected;
use the older **Host** version to finish it, or migrate and start fresh. Do not copy
old tool-call history into a new graph-only cycle.

After the state-format migration, you can use
[explicit System graph adoption](#adopt-system-graph)
if you want graph-form instructions. These are separate operations: adopting the
**[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** does not migrate the editable state format or revise its process.

### `adopt-system-graph`

```bash
bootstrap-graph adopt-system-graph --local --home .instances/inquiry-01 \
  --system-graph /path/to/system.ttl
```

The `adopt-system-graph` command requires existing graph-only state. It validates
the chosen **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** and
atomically installs the home's `system.ttl`, creating `bootstrap.md` from the
package if missing. It preserves an existing bootstrap, legacy `instructions.md`,
the **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**, revisions, and execution records. It makes no model requests.

If you omit the `--system-graph` argument, the command uses a local `system.ttl`
or the bundled default. A pending
legacy migration must be resolved first. Future fresh invocations use the adopted
**System graph**; paused invocations retain their original instructions. See
[System and Process instructions](#system-and-process-instructions) for their structure
and [instruction selection](#instruction-selection) for source precedence.

## Command-line arguments

The parser accepts options globally. The table identifies where they have an
effect; an irrelevant option may be accepted without affecting that command.
The rejected combinations listed below are errors.

| Argument | Default | Effect and relevant commands |
| --- | --- | --- |
| `-h`, `--help` | Not set | Show command usage and available options, then exit |
| `--home PATH` | `.bootstrap` | Instance home; all commands |
| `--config PATH` | `<home>/runtime.toml` | Select an **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** configuration file directly; all commands; explicit files must exist and are not copied |
| `--local` | Not set | Run worker operations as the current user; refuses root and cannot be combined with configured `worker_user` |
| `--purpose TEXT` | Starting graph’s purpose | Set the initial `q:Purpose` description with `init` only; requires no existing seed or active state |
| `--graph PATH` | See [starting graph selection](#starting-graph-selection) | External initial **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** for `init` only, used when the starting copy is missing; read as the worker |
| `--system-graph PATH` | See [instruction selection](#instruction-selection) | Explicit **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** for `init`, `run`, or `adopt-system-graph` |
| `--instructions PATH` | Existing legacy file when selected | Explicit legacy Markdown instructions for `init`, `run`, or `migrate` |
| `--entry-point IRI` | Required for `migrate` | Absolute IRI of the existing operation to use after legacy migration; only `migrate` |
| `--workspace PATH` | Configured `workspace`, otherwise `<home>/work` | Shell working directory for `run`; workspace location metadata for `inspect` |
| `--state-dir PATH` | `<home>/state` | State location for `run`, `inspect`, `migrate`, and `adopt-system-graph`; there is no equivalent TOML setting |
| `--log-dir PATH` | Configured `log_dir`, otherwise `<home>/records` | Records parent directory for `run` |
| `--resume PATH` | Not set | Records directory for a supported pause; only `run` |
| `--verbose` | Off | Live progress and public model text on stderr for `run`; final status JSON remains on stdout |

`--instructions` and `--system-graph` are mutually exclusive. `migrate` requires
both `--entry-point` and `--instructions`. `--entry-point` is rejected outside
`migrate`. `--system-graph` is rejected outside `init`, `run`, and
`adopt-system-graph`, and with `--resume`. `adopt-system-graph` rejects
`--instructions`. Without `--local`, a configured non-root `worker_user` and a
root **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** are required.

### Paths and precedence

Command-line paths resolve from the invocation's working directory. Configured
`workspace` and `log_dir` paths resolve from the selected configuration file's
directory. Thus `workspace = "work"` in `/tmp/settings.toml` selects `/tmp/work`,
even if the instance home is elsewhere. CLI `--workspace` and `--log-dir` override
their configured values. `--state-dir` overrides the normal home-relative state
location and must be selected again on later invocations that use that state.

For example:

```bash
bootstrap-graph init --local --home .instances/another \
  --system-graph system.ttl --graph graph.ttl
bootstrap-graph run --local --home .instances/another --workspace /path/to/project
```

### Starting graph selection

For `init`, an existing `<home>/initial-graph.ttl` is preserved. Otherwise the
source is `--graph`, then `graph.ttl` in the working directory, then the bundled
default. The worker reads and validates external sources before the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** writes
the starting copy. Its base declaration preserves the meaning of relative IRIs.

For `run`, existing active state always wins. If state is absent, the reviewed
`<home>/initial-graph.ttl` is required. The **Host** passes its text to the worker for
validation and initialization. There is no fallback to local or bundled templates.
`--graph` is rejected by `run`; select it during `init` instead. A missing seed
does not prevent running existing active state and is not recreated.

### Initial purpose

Without `--purpose`, the starting graph’s purpose is retained. The bundled
**[Process graph](../src/bootstrap_graph/templates/graph.ttl)** defines it as:

> Investigate how to make your graph a useful basis for continued inquiry. Choose a concrete question, investigate it using available tools, retain what you learn, and develop your process from the results.

You can set an initial purpose when you prepare the inputs:

```bash
bootstrap-graph init --local --home .instances/research \
  --purpose "Investigate how graph revisions support continued inquiry."
```

After reviewing those inputs, you can start the instance with `run`:

```bash
bootstrap-graph run --local --home .instances/research
```

`--purpose` replaces the `rdfs:comment`
on `urn:bootstrap:Purpose` in the starting graph, retaining its other properties.
The text is stored as an RDF literal. Custom starting graphs must define that
subject. The model can revise it afterward.

The option rejects empty text, an existing `initial-graph.ttl`, or existing active
state, including state selected with `--state-dir`. It is available only with
`init`. If you want to change the purpose afterward, you can edit the prepared
graph before running the instance.

### Instruction selection

An explicit `--system-graph` or `--instructions` selects that source for the
invocation. During `init`, a missing instance copy is created; existing copies
are preserved. During `run`, no input copies are created.
Without an explicit source, an existing home `system.ttl` wins over legacy
`instructions.md`. During `init`, new instances otherwise use a local `system.ttl`, then a local
legacy `instructions.md`, then the bundled `system.ttl`.

Graph-form instructions use the home's `bootstrap.md`. `init` creates a missing
copy from the package, without a working-directory override. `run` requires that
copy and prepared **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)**; it does not select local or bundled defaults.
Invalid or broken selected files produce errors. You can use `adopt-system-graph`
to replace an existing **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** persistently. See [System and Process instructions](#system-and-process-instructions).

## Configuration

Each instance normally uses `<home>/runtime.toml`. When configuration is missing,
`init` copies a local `runtime.example.toml` if available, otherwise the packaged
default. An explicit `--config` is used directly and must
exist. `run`, including resume, requires an existing configuration rather than
creating one.

You should review [runtime.example.toml](../src/bootstrap_graph/templates/runtime.example.toml)
before execution. **The example selects values; it is not a list of built-in
defaults.** It selects two cycles instead of one, ten calls per cycle instead of
twelve, and a two-second interval instead of one second. It also selects a model
and reasoning effort. Defaults in the tables apply when a setting is omitted.

### Host settings

These settings belong at the top level of `runtime.toml`, before `[limits]`.

| Setting | Type | Built-in default | Purpose and accepted values |
| --- | --- | --- | --- |
| `model` | string | Required for `run` | OpenAI model identifier; must match the original model when resuming |
| `api_key_env` | string | `"OPENAI_API_KEY"` | Name of the environment variable containing the credential; put the key in the environment, not this file |
| `reasoning_effort` | string | Omitted from the API request | Reasoning effort sent to OpenAI; supported values depend on the selected model |
| `reflection_roles` | array of strings | `["user"]` | Nonempty, duplicate-free list of roles allowed for `reflect`: `user`, `assistant`, `developer`, or `system`; the tool schema exposes this list |
| `worker_user` | string | Unset | Existing non-root Linux account for separate-user execution; required without `--local` and must be unset with `--local` |
| `workspace` | string | `<home>/work/` | Shell starting directory; relative configured paths resolve from the configuration file’s directory |
| `log_dir` | string | `<home>/records/` | Parent directory for invocation records; relative configured paths resolve from the configuration file’s directory |
| `api_retries` | integer | `2` | Additional attempts after a temporary API failure; `0` disables retries; must be a nonnegative integer |
| `retry_initial_delay` | number | `1.0` | Positive, finite initial backoff ceiling in seconds |
| `retry_max_delay` | number | `30.0` | Positive, finite maximum backoff ceiling, at least `retry_initial_delay`; a server-requested wait may be longer |
| `tool_timeout` | number | `60` | Positive, finite seconds allowed for a shell command before timeout handling |
| `output_limit` | integer | `32000` | Positive byte limit read from each captured shell output stream for its returned result |
| `max_revisions` | integer | `0` | Number of saved graph snapshots to retain, including the active revision; `0` keeps all; must be a nonnegative integer, not a boolean |
| `max_records` | integer | `0` | Number of closed invocation-record directories to retain per instance in the configured log directory; `0` keeps all; must be a nonnegative integer, not a boolean |

`tool_timeout` governs shell commands. On completion or timeout, the worker kills
remaining processes in the command's process group; deliberately detached
processes are not contained. `output_limit` applies separately to stdout and
stderr and limits returned bytes, not writes to temporary capture files.

Reflection uses ordinary model requests and the same limits. Allowing `system`
or `developer` lets model-authored prompts enter those roles and may change
instruction interpretation; provider/model support applies. See
[`reflect`](#reflect) for ordering and authorship retention.

### Revision retention

You can configure this setting in `runtime.toml`, before `[limits]`:

```toml
max_revisions = 0  # Unlimited; use a positive count to prune.
```

By default, all snapshots are retained. With a positive `max_revisions`, after
each successful revision commit the worker keeps the active snapshot and its
nearest predecessors up to that count, following parent links rather than file
timestamps. It removes older generated snapshot directories under the state lock.
`0` disables pruning. A changed setting takes effect on later saves, not on reads;
increasing the limit cannot recover snapshots already removed.

Pruned snapshots are unavailable for recovery, and old `graph_path` links may stop
resolving. A retained revision’s `parent` identifier can refer to a deleted snapshot.
The model can preserve important history deliberately in its graph or workspace.
This policy does not prune graph content, workspace files, or **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** records, and
limits snapshot count rather than total disk usage.

If cleanup fails after a commit, the graph save still succeeds. The save result
includes `retention_warning`. For `update_state`, it appears in the tool result,
execution records, and verbose progress. Initialization and migration warnings
are printed to stderr.
Cleanup is retried after the next successful save. A warning can mean only some
older snapshots were removed, so the configured count is not a hard storage quota.

### Execution-record retention

You can configure this setting in `runtime.toml`, before `[limits]`:

```toml
max_records = 0  # Unlimited; use a positive count to prune.
```

One records directory belongs to one `run` invocation, which can contain multiple
cycles and graph revisions. With a positive limit, cleanup runs after the invocation
stops or pauses. It retains the current invocation, its direct resume source, and
the most recent eligible records for the same instance, up to the configured count.
Creation times in **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** metadata determine order, not filesystem modification times.

Current and resume-source protection can exceed the count. Active invocations and
their resume sources, records for other instances, and directories without valid
**Host**-owned `record.json` metadata are left alone. Interrupted or unidentified records
require manual review. This policy never removes graph snapshots or workspace files.
A paused invocation that is removed can no longer be resumed from those records.

Cleanup failures are printed as warnings and recorded in the current invocation
when possible. They do not change whether the run stopped or paused. Both retention
settings limit archive counts rather than disk usage, and neither changes explicit
values already stored in an instance’s configuration.

### `[limits]`

| Setting | Type | Built-in default | Purpose and accepted values |
| --- | --- | --- | --- |
| `max_cycles` | integer | `1` | Positive maximum number of cycles started per invocation, including a resumed cycle; the model may stop sooner |
| `max_calls` | integer | `20` | Positive maximum number of model requests across the invocation |
| `max_calls_per_cycle` | integer | `12` | Positive maximum number of model requests within one cycle before pausing |
| `min_call_interval` | number | `1.0` | Nonnegative, finite seconds between the starts of model requests within an invocation |
| `max_output_tokens` | integer | `4096` | Positive output-token limit supplied to the API for each model request |
| `max_input_bytes` | integer | `1000000` | Positive limit on the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)**’s UTF-8 JSON size calculation for instructions, conversation, and tool definitions before a model request |
| `human_timeout` | number | `0.0` | Nonnegative, finite seconds to wait for typing to begin; `0` waits without a timer; once typing begins, the timer stops |

A call is one model request, not one tool invocation. A cycle may contain several
requests and tools. `max_cycles` is a ceiling, not a request to keep running:
the model may stop sooner. Input size is measured in UTF-8 JSON bytes rather
than tokens. Output tokens and provider billing also affect spending; the limits
are not a dollar budget. Every API attempt, including a retry, counts toward
`max_calls` and `max_calls_per_cycle`. SDK automatic retries are disabled; the
**Host** manages retries so they remain visible and counted.

Unknown settings, including unknown names under `[limits]`, are rejected. The
**Host** validates numeric ranges and rejects booleans in numeric settings.
Model-specific API options remain subject to provider validation.

### API retries

You can use `api_retries` to choose how many additional attempts the
**[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)**
makes after a temporary API failure. The default is `2`, giving each request up
to three attempts. You can set it to `0` if you prefer to handle failures yourself.

The **Host** retries connection failures, timeouts, HTTP 408, 409, 429, and
500–599 responses. Authentication, permission, invalid-request, and reported
`insufficient_quota` errors pause the run without a retry. A returned but incomplete
model response also pauses rather than being retried automatically.

You can adjust the wait with `retry_initial_delay` and `retry_max_delay`. The
backoff ceiling starts at the initial delay and doubles after each consecutive
failure, up to the maximum. Each wait is randomly chosen between half and all of
that ceiling. A valid `Retry-After` header, expressed as seconds or an HTTP date,
sets a minimum wait and can exceed `retry_max_delay`. Invalid headers are ignored.
The **Host** also respects `min_call_interval`, using whichever wait is longer.

Retries resend the same request; they do not repeat completed tool calls. A
successful response resets the retry allowance for the next request. If a call
limit prevents another attempt, the run pauses at that limit. If retries are
exhausted, it pauses with `api_error`, keeping the conversation for `--resume`.
A connection failure or timeout can leave it uncertain whether the provider
processed a request, so an additional attempt may incur additional usage.

You can see scheduled retries and their delays with `--verbose`. The event log
records error types, status codes, retry decisions, and delays without saving API
exception text. When you resume, the current configuration supplies a new retry
allowance and the original paused conversation is retained.

### When changes take effect

Configuration and **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** are read for an invocation, not reloaded
between calls or cycles. Editing instance files affects later fresh invocations.
Editing installed defaults affects future copies, not existing inputs. Resume
uses its original instruction string and conversation, while current configuration
controls subsequent requests and tools.

Call and cycle allowances reset per invocation, including `--resume`. The resumed
cycle counts toward the new `max_cycles`; new requests count against the new call
allowances, and the rate interval starts anew. Completed tools are not replayed.

## Tools

The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** supplies these six tools through the OpenAI function-calling interface.
The graphs guide their use; they do not define or replace their implementations.
`update_state` and `read_state` operate only on the editable **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**, not
the **Host**-owned `system.ttl`. Instruction priority and ownership are described in
[System and Process instructions](#system-and-process-instructions).
The authoritative schemas are in [tools.py](../src/bootstrap_graph/tools.py).

Examples below are JSON arguments supplied to the named tool, not shell commands.
Every listed argument is required by the API schema. Nullable arguments use `null`
when no change is requested. Additional arguments are not accepted by the schema.

- [`read_state`](#read_state): read the current graph and revision.
- [`update_state`](#update_state): save graph changes.
- [`shell`](#shell): execute a command in the worker workspace.
- [`ask_human`](#ask_human): request human input.
- [`reflect`](#reflect): submit a self-authored prompt.
- [`finish_cycle`](#finish_cycle): end the cycle and choose whether to continue.

Shared definitions follow the tools: [state results](#shared-state-result) and
[result envelopes and errors](#results-and-errors).

### `read_state`

This tool reads the active saved graph and revision metadata.

#### Arguments

No arguments.

#### Returned fields

Returns the [shared state result](#shared-state-result).

#### Example

```json
{}
```

#### Errors and behavior

Reading validates that the graph parses and satisfies the
[entry convention](#graph-entry-convention). Missing, unreadable, or invalid
state returns an error.

### `update_state`

This tool saves a new graph revision.

#### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `expected_revision` | string | Revision returned by the latest state read or update |
| `add_turtle` | string or null | Triples to add |
| `remove_turtle` | string or null | Exact existing triples to remove |
| `graph_turtle` | string or null | Complete replacement graph, instead of a patch |
| `reason` | string | Reason for saving this revision |

#### Returned fields

Returns the [shared state result](#shared-state-result) for the new revision.
`parent` identifies the revision that was active before this update, and
`locations.graph_path` points to the new snapshot.

#### Example

The following example adds a retained finding:

```json
{
  "expected_revision": "REVISION_FROM_READ_STATE",
  "add_turtle": "@prefix q: <urn:bootstrap:> . q:Continuation q:finding q:Finding01 . q:Finding01 q:description \"The inspected file contains three operations.\" .",
  "remove_turtle": null,
  "graph_turtle": null,
  "reason": "Retain the inspected operation count"
}
```

#### Errors and behavior

Each Turtle snippet supplies its own prefixes. Relative IRIs resolve using the
saved base IRI, initially the original graph file's location. Patches remove exact
triples before adding triples. Adding an existing triple does not duplicate it.
Removing an absent triple fails the update.

You can provide `graph_turtle` for a complete replacement; in that case,
`add_turtle` and `remove_turtle` must be null. Blank nodes are supported in replacements but rejected in
patches because their identifiers do not reliably identify nodes across parses.
RDFLib serialization can reorder and reformat patched graphs. Replacement text
retains its supplied layout, with a saved base declaration prepended where needed.

Every resulting graph must preserve the [entry convention](#graph-entry-convention).
To change the entry operation, retarget `q:Process q:entryPoint` and declare the
new operation and its procedure in the same update. Its name is not fixed.
The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** does not impose a path through the remaining operations.

The graph and metadata are saved as a revision
and activated by one atomic pointer switch. Older snapshots are kept according
to [revision retention](#revision-retention).
Saving does not end the cycle or replace its existing conversation. The next fresh
cycle receives the latest saved graph.

A revision conflict means another update changed the active revision. Read the
state again and reconsider the edit before retrying. Invalid Turtle, an invalid
entry point or empty resulting graph, blank-node patches, absent removal triples, or mixing
replacement text with a nonempty patch also return errors without activating the
proposed revision.

### `shell`

This tool runs Bash as the worker in its configured workspace.

#### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `command` | string | Bash command to execute |

#### Returned fields

| Field | Type | Meaning |
| --- | --- | --- |
| `returncode` | integer | Process exit code; negative values identify the terminating signal on Linux |
| `timed_out` | boolean | Whether the worker’s wait for the command exceeded `tool_timeout` |
| `stdout` | string | Captured standard output, decoded as UTF-8 with invalid bytes replaced |
| `stderr` | string | Captured standard error, decoded the same way |
| `stdout_truncated` | boolean | Whether standard output exceeded the returned byte limit |
| `stderr_truncated` | boolean | Whether standard error exceeded the returned byte limit |

All six fields are present on success, including when the command exits nonzero
or times out. Empty output streams are returned as empty strings.

#### Example

```json
{"command": "pwd && ls -la"}
```

#### Errors and behavior

A nonzero command exit is a successful
tool invocation reporting that exit code; inspect `returncode` rather than only
`ok`. Launch failures return a tool error.

`tool_timeout` limits the shell command's running time. On completion or timeout,
the worker kills remaining processes in that command's process group. Processes
that deliberately detach are not contained by this mechanism. `output_limit`
limits the bytes returned from each output stream; it does not limit how much
output the command writes to its temporary capture files.

Commands receive no interactive stdin. The environment is fixed to `PATH`,
`HOME`, `USER`, `LOGNAME`, and `LANG`, rather than inheriting the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)**'s environment.
`PATH` searches the **Host** interpreter's directory first. Shell `python` therefore
uses that environment, including its installed RDFLib. Additional
task tools must be installed where the worker can use them. File and network access follow the
worker's permissions and deployment; the workspace is a starting directory, not
a filesystem sandbox. See [separate-user deployment](deployment.md).

### `ask_human`

This tool displays a self-contained question in the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**’s terminal.

#### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `question` | string | Self-contained question to display to the human |

#### Returned fields

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | string | One of `answered`, `timeout`, or `unavailable` |
| `answer` | string or null | Submitted text for `answered`, including an empty string; `null` for the other statuses |

Both fields are always present on success. A timeout or unavailable terminal is a
successful tool invocation reporting that status, not an `ok: false` error.

#### Example

```json
{"question": "Which local document should I investigate next?"}
```

#### Errors and behavior

| Status | Meaning |
| --- | --- |
| `answered` | The human submitted an answer, possibly empty |
| `timeout` | No typing began before the configured timeout |
| `unavailable` | No interactive terminal, or input was closed/skipped |

With the default `human_timeout = 0`, input waits for Enter. Ctrl-D on an empty
line skips the question. A positive timeout applies until typing begins; afterward
the human can finish typing and press Enter without that deadline. The answer
enters the current conversation. It is not saved in the graph automatically.

### `reflect`

This tool queues a model-authored prompt as a separate message for the next model request.
The original tool call and acknowledgement stay in context: the model can see
that the question came from its own earlier response.

#### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `prompt` | string | Nonempty self-authored prompt, preserved exactly |
| `role` | string | Message role chosen from the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**'s `reflection_roles`; default allowed list is `["user"]` |

#### Returned fields

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | string | `queued`: the prompt will be appended after this response's tool results |
| `role` | string | Accepted message role |
| `source_call_id` | string | Identifier of the originating `reflect` call |
| `authored_by` | string | `model`: records authorship rather than presenting it as a human question |

All four fields are present on success. The return value acknowledges delivery
preparation; it is not a model-generated reflection answer.

#### Example

```json
{"prompt": "What does the preceding result establish, and should I change the next action?", "role": "user"}
```

#### Errors and behavior

The next request retains the preceding tool results, the model's original
`reflect` call, and its matching `function_call_output`. After acknowledging
all calls in the response, the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** appends the prompt as a separate message
with the selected role. Multiple queued prompts preserve call order. The prompt
text is not rewritten or duplicated in the acknowledgement.

The **Host** does not call another model inside the tool. The next ordinary request
responds to the inserted prompt, using the normal call and rate limits. If a
limit pauses execution first, the prompt and its origin remain in the checkpoint.
Resume sends that saved conversation without rerunning `reflect`. A completed
cycle discards the exchange unless the model retained relevant information in
its graph or artifacts.

Missing/extra arguments, blank or non-string prompts, and roles outside the
**[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**'s allowlist return errors without inserting a message. Do not combine
`reflect` with `finish_cycle` in one response: that reflection is rejected rather
than being silently discarded at the cycle boundary.

`events.jsonl` contains the original request, tool acknowledgement, and a
`reflection_queued` event with `source_call_id`, `role`, `prompt`, and `authored_by`.
This event means the message was appended for a subsequent request, not that the
provider has already received it. Later API response events contain public text
and subsequent tool calls. Verbose progress shows a bounded prompt preview.
These records expose the self-prompt exchange, not private internal reasoning.

The [Responses API reference](https://developers.openai.com/api/reference/resources/responses/methods/create)
defines the supported message roles; the
[function-calling guide](https://developers.openai.com/api/docs/guides/function-calling)
describes returning results with matching call identifiers. Whether role
assignment improves steering is a research question, not a tool guarantee.

### `finish_cycle`

This tool ends the current cycle and requests either fresh context or a stopped run.

#### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `summary` | string | Concise account of the contribution and continuation |
| `continue_running` | boolean | Request another fresh cycle when `true`, or stop when `false` |

#### Returned fields

| Field | Type | Meaning |
| --- | --- | --- |
| `revision` | string | Active saved revision confirmed at cycle completion |
| `summary` | string | The supplied summary, retained in the execution record |

Both fields are always present on success. `continue_running` is an argument,
not a returned field; the final run status is reported separately by the CLI.

#### Example

```json
{
  "summary": "Saved the finding and a concrete next investigation.",
  "continue_running": true
}
```

#### Errors and behavior

The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** rereads and validates saved state before accepting completion. A failure
to read or validate state returns a tool error and leaves the cycle unfinished. Save any graph
changes with `update_state` first: the summary is logged but is not automatically
added to the graph or supplied to the next cycle.

With `continue_running: true`, the **Host** starts another cycle from the latest saved
graph if the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**'s limits permit. With `false`, it stops. Tools
following an accepted `finish_cycle` in the same model response are not executed.
A normal text response without this tool pauses the run instead of completing a
cycle. See [completed and paused cycles](#completed-and-paused-cycles).

### Shared state result

`read_state` and `update_state` return this object inside the success envelope’s
`result` field. `update_state` returns the newly saved revision.

| Field | Type | When present | Meaning |
| --- | --- | --- | --- |
| `revision` | string | Always | Identifier of this saved revision; use as `expected_revision` for the next update |
| `parent` | string or null | Always | Previous revision’s identifier; `null` for the initial import |
| `reason` | string | Always | Reason recorded when the revision was saved |
| `base_iri` | string or null | Always | Base IRI for relative RDF links; initially the original graph file’s IRI; may be `null` when state was created without a base |
| `format_version` | integer | Always | Saved-state format; currently `2` for graph-only state |
| `graph` | string | Always | Complete Turtle text for this revision |
| `locations` | object | Always | Current file locations described below; supplied as metadata, not stored in the graph |
| `migration_id` | string | Only on the revision created by migration | Identifies the migration transaction for **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** recovery; subsequent ordinary updates omit it |
| `invocation_id` | string | When a revision is created during a **Host** run | Name of the invocation-record directory that created the revision; not changed by later runs that only read it |
| `retention_warning` | string | Only in a save result when cleanup fails after commit | The revision was saved successfully, but older snapshots could not be fully pruned; transient and not stored in revision metadata |

#### Locations

These fields are supplied during a CLI run:

| Field | Type | Meaning |
| --- | --- | --- |
| `graph_path` | string | Absolute path to the exact saved revision file matching `graph` |
| `workspace` | string | Absolute path to the directory where shell commands start |
| `instance_home` | string or null | Absolute path to the instance’s home; `null` when embedding the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** without supplying an instance home |
| `records_directory` | string | Absolute path to the current invocation’s event and checkpoint directory |

You can inspect the exact snapshot through `graph_path` without searching for
its file or opening a starting template. Later updates create different files; the returned path still
identifies the original snapshot. Locations are recomputed after moving an instance
and for each invocation. Worker access permissions still apply to these paths.

### Results and errors

Each tool result is returned as JSON with one of these envelopes:

```json
{"ok": true, "result": {}}
```

```json
{"ok": false, "error": "Description of the failure"}
```

| Field | Type | When present | Meaning |
| --- | --- | --- | --- |
| `ok` | boolean | Always | Whether the tool invocation succeeded |
| `result` | object | When `ok` is `true` | The tool-specific fields documented in each tool section |
| `error` | string | When `ok` is `false` | Description of the failure |

An error is returned to the model so it can decide what to do next. A tool failure
alone does not end the cycle. Arguments, results, and errors are recorded in the
invocation's `events.jsonl`.

## Execution behavior

### Instance files

A home groups the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** inputs, model-owned state, workspace, and records.
Separate homes represent separate instances.

| Packaged default | **Operator** copy | Purpose |
| --- | --- | --- |
| `bootstrap.md` | `<home>/bootstrap.md` | Initial instruction prepended to the **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** |
| `system.ttl` | `<home>/system.ttl` | **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** operating instructions |
| `graph.ttl` | `<home>/initial-graph.ttl` | Starting **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**; not the live saved state |
| `runtime.example.toml` | `<home>/runtime.toml` | Model and execution settings |

Existing legacy instruction files remain supported until explicit adoption.
The live **Process graph** is `<state-dir>/current/graph.ttl`. `current` is a symlink
to a saved revision directory containing graph and metadata. `update_state`
creates a revision and atomically switches that pointer without ending the cycle.
Patches are parsed and serialized by RDFLib, which may change layout and order;
full replacements can retain the supplied Turtle layout. Relative IRIs retain
the initial source base declaration.

### Host execution cycle

The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** supplies instructions, native tool schemas, and the current Process
graph. Within the cycle, model responses, tool calls, and results accumulate.
A reflection request adds its self-authored role message to that conversation.
When `finish_cycle` requests continuation and limits permit, the next cycle
receives fresh context containing the saved graph rather than the old transcript.

![Execution cycle](diagrams/runtime-host-model-1040x1000.svg)

The dashed arrow is a **Host** restart, not an edge in the **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**. The model
interprets the graph's procedures; the **Host** does not enforce their traversal.
The starting `Act → Reflect` loop can lead to another action or preservation;
Preserve can continue work or finish. Saved instances retain their own procedures
when application defaults change.

### System and Process instructions

The two Turtle graphs have different ownership and positions in context:

| Graph | Owner | How it enters context |
| --- | --- | --- |
| `system.ttl` | **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** | Preceded by `bootstrap.md` in the API `instructions` field |
| `state/current/graph.ttl` | Model | User message at the start of each fresh cycle |

Native tool definitions are supplied separately as API schemas.

The **[Bootstrap instructions](../src/bootstrap_graph/templates/bootstrap.md)** direct
entry at `host:Bootstrap`. The **[System graph](../src/bootstrap_graph/templates/system.ttl)**
links that operation to its operating conditions and the editable **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**:

```turtle
@prefix host: <urn:bootstrap:host:> .
@prefix q: <urn:bootstrap:> .

host:Bootstrap host:conditions host:OperatingConditions ;
    host:process q:Process .
```

The graphs connect through shared IRIs without being merged. Message placement
supplies instruction priority; RDF types and namespaces do not. Statements using
**[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** IRIs in the **Process graph** remain user data.

The **Host** validates its Bootstrap operation, one nonempty procedure, a single
bridge to `q:Process`, one declared instruction set, and nonempty literal text on
its instruction members. It preserves the supplied Turtle layout.

`update_state` edits only the **Process graph**. **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** and tool definitions
remain fixed for the invocation. The `reflect` tool can append model-authored
messages under [Operator-allowed roles](#host-settings), but does not replace the
**System instructions**. In separate-user deployment, protect **Operator** inputs from
worker shell writes; local mode does not enforce that filesystem boundary.

### Graph entry convention

The **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** enters at `host:Bootstrap` and connects to the editable process:

```turtle
@prefix q: <urn:bootstrap:> .
q:Process q:entryPoint q:Orient .
q:Orient a q:Operation ; q:procedure "Read the purpose and choose work." .
```

The **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** must have exactly one IRI entry-point target from
`urn:bootstrap:Process`, declared an `urn:bootstrap:Operation` with exactly one
nonempty literal `urn:bootstrap:procedure`. The model can replace or rename that
operation by updating the target and definition together. Other operations and
relationships remain editable. See [System and Process instructions](#system-and-process-instructions).

### Tool execution and human input

The six tools are `read_state`, `update_state`, `shell`, `ask_human`, `reflect`,
and `finish_cycle`. Their arguments and returned fields are defined in the
[tool reference](#tools). The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** and worker share the selected Python
environment; shell `PATH` searches its interpreter directory first, including
access to installed RDFLib. The worker receives only `PATH`, `HOME`, `USER`,
`LOGNAME`, and `LANG`, excluding **Host** credentials.

Additional tools must be installed where the worker can use them. Shell scripts
can use browser automation, but no persistent browser tool is bundled. The
workspace is a starting directory, not a filesystem sandbox. See
[deployment](deployment.md) for account boundaries.

Human prompts wait for Enter by default. Ctrl-D on an empty line skips input.
A positive `human_timeout` applies only until typing begins. Noninteractive input
returns `unavailable`. The model chooses what to retain from the answer.

### Records and progress

New revision and invocation-record directories use the same UTC naming convention:

```text
YYYYMMDD-HHMMSS-ffffff-UUID
```

The six fractional-second digits keep names sortable within a second; the UUID
suffix prevents collisions. Existing directory names and paths remain unchanged.
Revision retention recognizes both dated names and existing UUID snapshot names.

Each invocation has `record.json` containing `invocation_id`, `instance_home`,
`created_at` (Unix timestamp), `status`, and `resume_source` (path or `null`).
It starts with status `running`; a stop or pause records `stopped` or `paused` and
adds a `finished_at` timestamp. Interrupted invocations remain marked `running`
and are preserved for inspection. Revisions created during that invocation
store its identifier as `invocation_id`; events identify the revision at cycle
entry and after saves. One invocation can create several revisions or none, and
later invocations can reuse the same revision. Initialization of active state is
also recorded as `state_ready`. Saves outside a **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** run may omit `invocation_id`.
These links remain metadata rather than **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** content.

Each invocation prints its records directory. `events.jsonl` saves responses and
usage, tool arguments and results, reflection prompts, cycle boundaries, and
stopping reasons. `checkpoint.json` retains the in-cycle conversation for
diagnosis and supported resume. These records can contain task data and human
answers; they are not part of the distributed package. API credentials are not
intentionally logged.

`--verbose` renders progress from those same events: cycle and API boundaries,
tool requests, bounded shell output, revisions, reflection prompts, and stopping
reasons. Large graph and raw response dumps are omitted from the terminal, while
the saved events retain full tool results even when previews are shortened.
Public model text and progress go to stderr in verbose mode; final status JSON
goes to stdout. Human questions remain interactive.

### Completed and paused cycles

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
| `cycle_limit` | A cycle finished, but the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**'s cycle ceiling prevents another |
| `cycle_call_limit` | The current cycle reached its model-call allowance |
| `run_call_limit` | This invocation reached its total model-call allowance |
| `input_size_limit` | The next request would exceed the configured input-size limit |
| `api_error` | The API call failed without an eligible retry, or exhausted its retries |
| `incomplete_response` | The API returned a response that did not complete |
| `response_without_finish_cycle` | The model returned without a cycle-completion call |

Exit status is 0 for a completed run, 2 for a pause, 1 for a configuration or startup
error, and 130 for interruption. Reported calls and cycles belong to that invocation. The `cycles` count includes
a cycle that started but paused before completion. Invalid command-line syntax
also exits with status 2 before a run starts; stderr distinguishes it from a
recorded pause.
