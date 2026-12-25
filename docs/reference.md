# Operator reference

> This document is agent-maintained and has not yet undergone human review. Human review is planned.

You can use this reference to look up commands, settings, tool behavior, and what
happens during a run. For installation and a first run, start with the
[README](../README.md#try-it). The examples assume you have installed Bootstrap
Graph in your chosen Python environment on Linux. Shell tools use Bash.

An **invocation** is one execution of `bootstrap-graph run`, from startup until
it stops or pauses. It can include several cycles. A **revision** is a saved
version of the **Process graph**. Execution records belong to an invocation;
graph revisions are saved when the model submits edits and when the Host records results or delivers input.

## Contents

- [Control panel](#control-panel)
- [Host API](api.md)
- [Activity events](#activity-events)
- [Commands](#commands)
- [Command-line arguments](#command-line-arguments)
- [Configuration](#configuration)
- [Graph exchange](#graph-exchange)
- [Native tools](#tools)
- [Execution behavior](#execution-behavior)

## Control panel

```bash
bootstrap-graph --serve --open
```

The server listens on `127.0.0.1` and chooses an available port by default.
`--open` also opens your browser; without it, the server prints its address and
waits for connections. You can select a fixed port with `--port` and a listening
IP address with `--bind`. Both IPv4 and IPv6 addresses are supported. The printed
URL includes a random access token; use the full URL when opening the panel.

```bash
bootstrap-graph --serve --bind 0.0.0.0 --port 8080
```

This listens on all IPv4 interfaces, which is useful inside a container. Publish
the container port to your computer’s loopback interface, for example with
`-p 127.0.0.1:8080:8080` in your container launcher. Replace the printed URL’s host
and port with the published address, keeping its token path. The server does not
supply TLS or user authentication; deployments that need them can use a reverse
proxy. Requests must keep their original Host and Origin in agreement. The server
does not interpret forwarded headers.

Instance paths refer to the filesystem where the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** runs. For containers, mount
a persistent directory for instances and browse to that mount in the panel.
`--home PATH` optionally selects a directory at launch. Without it, the panel
shows a welcome view and does not create or select an instance.

When started under a non-root account, the panel uses local execution. When
started as root, it uses each instance's configured `worker_user`, following the
same identity rules as the CLI. `--local` explicitly selects local execution and
still refuses root when worker operations are requested. The panel does not
change filesystem permissions or configure account separation.

For programmatic clients, `bootstrap-graph --serve --json` prints the connection
URL, API base URL, token, listening address, and port as one JSON object. See the
[Host API reference](api.md) for HTTP routes, message handling, and SSE snapshots.

When the Host runs as root, `--worker-user ACCOUNT` can preselect the worker
account in Configuration for new instances. For example:

```bash
bootstrap-graph --serve --worker-user bootstrap-worker --open
```

The account must already exist when you initialize or run an instance. Existing
configuration files keep their own worker setting. This option cannot be combined
with local execution. The [container deployment](deployment.md#containers) supplies
that account and sets this server default.

### Layout and resizing

The panel has three columns: the **Instance sidebar** on the left, the **main
workspace** in the center, and the **Conversation sidebar** on the right. The
Instance sidebar keeps the selected instance and status near the top, with
Start/Pause/Resume controls anchored at the bottom. The controls stay visible while
you scroll the instance settings. Conversation stays visible while you switch between Graph, Configuration, and Activity.

You can drag the dividers to change column widths, or focus a divider and use
arrow keys. Home and End select its minimum and maximum usable widths. Each
sidebar has a collapse button; a collapsed Conversation sidebar still indicates
when a question is waiting. On narrow windows, sidebars collapse automatically
and open over the workspace when needed. Layout preferences are stored in your
browser, separate from instance configuration and model context.

The outer page stays within the window. Message history, instance controls,
configuration, and the activity table scroll inside their own areas. The
Conversation composer remains at the bottom of its sidebar.

### Graph display

Graph views start with **Name only**. You can choose **Name and label** or
**Label only** in Display settings. Your text choice and type filters are kept
for each instance while the control panel is open, including when the graph updates.

The graph updates after saves made during runs managed by this server. If a
separate CLI Host changes the graph, use the graph toolbar's **Refresh** button
to load those changes.

### Instances and configuration

The sidebar shows a directory tree on the Host. Click a folder to select it;
use its arrow to expand or collapse it. Folders load when expanded, without
scanning the full directory hierarchy. **Refresh** reloads the selected folder.
Loading and access errors appear beneath the affected folder.

Folder selection is separate from the active instance. **Open instance** opens
the selected folder. **New instance** asks for a name, creates a directory beneath
the selected folder, and opens Configuration. It does not initialize or start it.
You can keep browsing, refreshing, or changing the root during a run, but opening
and creating instances are disabled until the run stops or pauses.

You can navigate the tree with Up/Down, expand with Right, and collapse or move
to a parent with Left. Home/End select the first/last visible folder. Enter or
Space selects a folder; **Open instance** remains an explicit action.

**Choose root** opens the directory picker, where you can browse or enter a path.
To set the starting root when launching the server, use:

```bash
bootstrap-graph --serve --open --browse-root /srv/instances
```

An explicit `--browse-root` takes precedence over the browser’s remembered root.
Otherwise the tree uses the remembered root, falling back to the Host’s launch
directory if that folder is unavailable. Without a remembered root it starts at
the launch directory. Changing the tree root does not change the active instance,
the Host’s working directory, tool workspaces, or filesystem permissions. The
browse root is a starting location, not an access restriction.

Existing paths are never overwritten. **Recent instances** remembers paths in
your browser for this server address. Browser storage may be unavailable or cleared;
you can always use **Choose root** to browse or enter a path again. A different
server port has separate browser preferences. Instance selection is shared by tabs connected to the same
server; one instance can run at a time.

The panel uses instance-local inputs and `<home>/state`; CLI path overrides such as `--state-dir` are not applied.

For a new directory, **Configuration** displays editable defaults. Review the
model, API-key environment-variable name, call limits, and optional starting
purpose. **Advanced** contains execution, retry, reflection-role, and retention
settings. Blank settings use their documented defaults; field descriptions and
placeholders explain them. Enter the credential’s environment-variable name,
not the credential itself.

**Initialize instance** saves the reviewed configuration and creates missing
starting inputs, without calling the model. The starting purpose applies only
when there is no starting graph or active state. The **Instance files** list
shows which inputs already exist and which are missing. Existing inputs and
active state are preserved. If a partial instance already has `runtime.toml`,
use **Save configuration** explicitly to save any changes before initializing
the remaining inputs. Initialization uses the same input-preparation logic as
CLI `init`; the CLI still creates inputs for you to review afterward.
After initialization, the disabled starting-purpose field shows the text from
`initial-graph.ttl`. The model may later change its current purpose in the
**Process graph**; this field continues to show the starting purpose.

**Form** and **Edit TOML** edit the same configuration draft. Switching views does
not save to disk. Save or reload your edits before starting or resuming a run.
The form changes only edited values, preserving TOML comments and unchanged formatting.
Invalid or unsupported TOML remains available in the editor for correction;
a failed conversion does not discard it. **Save configuration** validates and
saves the draft. It does not replace the starting graph or active graph state.
The panel refuses to overwrite configuration changed since you loaded it;
**Reload** lets you review external changes after confirming that unsaved edits
can be discarded.

The panel briefly locks instance selection while loading, converting, or saving
configuration. If another tab selects a different instance, messages already
being composed are preserved and commands meant for the previous instance are
refused.

While an instance is running, configuration and instance selection are locked.
Start becomes available when the required inputs are present and configuration
is valid. You can run one instance at a time from a panel; the instance lock also
prevents simultaneous execution from another Host.

The Instance footer keeps **Start**, **Pause**, and **Resume** together. Buttons
are disabled when their actions are unavailable; their tooltips explain each action.
**Start** starts a new invocation using the current saved graph and reviewed inputs
with fresh context. The configured cycle and call limits still apply. **Pause**
waits for the current request and action to finish. **Resume** continues the
most recent run when it has a resumable paused conversation, under the
[resume checks](#completed-and-paused-cycles). Its target is independent of the
run you are viewing in Activity. When Start and Resume are both available, a note
beneath the buttons explains the distinction.

### Graph, conversation, and activity

The **Graph panel** embeds [Turtle Explorer](https://github.com/adamjpatterson/ttl-explorer)
and refreshes when a new revision is saved. Before the first run, it displays the
starting graph. Viewing the graph does not modify it. The explorer toolbar
contains Refresh and Show/Hide details controls. Search and selected-node facts
appear in its collapsible left details pane. You can inspect relationships and
export the current view as SVG. Click legend types to hide or show their nodes;
**Show all** restores all types. A node with multiple types remains visible while
any type is enabled. Hiding property nodes keeps relationship edges between
visible resources. Search and RDF facts still include hidden nodes, and SVG
exports reflect the filtered view. Type filters survive graph revision refreshes
and are remembered separately for each open instance during the panel session.

The panel receives live updates through a Server-Sent Events connection.
**Connected** and **Reconnecting…** describe the browser connection, separately
from the instance’s execution status. The browser reconnects automatically and
reloads retained state. Closing the tab does not stop the instance; use **Pause**
when you want to pause execution. Commands and saved-event retrieval use HTTP.

The **Conversation sidebar** shows model text and human messages. You can answer
`request_message` requests in its main composer. The configured `human_timeout` applies until typing
begins; once you start typing, the panel waits for you to submit the answer.
You can use Ctrl+Enter or Command+Enter to submit a message or reply.

You can also queue input before or during a run. In graph mode, the **Host**
records it in the Process graph before the next API request. The message resource
contains its text and a Host-assigned ID so the model can send a reply to it.
Answers to requested questions appear in the action’s saved result. The model
chooses how to connect, summarize, or remove this information in later revisions.

In native mode, queued input instead enters the conversation as a user message.
Its JSON envelope contains `type: "human_message"`, `message_id`, and `message`,
plus `reply_to` when it refers to an earlier request. The model chooses what to
save into its graph before that conversation ends.

A retry keeps the original API request; new messages wait until the retry sequence
ends. **Delivered** means the input has been prepared for a model request, not
that the provider has acknowledged it. Input-size limits or API failures can still
pause the run before it is sent.

The queue and Conversation display remain in memory while the server is running;
they do not survive a Host restart. Delivered messages and answers are recorded
in the invocation’s private execution records. In graph mode, their saved graph
resources also remain until the model changes or removes them.

The **Activity** view follows the current run automatically, or shows the most
recent run when the instance is idle. You can select an earlier run from the
**Run** list to load its events immediately. That selection stays in place when
a new run starts; choose **Current run** to follow new activity again. Each saved
run is listed with its local date, time, and status.

You can expand a table row to inspect its fields. The [Activity events](#activity-events)
reference explains each event name and the fields to look for. Selecting a run changes only
what Activity displays; execution controls remain in the Instance footer.
You can drag the right edge of any column header to resize it. With a resize
handle focused, Left/Right adjusts its width and Home selects its minimum width.
Double-click a handle to restore that column's default. Time starts at 120 px,
Cycle at 70 px, and Event at 180 px. Details fills the remaining space and can
be widened to make room for longer content. Browser storage remembers your
choices across updates and reloads. A wider table scrolls inside Activity.
Expanded event details stay open when live rows arrive.

The table displays up to 500 rows and reads the last 2 MB of the selected journal. These display
limits do not truncate or remove the execution records on disk.

### Pausing and shutdown

**Pause** requests a pause at the next safe request boundary. It does not cancel
an in-flight API request or shell command. The **Host** records returned tool
results before pausing, so resuming does not repeat completed tools. A pending
human question is released with an `unavailable` result. If the model finishes
the run first, its normal completion takes precedence.

Closing a browser tab does not stop the **Host**. To shut down the panel, press
Ctrl+C in its terminal. The **Host** requests a pause, waits for current work to
finish, and exits. Save configuration edits and wait for queued messages to be delivered before
shutting down if you want to use them.

## Activity events

Each event names something the Host observed or did. You can search this section
using the exact name shown in Activity, such as `api_request` or `api_response`.
Expand a row in the GUI to see its fields.

An API request asks the model what to do next. In graph mode, its response contains
a graph exchange frame. The Host saves the edits and any selected action's result
before completing the cycle. The next cycle receives the saved graph in fresh
context. Rejected proposals and API retries can require more than one request.

In native mode, a response can contain text or function-tool calls. Several
requests and tool calls can belong to one cycle, until a graph update or
`finish_cycle` ends it. In either mode, a run can contain several cycles; look for
`cycle_finished` to identify their boundaries.

### Common fields and identifiers

Saved events are written to `events.jsonl` in the order they occur. Activity shows
newest rows first, so read from bottom to top to follow a sequence forward.

| Field | Meaning |
| --- | --- |
| `event` | Event type, using the names below |
| `time` | Unix timestamp in seconds; Activity displays it in your local time |
| `cycle` | Cycle number within this invocation, when applicable |
| `call` | API-attempt number within this invocation; retries also receive a new number |
| `calls` | Total API attempts so far, including failed attempts and retries |
| `revision` | Saved graph revision associated with this event |

A native tool's `call_id` identifies that tool call. It is different from the
API-attempt number in `call`. Match `tool.call_id` in `tool_requested` to
`call_id` in `tool_result`. Events using `source_call_id` refer to that same tool
call. Human messages and requests have separate `message_id` and `request_id`
identifiers.

Live GUI events also carry a `sequence` number assigned by the panel. It orders
its in-memory observations; it is not a saved journal field or a graph revision.

### Run and cycle lifecycle

| Event | What it means | Fields to inspect |
| --- | --- | --- |
| `configuration` | Records the settings and System instructions selected for this invocation | `model`, `base_url`, `local`, `worker_user`, `home`, `state_dir`, `workspace`, `invocation_id`, `resume_source`, `instructions`, `config` |
| `state_ready` | The Host has prepared or validated the working graph for a fresh run. This can reuse existing state; it does not necessarily create a revision. It is omitted when resuming a paused run. | `revision`, `invocation_id` |
| `started` | The execution loop is beginning, including when resuming | `execution_policy` in graph mode; `limits`, `retry_policy` in native mode |
| `cycle_started` | A fresh cycle receives the saved graph without the preceding cycle's conversation | `cycle`, `revision`, `graph` |
| `cycle_resumed` | An eligible paused conversation is restored | `cycle`, `revision`, `graph`, `source`, `previous_cycle`, `previous_calls` |
| `cycle_finished` | A graph exchange completed, or a native cycle ended through a save, observed revision change, or `finish_cycle` | `cycle`, `revision`, `summary`, `continue_running`, `cause`; graph mode also records `directive` |
| `paused` | The cycle has unfinished work and execution is pausing | `reason`, `cycle`, `calls`, `total_tokens` |
| `stopped` | The model selected stop or wait; native mode also uses this event when its cycle ceiling ends the invocation | `reason`, `calls` |
| `interrupted` | The Host caught a keyboard interruption during execution | No additional fields beyond `event` and `time` |
| `record_retention_warning` | Final record bookkeeping or cleanup failed; the run outcome is unchanged | `warning` |

`continue_running: true` in `cycle_finished` requests another fresh cycle; the
Operator's limits still apply. Graph mode records `paused` with `reason: "cycle_limit"`
when that ceiling prevents continuation; native mode records `stopped`.

Cycle and API-attempt numbering restart for each invocation. On resume, `source`
identifies the earlier records directory. Native mode also records `previous_cycle`
and `previous_calls` from that checkpoint.

See [Completed and paused cycles](#completed-and-paused-cycles) for stopping
reasons and which pauses can be resumed. `interrupted` is not a supported pause;
inspect its records before deciding how to continue.

### API requests and retries

| Event | What it means | Fields to inspect |
| --- | --- | --- |
| `api_request` | Records the request body immediately before the Host calls the API, after limit checks and any required delay | `cycle`, `call`, `input_bytes`, `request` |
| `api_response` | The provider returned a response. The Host records it before checking its status and interpreting the graph frame or native tool calls. | `cycle`, `call`, `response.status`, `response.output`, `response.usage` |
| `api_error` | The API attempt raised an exception | `cycle`, `call`, `error_type`, `status_code`, `retryable`, and available `request_id`, `error_code`, `error_param`, `error_message` |
| `api_retry_scheduled` | The Host scheduled a retry after an eligible API error | `cycle`, `call`, `retry`, `delay_seconds` |

Expand an `api_error` row to see the provider's request ID, error code, parameter,
and message when available. These details can help identify a rejected input or
correlate an error with provider support. Messages are limited to 2,048 characters;
the other diagnostic fields are limited to 256 characters. The Host redacts known
credentials and common credential formats and omits raw SDK exception text and
HTTP headers. Provider messages can still quote request content, so keep execution
records private. Missing fields mean the provider supplied no usable value.

Expand an `api_request` row to see `request`, the body passed to the Responses
API. The collapsed row identifies its model, call number, and input size.

| Request field | What you can learn from it |
| --- | --- |
| `model` | Which model receives this request |
| `instructions` | The System instructions supplied for this invocation |
| `input` | The input sent on this attempt: normally the complete graph and revision receipt in graph mode; native mode also carries the current cycle’s conversation, tool results, and added human or reflection messages |
| `tools` | Native function-tool definitions and argument schemas; omitted in graph mode |
| `max_output_tokens` | The configured output-token allowance for the response |
| `reasoning` | Reasoning settings when configured; otherwise omitted |
| `parallel_tool_calls` | Set to `false` in native mode; omitted in graph mode |
| `store` | Whether provider-side response storage is requested; the Host sets this to `false` |
| `include` | Additional response fields requested by the Host, including encrypted reasoning content for continuation |

This records the SDK request body, not HTTP headers or credentials. The configured
API endpoint is recorded in the invocation's `configuration` event. Each attempt,
including a retry, has its own request event; repeated context increases record
size. [Execution-record retention](#execution-record-retention) controls how many
invocation directories you keep.

The response object can also contain `instructions` and other request settings.
Those fields describe the request; the model's generated items are under
`response.output`.

`api_response` does not mean the task or cycle is finished. Even
`response.status: "completed"` describes that API response; its output may ask
the Host to run tools. A response with another status can be followed by a
`paused` event with `reason: "incomplete_response"`.

`input_bytes` measures the Host's serialized instructions, conversation, and tool
definitions for its input-size check. It is not a token count. `response.usage`
contains provider-reported usage; the token total shown in Activity is not simply
the length of the model's visible answer.

`retryable: true` classifies an error; it does not guarantee a retry. Retry settings
and call limits determine whether another attempt is possible.
`api_retry_scheduled.call` identifies the failed attempt; the next
`api_request` has a new `call` number. The retry repeats the request without
rerunning completed tools. See [API retries](#api-retries) for the delay policy.

### Tools, graph saves, and reflection

Graph mode adds these events. `tool_requested` and `tool_result` describe Host execution of a graph-selected action; `source: "graph"` distinguishes it from a native function call.

| Event | What it means | Fields to inspect |
| --- | --- | --- |
| `frame_submitted` | The Host parsed and materialized a frame before transaction validation | `frame`, `execution`, `bound_revision` |
| `proposal_rejected` | Validation rejected a proposal without starting an action; correction is possible | `cycle`, `error` |
| `exchange_commit` | A graph-exchange revision was saved | `revision`, `parent`, `origin` |
| `exchange_result` | An action outcome was durably recorded in the transaction ledger | `execution`, `status`, `revision` |
| `graph_input_delivered` | Queued human input was committed before the next request | `cycle`, `revision` |
| `exchange_error` | Exchange recovery or persistence could not complete safely | `error_type` |

The native-mode events below retain their existing meanings.

For `update_state`, the Host records its revision precondition as
`tool_requested.expected_revision`. The original model arguments stay unchanged
in `tool.arguments`.

| Event | What it means | Fields to inspect |
| --- | --- | --- |
| `tool_requested` | The Host is about to process one tool call from the model's response | `cycle`, `tool.name`, `tool.call_id`, `tool.arguments`; `expected_revision` for graph saves |
| `tool_result` | The Host produced a success or error response for that tool call | `cycle`, `call_id`, `duration_seconds`, `result` |
| `reflection_queued` | The Host appended the model's self-authored reflection prompt after resolving the response's tool calls | `cycle`, `source_call_id`, `role`, `prompt`, `authored_by` |

`tool.arguments` is a JSON string. The outer `tool_result.result` is the tool
response envelope:

- `result.ok: true` means the handler returned normally. Its returned fields are
  inside `result.result`.
- `result.ok: false` means the handler raised an error. Read `result.error`.

`duration_seconds` measures tool processing time, including any wait for human
input; it does not include the preceding model request.

A normal return can still report a shell command's nonzero exit code, a human
request timeout, or unavailable input. Check the tool's returned fields as well
as `ok`. Each tool's entry in [Tools](#tools) explains those fields.

In native mode there is no separate graph-saved event. Look for a successful `tool_result` whose
matching `tool_requested` names `update_state`. Its returned
`result.result.revision` identifies the activated revision. A `read_state` result
also includes a revision, but does not mean the model saved a change.

`reflection_queued` records the prompt and role appended to the conversation for
the next request.
It does not make a separate API call: look for the following `api_request` and
`api_response`. A pause may occur before that request. See [reflect](#reflect)
for the tool's behavior.

### Human communication

| Event | What it means | Fields to inspect |
| --- | --- | --- |
| `human_request` | The model's `request_message` call has been recorded before waiting for your answer | `cycle`, `source_call_id`, `request_id`, `message` |
| `human_reply_received` | An answer to that request has been accepted | `cycle`, `request_id`, `message_id`, `answer` |
| `human_message_delivered` | Queued human input has been saved in the graph, or added to the native conversation, for the next API request | `cycle`, `message_id`, `text` |
| `message_sent` | The Host durably accepted a model message from `send_message` | `cycle`, `source_call_id`, `message_id`, `message`, `reply_to` |
| `message_output_unavailable` | The message was accepted, but writing it to the output destination failed | `message_id` |

`message_sent` means accepted by the Host, not read by a human. `reply_to` is
`null` for an independent message or identifies human input the model is answering.

A queued message can appear in Conversation before `human_message_delivered`.
That event means it has been prepared for the next request; it is not a provider
acknowledgement. An input-size check can still pause execution before sending it.

A requested answer is recorded in the action result and, in graph mode, saved
into the graph. It does not also need a `human_message_delivered` event. A timeout or unavailable input produces
no `human_reply_received`; inspect the request's `tool_result` for its status.

### GUI notices and console summaries

| Event | Where it appears | What it means |
| --- | --- | --- |
| `host_notice` | Live GUI Activity | A Host diagnostic or notice, with its text in `text` |
| `server_started` | Server startup with `--serve --json` | Connection descriptor with `url`, `api_url`, `token`, `bind`, and `port`; see the [Host API](api.md) |
| `result` | JSON console output with `--verbose --json` | Final invocation summary, with `status`, `reason`, `calls`, `cycles`, `home`, and `records`; interruption summaries omit `cycles` |

These event types are not written to `events.jsonl`. A `host_notice` can
include startup information, an error, or a final status. It is not a model
message or a tool result. The console-only `result` summarizes the invocation;
ordinary `run --json` output provides the summary without an event label.

### Example: an action followed by assessment and stopping

This successful graph-mode run executes one command. The next cycle receives its
actual result, saves an assessment, and stops:

```text
configuration
state_ready
started
cycle_started
api_request             call 1
api_response            frame selects a shell action
frame_submitted
exchange_commit         graph edits saved
  tool_requested        shell
  tool_result           actual command outcome
exchange_commit         outcome saved in the graph
exchange_result
cycle_finished          continue_running: true
cycle_started
api_request             call 2, with the complete result-bearing graph
api_response            frame saves an assessment and selects stop
frame_submitted
exchange_commit         assessment and stop directive saved
cycle_finished          continue_running: false
stopped                 reason: model_requested_stop
```

The assessment appears in the model’s graph edits; it has no separate reflection
event. Rejections, retries, and human input can add events to this sequence.
Native mode instead records the model’s function calls through `tool_requested`
and `tool_result`, including `update_state` when it saves the graph.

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
| `init` | Prepare **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** input files for you to review before running the instance |
| `run` | Start from the saved graph, create it from the starting graph on the first run, or resume a supported pause |
| `runs` | List saved invocation records as JSON without starting a worker or model |
| `summary` | Summarize one invocation’s outcomes, API attempts, tools, and cycles as JSON |
| `events` | Read and filter saved journal events as JSON Lines |
| `inspect` | Print the current saved **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** and revision metadata as JSON |
| `migrate` | Explicitly convert legacy state with an editable bootstrap command to graph-only state |
| `adopt-system-graph` | Install graph-form **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** for an existing graph-only instance |

### `init`

```bash
bootstrap-graph init --local --home .bootstrap
```

The `init` command prepares four **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** input files: `bootstrap.md`,
`system.ttl`, `initial-graph.ttl`, and `runtime.toml`. It creates missing files
and leaves existing ones in place. If you supply `--config`, that configuration
file is used directly rather than copied into the instance directory.

You do not need an API key for this step. The command does not call the model or
create the working **Process graph**. The first run creates that graph and begins
calling the model. The [instance files](#instance-files) section explains each
file's role.

Before the first `run`, you should review the inputs. You can select the model
and limits in `runtime.toml` and set the initial purpose with `init --purpose`.
The default purpose asks the model to investigate how its graph can support
continued inquiry. You can provide alternative inputs with the `--graph` argument
for a worker-readable starting graph, `--system-graph` for a **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)**, or
`--instructions` for legacy Markdown instructions. Existing starting copies are not overwritten.

You can choose a different home directory to create an independent instance:

```bash
bootstrap-graph init --local --home .instances/inquiry-01
```

For separate-user setup, you can choose the account when preparing a new configuration:

```bash
bootstrap-graph init --home /srv/bootstrap-graph/example --worker-user bootstrap-worker
```

Run this as the protected Host account (root) after creating the worker account.
Initialization creates missing state/work directories that are direct children of
its root-owned, non-writable instance home, then assigns those new directories to
the worker. It does not change ownership of existing directories or provision
custom external paths. If an existing configuration selects a different account,
edit that configuration explicitly rather than overriding it with this argument.

### `run`

After setting the environment variable named by `api_key_env`, normally
`OPENAI_API_KEY`, you can start the instance with:

```bash
bootstrap-graph run --local --home .bootstrap --verbose
```

After you have used `init` and reviewed the files, `run` loads the
**[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** and configuration and begins making model requests.
On the first run, it creates the working **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** from `initial-graph.ttl`.
Later normal runs start fresh context from the saved graph. Editing the starting
file does not replace that saved graph.
Changes to the instance’s **System instructions** take effect on the next fresh
invocation; resuming a paused run restores that run’s original instructions.

If required configuration or instruction files are missing, the command reports
an error rather than recreating them. You can use `init` to prepare missing inputs.

`--workspace` selects the shell working directory. `--state-dir` and `--log-dir`
select storage locations. To continue an unfinished cycle instead of starting
fresh, you can provide the paused run’s records directory with `--resume`:

```bash
bootstrap-graph run --local --home .bootstrap \
  --resume ".bootstrap/records/<invocation>"
```

You need to replace the example records path with the path printed by the paused
run. Resume restores the original instructions and completed tool results.
The [completed and paused cycles](#completed-and-paused-cycles) section explains
which pauses you can resume. You cannot combine `--system-graph` with `--resume`.

### `inspect`

```bash
bootstrap-graph inspect --local --home .bootstrap
```

You can use `inspect` to read the saved graph, its revision details, and its file
locations as JSON. The working graph must already exist; `init` alone prepares
only the input files. This command does not call the model or print execution logs.
You can select a different state directory with `--state-dir`. If you supply
`--workspace`, the returned workspace location reflects that choice.

### Inspect invocation records

You can inspect saved activity without an API key, a worker account, or a running
server. These commands read records without changing the instance.

```bash
bootstrap-graph runs --home .bootstrap --json
bootstrap-graph summary --home .bootstrap --record INVOCATION_NAME --json
bootstrap-graph events --home .bootstrap --cycle 2 --tool reflect --json
bootstrap-graph events --home .bootstrap --event api_request --limit 1 --json
```

`runs` returns an array, ordered by directory name from newest to oldest. Each
entry contains `name`, `path`, `created_at`, stored `status`, and `resumable`.
The resume flag identifies a candidate; the Host still checks eligibility before
resuming. Stored status does not prove that a process is currently active.

`summary` and `events` use the most recent invocation unless you choose one with
`--record NAME_OR_PATH`. The name or path must belong to the instance’s records.
A summary includes `record`, `event_counts`, `tool_counts`, `api_attempts`,
`cycles`, `revisions`, `failed_tools`, and `last_outcome`. These are recomputed
from saved events; they do not assess factual accuracy or graph reasoning.

`events` prints complete journal objects, one per line, in their original order.
You can select a cycle with `--cycle`, repeat `--event` to include several event
types, or repeat `--tool` to include several tools. Different filter groups are
combined: `--cycle 2 --tool reflect` selects reflection events from cycle two.
Tool filters match native tool calls or graph actions to results and related events, including
answers linked to a human request and failed delivery notices. They do not
attribute neighboring API requests to a tool. Repeated filters accumulate even
when you place some options before the command name and others after it.

`--limit N` selects the newest N records for `runs`, or the last N matching events
for `events`; zero, the default, leaves the result unlimited. Event output stays
in chronological journal order. An incomplete final line is skipped while a run
is writing; a malformed complete line produces an error.

All three commands use `log_dir` from the selected configuration. A relative
`log_dir` is resolved beside that configuration file. Without `log_dir`, records
come from `<home>/records`, even when you select another configuration with
`--config`. You can also specify `--log-dir` directly to inspect records when the
configuration needs repair. An unreadable records directory, or a path that is
not a directory, produces an error rather than an empty result. A shared log
directory includes only records whose ownership metadata matches the selected
instance. The instance’s own `records` directory also accepts legacy
records and records saved before a relocation.

Successful inspection output is always JSON or JSON Lines. Adding `--json` also
makes argument and operational errors machine-readable. You can use command-specific
help, for example `bootstrap-graph events --help`, to see its options.

You can pipe these results into `jq`. In Bash, `pipefail` ensures a failed CLI
command is not hidden by a successful filter:

```bash
set -o pipefail
bootstrap-graph runs --home .bootstrap --json | jq '.[] | {name, status, resumable}'
bootstrap-graph summary --home .bootstrap --json | jq '{api_attempts, failed_tools, last_outcome}'
bootstrap-graph events --home .bootstrap --event tool_result --json | jq 'select(.result.ok == false)'
```

For live control and message exchange, an agent can use the [Host API](api.md).
Direct CLI runs remain non-interactive; inspection commands do not attach to or
control an independently running Host.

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

Before changing files, the **Host** records the planned migration in
`.migration.json`. If the operation is interrupted or its outcome cannot be
confirmed, `init` and `run` stay blocked. You can rerun the same `migrate` command
to check what happened:

- If the graph revision was saved, the new instructions are kept.
- If it was not saved, the previous instructions are restored and you are asked
  to retry.
- If the current state matches neither outcome, execution stays blocked so you
  can inspect the instance.

You need to keep `.migration.json` until recovery is resolved; deleting it would
bypass the information the **Host** needs to recover safely.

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

The table below shows which commands use each argument. The command-line parser
accepts some arguments even when the selected command does not use them; those
arguments have no effect. The combinations listed after the table are rejected.

| Argument | Default | Effect and relevant commands |
| --- | --- | --- |
| `-h`, `--help` | Not set | Show command usage and available options, then exit |
| `--serve` | Off | Start the control panel server instead of a CLI command |
| `--port NUMBER` | `0` (available port) | Select the control panel port; requires `--serve` |
| `--open` | Off | Open the panel in a browser; requires `--serve` |
| `--browse-root PATH` | Remembered root, then Host launch directory | Set the initial sidebar tree root to an existing directory; requires `--serve` |
| `--bind ADDRESS` | `127.0.0.1` | Listening IPv4 or IPv6 address; requires `--serve` |
| `--home PATH` | CLI: `.bootstrap`; GUI: none | Instance home; optionally selects a directory with `--serve` |
| `--config PATH` | `<home>/runtime.toml` | Select an **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** configuration file directly; all commands; explicit files must exist and are not copied |
| `--worker-user` | None | Preselect an existing worker account for new configuration with `init` or `--serve`; existing configuration is preserved |
| `--local` | Not set | Run worker operations as the current user; refuses root and cannot be combined with configured `worker_user` |
| `--purpose TEXT` | Starting graph’s purpose | Set the initial `q:Purpose` description with `init` only; requires no existing seed or active state |
| `--graph PATH` | See [starting graph selection](#starting-graph-selection) | External initial **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** for `init` only, used when the starting copy is missing; read as the worker |
| `--system-graph PATH` | See [instruction selection](#instruction-selection) | Explicit **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** for `init`, `run`, or `adopt-system-graph` |
| `--instructions PATH` | Existing legacy file when selected | Explicit legacy Markdown instructions for `init`, `run`, or `migrate` |
| `--entry-point IRI` | Required for `migrate` | Absolute IRI of the existing operation to use after legacy migration; only `migrate` |
| `--workspace PATH` | Configured `workspace`, otherwise `<home>/work` | Shell working directory for `run`; workspace location metadata for `inspect` |
| `--state-dir PATH` | `<home>/state` | State location for `run`, `inspect`, `migrate`, and `adopt-system-graph`; there is no equivalent TOML setting |
| `--log-dir PATH` | Configured `log_dir`, otherwise `<home>/records` | Records parent directory for `run`, `runs`, `summary`, and `events` |
| `--resume PATH` | Not set | Records directory for a supported pause; only `run` |
| `--record` | Most recent | Invocation name or path for `summary` and `events` |
| `--cycle` | All | Positive cycle number for `events` |
| `--event` | All | Event type for `events`; repeat to include several |
| `--tool` | All | Native tool or graph action name for `events`; repeat to include several |
| `--limit` | `0` | Maximum records for `runs` or last matching events for `events`; `0` is unlimited |
| `--verbose` | Off | Live progress for `run`; readable text on stderr, or full JSON events on stdout with `--json` |
| `--json` | Off | Machine-readable errors; for `run`, final JSON or live events with `--verbose`; for `--serve`, one JSON connection descriptor |

`--serve` accepts `--home`, `--local`, `--bind`, `--port`, `--browse-root`,
`--open`, `--worker-user`, and `--json`; it cannot be
combined with a command or other command-specific options.

`--instructions` and `--system-graph` are mutually exclusive. `migrate` requires
both `--entry-point` and `--instructions`. `--entry-point` is rejected outside
`migrate`. `--system-graph` is rejected outside `init`, `run`, and
`adopt-system-graph`, and with `--resume`. `adopt-system-graph` rejects
`--instructions`. Without `--local`, a configured non-root `worker_user` and a
root **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** are required.

### Paths and precedence

Relative paths on the command line start from the directory where you run the
command. Relative `workspace` and `log_dir` paths in `runtime.toml` start from
that configuration file's directory. For example, `workspace = "work"` in
`/tmp/settings.toml` selects `/tmp/work`, even if your instance lives elsewhere.

You can override the configured workspace or records location with `--workspace`
or `--log-dir`. If you choose a different state location with `--state-dir`, you
need to supply that argument again on later commands that use the same state.

For example:

```bash
bootstrap-graph init --local --home .instances/another \
  --system-graph system.ttl --graph graph.ttl
bootstrap-graph run --local --home .instances/another --workspace /path/to/project
```

### Starting graph selection

If `<home>/initial-graph.ttl` already exists, `init` leaves it in place. Otherwise,
it chooses a starting graph in this order:

1. The file you supply with `--graph`.
2. A `graph.ttl` file in your current working directory.
3. The default bundled with the package.

The worker reads and validates an external graph before the
**[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** saves the starting copy. A base declaration keeps relative RDF
links pointing to the same locations as in the original file.

The `run` command uses the existing working graph whenever one is available. On
the first run, it needs the reviewed `<home>/initial-graph.ttl` instead; the worker
validates that file before creating state. You choose external starting graphs
during `init`, not with `run`. Once working state exists, a missing starting file
does not prevent execution, and `run` does not recreate it.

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

The `--purpose` argument sets the `rdfs:comment` on `urn:bootstrap:Purpose` in the
starting graph and leaves its other properties unchanged. Your text is stored as
an RDF literal. If you supply a custom graph, it needs to contain that subject.
The model can revise the purpose later.

You can use this argument only during `init`, before `initial-graph.ttl` or working
state exists, including state selected with `--state-dir`. Empty text is rejected.
If you want to change the initial purpose after preparing the files, you can edit
`initial-graph.ttl` before the first run.

### Instruction selection

You can select an instruction source with `--system-graph` or `--instructions`.
During `init`, that source is copied into the instance if its corresponding file
is missing. Existing files are preserved. During `run`, the source is used for
that invocation without copying it into the instance.

Without either argument, the application first looks for `system.ttl` in the
instance home, then legacy `instructions.md` there. If neither exists, `init`
tries the following sources in order:

1. `system.ttl` in your current working directory.
2. Legacy `instructions.md` in that directory.
3. The bundled `system.ttl`.

A System graph also needs `bootstrap.md` in the instance home. The `init` command
creates that file from the package if it is missing; a `bootstrap.md` in your
working directory does not override it. The `run` command requires prepared
**[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** and does not fall back to local or bundled files.
An invalid file or broken link produces an error.

If you want to replace the instance's **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** for future runs, you can use
`adopt-system-graph`. See [System and Process instructions](#system-and-process-instructions)
for how these files enter the model's context.

## Configuration

Each instance normally uses `<home>/runtime.toml`. When configuration is missing,
`init` copies a local `runtime.example.toml` if available, otherwise the packaged
default. An explicit `--config` is used directly and must
exist. `run`, including resume, requires an existing configuration rather than
creating one.

Before running an instance, you should review its `runtime.toml`. The bundled
[runtime.example.toml](../src/bootstrap_graph/templates/runtime.example.toml)
provides starting settings, including a model and reasoning effort.

**The example's settings differ from some built-in defaults.** It selects graph exchange, 32 cycles, 64 calls per invocation, ten calls per cycle, an 8,192-token output limit, and a two-second interval. The defaults in the tables below apply only when
you leave a setting out of your configuration.

### Host settings

These settings belong at the top level of `runtime.toml`, before `[limits]`.

| Setting | Type | Built-in default | Purpose and accepted values |
| --- | --- | --- | --- |
| `execution_protocol` | string | `"native"` when omitted | `"graph"` uses graph submissions and fresh result-bearing context; `"native"` uses function tools. The bundled starting configuration selects `"graph"`. Match the System and Process instructions to the selected protocol |
| `model` | string | Required for `run` | Model identifier understood by the selected service; must match the original model when resuming |
| `base_url` | string | `OPENAI_BASE_URL`, otherwise `https://api.openai.com/v1` | HTTP(S) API base URL; its Responses endpoint and request options must be compatible; must match when resuming |
| `api_key_env` | string | `"OPENAI_API_KEY"` | Name of the environment variable containing the credential; put the key in the environment, not this file |
| `reasoning_effort` | string | Omitted from the API request | Reasoning effort sent to the service; supported values depend on the selected model |
| `reflection_roles` | array of strings | `["user"]` | Nonempty, duplicate-free list of roles allowed for native-mode `reflect`: `user`, `assistant`, `developer`, or `system`; the tool schema exposes this list |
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

In native mode, `reflect` uses ordinary model requests and the same limits. If you allow the
`system` or `developer` role, the model can submit its own prompts under that role,
which may affect how instructions are interpreted. The selected provider and model
need to support the role. The [`reflect`](#reflect) section explains message order
and how the model can recognize its own prompts.

### API endpoint

You can choose a different Responses API service by setting `base_url` in
`runtime.toml`, before `[limits]`. This setting takes precedence over
`OPENAI_BASE_URL` in the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** environment. Without either setting, the application
uses `https://api.openai.com/v1`.

The URL needs an `http` or `https` scheme and a hostname. It cannot contain a
username, password, query string, or fragment. You supply credentials through the
environment variable named by `api_key_env`, not in the URL. The application
normalizes hostname case, standard ports, and trailing slashes when recording
and comparing endpoints. It keeps path capitalization unchanged.

For example, an OpenRouter configuration can begin with:

```toml
base_url = "https://openrouter.ai/api/v1"
api_key_env = "OPENROUTER_API_KEY"
model = "openai/gpt-4o-mini"
```

You need to set `OPENROUTER_API_KEY` in the environment where you start the **Host**
and choose a model available to your account. If you started with the bundled
configuration, remove `reasoning_effort` unless the selected model supports it.
Your other settings, including call limits, can remain in the same file.

The service needs a compatible **Responses API** that accepts System instructions,
text output, and the configured request options. Native mode additionally needs
function tools and any allowed reflection roles. The application calls
`<base_url>/responses` and sends `store: false`; Chat Completions compatibility
alone is not sufficient. Reasoning settings and message-role support can vary
by model.

OpenRouter [documents a stateless Responses API](https://openrouter.ai/docs/api_reference/responses/overview).

Each run records the resolved `base_url` in its configuration event. A paused
conversation can be resumed only with the same endpoint and model. You can
rotate the API key without changing the endpoint. A pause without a recorded
endpoint needs a fresh run instead, because its original destination is unknown.

### Revision retention

You can configure this setting in `runtime.toml`, before `[limits]`:

```toml
max_revisions = 0  # Unlimited; use a positive count to prune.
```

By default, every saved graph revision is kept. You can set `max_revisions` to a
positive number to keep fewer revisions. For example, `20` keeps the current
revision and up to 19 earlier revisions in its history.

After each successful save, the worker follows the revisions' parent links to
choose which to keep, rather than relying on file timestamps. It removes older
generated revision directories while holding the state lock, so cleanup cannot
run alongside another state operation. Setting the value to `0` disables cleanup.
A changed limit takes effect on the next save, not when you read the graph.
Increasing the limit cannot restore revisions already deleted.

Deleted revisions are no longer available for recovery, and their `graph_path`
links will stop working. A retained revision's `parent` can still name a revision
that has been deleted. The model can keep important history in its graph or
workspace independently of these snapshots.

This limit applies to the number of saved revisions, not their combined size.
It does not remove content from the current graph, workspace files, or
**[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** execution records.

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

Some records are protected even if keeping them exceeds the limit: the current
invocation, its direct resume source, and active invocations with their resume
sources. Records for other instances and directories without valid **Host**-owned
`record.json` metadata are also left alone. You need to review interrupted or
unidentified records yourself.

Deleting a paused invocation's records removes the information needed to resume
it. Record cleanup never removes graph revisions or workspace files.

Cleanup failures are printed as warnings and recorded in the current invocation
when possible. They do not change whether the run stopped or paused. Both retention
settings limit archive counts rather than disk usage, and neither changes explicit
values already stored in an instance’s configuration.

### `[limits]`

These settings go under `[limits]` in `runtime.toml`. They control how much work
one invocation can do, how large its requests can be, and how long human input
waits before typing begins.

| Setting | Type | Built-in default | Purpose and accepted values |
| --- | --- | --- | --- |
| `max_cycles` | integer | `1` | Positive maximum number of cycles started per invocation, including a resumed cycle; the model may stop sooner |
| `max_calls` | integer | `20` | Positive maximum number of model requests across the invocation |
| `max_calls_per_cycle` | integer | `12` | Positive maximum number of model requests within one cycle before pausing |
| `min_call_interval` | number | `1.0` | Nonnegative, finite seconds between the starts of model requests within an invocation |
| `max_output_tokens` | integer | `4096` | Positive output-token limit supplied to the API for each model request |
| `max_input_bytes` | integer | `1000000` | Positive limit on the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)**’s UTF-8 JSON size calculation for instructions, conversation, and tool definitions before a model request |
| `human_timeout` | number | `0.0` | GUI/API requests: seconds to wait for typing to begin; `0` waits without a timer; typing suspends the timer. Direct CLI requests return `unavailable` immediately |

A call means one API attempt. In graph mode, an accepted submission completes
the cycle after its selected action’s result is saved. Correction attempts and API
retries can require additional calls within that cycle. Native mode can make
several tool calls before completing a cycle. `max_cycles` sets an upper limit, and the model may
choose to stop sooner.

Before each request, the **Host** measures the complete API request body as
UTF-8 JSON, including instructions, input messages, and any native tool definitions. If that size exceeds `max_input_bytes`, the
run pauses. This byte limit is separate from the model's token-based context
limit; increasing it does not increase the model's capacity.

Every API attempt, including a retry, counts toward `max_calls` and
`max_calls_per_cycle`. SDK automatic retries are disabled; the **Host** manages
them so every attempt is visible and counted. These settings limit requests and
tokens rather than dollars; provider pricing also affects your spending.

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

The application reads configuration and **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** when a run starts.
It does not reload them between calls or cycles. Your edits to instance files
apply to the next fresh run. Editing a package template affects future copies,
not files already prepared for an instance.

Resuming a pause restores the original instructions and conversation, but uses
the current configuration for subsequent requests and tools. Each invocation,
including a resume, has a new call and cycle allowance. The resumed cycle counts
toward its new `max_cycles`, and the minimum call interval starts afresh.
Completed tools are not run again.

## Graph exchange

New instances use the **Graph Exchange Protocol**, selected by `execution_protocol = "graph"`. The model submits one plain-text frame containing Turtle edits and a literal body, which may be empty. It does not call native function tools. The [fixed exchange contract](../src/bootstrap_graph/templates/exchange.md) is appended to the System instructions and describes the exact format.

```text
Edit: set
x:Round x:directive x:execute ;
    x:action "shell" ;
    x:result q:DirectoryListing .
---BOOTSTRAP-BODY---
ls -la
```

This example lists the worker’s current directory. It uses `x:` and `q:` from
the supplied Process graph: `x:` is `urn:bootstrap:exchange:` and `q:` is
`urn:bootstrap:`. The Host saves these edits, runs `ls -la`, and records its
actual outcome at `q:DirectoryListing`. The next cycle receives the updated
graph with that result linked through `x:Round x:latestResult`.

A frame begins with one `Edit:` line, followed by Turtle edits and a complete
`---BOOTSTRAP-BODY---` boundary line. It contains no Markdown fences or introductory
prose. That boundary separates the Turtle section from the body. Everything after it is literal body text, including whitespace and further boundary lines. The body has no closing delimiter and needs no Turtle or JSON escaping; the command still follows its own language’s syntax.

### Graph edits

| Mode | Effect |
| --- | --- |
| `set` | Replace the values of each supplied subject/property pair; leave other pairs unchanged |
| `add` | Add the supplied triples |
| `remove` | Remove exact existing triples; a missing triple is an error |
| `patch` | Remove triples before a complete `---BOOTSTRAP-ADD---` line, then add triples after it |
| `replace` | Replace the entire Process graph, including its entry point and procedures |

Selective edits inherit prefixes from the graph supplied to that model request. An explicit declaration overrides a binding within its edit; patch sections inherit independently. Replacement graphs declare their own prefixes. Relative IRIs use the supplied graph’s base. The Host validates the complete graph before saving or starting an action, and never rebases an edit onto unseen state.

Stable presentation keeps existing named subject blocks in order and appends new blocks. Formatting may be normalized. Selective edits require a graph without anonymous nodes; use replacement when blank nodes are present or needed.

### Directives and actions

Use the namespace `x: <urn:bootstrap:exchange:>`. Exactly one `x:Round x:directive` chooses the next step:

| Directive | Effect |
| --- | --- |
| `x:execute` | Save graph edits, perform one action, and save its actual result before fresh context |
| `x:continue` | Save graph edits and start fresh context without an external action |
| `x:stop` | Save graph edits and end the invocation |
| `x:wait` | Save graph edits and end with waiting status; a later Start and new input continue the instance |

Execute requires one literal `x:action` and one IRI `x:result` directly on `x:Round`. The result cannot be `x:Round` itself. Other directives require an empty body and no active action fields.

| Action | Turtle fields on `x:Round` | Literal body |
| --- | --- | --- |
| `"shell"` | `x:result` | Command to run under the worker identity |
| `"read_file"` | `x:result`, string `x:path` relative to the workspace | Empty |
| `"send_message"` | `x:result`, optional string `x:replyTo` identifying delivered human input | Message to send without waiting |
| `"request_message"` | `x:result` | Question to ask and wait for through the GUI/API |

The shell has the same permissions and output/time limits as [native shell execution](#shell). File reads are bounded to at most 16,000 bytes and report truncation. Direct CLI questions return `unavailable`; GUI/API clients can answer them. A wait directive is different from requesting a message: it ends the run rather than holding a question open.

### Actual results and human input

The Host consumes active request fields and links `x:Round x:latestResult` to the named result resource. It records the action, executed command/path/message, working directory, Host execution ticket, status, and available outcome fields. A shell result includes `x:exitCode`, `x:stdout`, `x:stderr`, `x:timedOut`, `x:stdoutTruncated`, and `x:stderrTruncated`. A file result includes `x:content`, `x:bytes`, and `x:truncated`. Messaging results can include `x:messageId`, `x:requestId`, `x:replyTo`, `x:messageStatus`, and `x:answer`. `x:outcome` contains the complete serialized outcome; errors use `x:error` when available.

These literals are serialized by the Host. The model reads their decoded meaning and writes its next body as literal text. Reusing a result resource replaces its Host outcome fields while preserving other relationships. Distinct result resources retain distinct outcomes. The model decides how to link, retain, summarize, or prune them.

Queued human input enters the graph as a resource with `x:origin x:Human`, `x:identifier`, and `x:message`, with `x:replyTo` when applicable. Once delivered, the model can prune it; the Host does not reinsert old messages. The protected reply-ID store keeps references valid without retaining a conversation in context.

### Graph-linked workspace files

The model can keep detailed knowledge, evidence, and its own history in workspace
files, with descriptive links in the active **Process graph**. It chooses how to
organize that material. The graph should retain enough meaning and context to
identify which files are relevant to later work.

The starting instructions encourage dedicated file resources when separate
descriptions or relationships would help future work. Related files can share a
descriptive resource when that is sufficient; one resource per file is not required.

Workspace files persist between cycles, but their contents are not automatically
included in the next context. A link to a Turtle file does not merge that file into
the active graph. The model can create and edit files with shell actions and read
them with `read_file` or shell. `read_file` returns at most 16,000 bytes and reports
truncation; shell can inspect selected sections of larger files. Returned content
enters the graph as an action result, which the model can subsequently retain,
summarize, or prune. Private Host execution records remain separate from this
model-authored material.

### Restart and recovery

After an accepted execute or continue submission, the next cycle starts from
the complete saved graph and receipt when limits permit. Stop and wait submissions
save the edits and end the invocation. Rejected proposals can be corrected in the current context only when no mutation or action has started. Reflection remains an editable graph procedure. The Host does not emit
`reflection_queued` in graph mode. You can inspect the model’s `frame_submitted`
edits and saved graph for assessments connected to action results.

The Host keeps a small transaction ledger in `<home>/.graph-exchange/` so a restart can finish saving a known outcome without repeating its action. This is protected recovery metadata, not model memory. Invocation records retain the audit history. If an action was claimed but its outcome was not saved, the Host marks it uncertain and pauses rather than repeating it. Inspect uncertain effects before continuing.

Existing configurations without `execution_protocol` use native mode. To initialize a new native instance, choose `execution_protocol = "native"` in its configuration before `init`; the application selects matching bundled native templates when no input overrides are present. Changing the setting alone does not convert an existing graph or its instructions. A paused run must resume under its original protocol.

## Tools

This section documents `execution_protocol = "native"`. For the default graph mode, see [Graph exchange](#graph-exchange). Native function-tool definitions are sent separately to the API.

The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** supplies these seven tools through the Responses API function-calling interface.
The graphs guide their use; they do not define or replace their implementations.
`update_state` and `read_state` operate only on the editable **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**, not
the **Host**-owned `system.ttl`. Instruction priority and ownership are described in
[System and Process instructions](#system-and-process-instructions).
The authoritative schemas are in [tools.py](../src/bootstrap_graph/tools.py).

The examples below show the JSON arguments the model sends to each tool. They
are not commands for you to enter in a terminal. The API schema requires every
listed argument; an argument that allows `null` still needs to be included.
For `update_state`, `null` means no change is requested through that argument.
Additional arguments are not accepted.

- [`read_state`](#read_state): read the current graph and revision.
- [`update_state`](#update_state): save graph changes.
- [`shell`](#shell): execute a command in the worker workspace.
- [`request_message`](#request_message): request human input and wait.
- [`send_message`](#send_message): send a message without waiting.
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

A read checks that the saved graph is valid Turtle and meets the
[entry convention](#graph-entry-convention). If the saved state is missing,
unreadable, or invalid, the tool returns an error.

### `update_state`

This tool saves a new graph revision. The model supplies its edit and the reason
for saving it. The Host supplies the revision check automatically, using the graph
already provided to the model. The model does not need to copy a revision ID or
call `read_state` just to obtain one.

#### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `add_turtle` | string or null | Triples to add |
| `remove_turtle` | string or null | Exact existing triples to remove |
| `set_turtle` | string or null | Complete new values for each subject/property pair in these triples; replaces their old values |
| `graph_turtle` | string or null | Complete replacement graph, instead of the other edit modes |
| `reason` | string | Reason for saving this revision |

#### Returned fields

Returns the [shared state result](#shared-state-result) for the new revision.
`parent` identifies the revision that was active before this update, and
`locations.graph_path` points to the new snapshot.

#### Example

The following example adds a retained finding:

```json
{
  "add_turtle": "@prefix q: <urn:bootstrap:> . q:Continuation q:finding q:Finding01 . q:Finding01 q:description \"The inspected file contains three operations.\" .",
  "remove_turtle": null,
  "set_turtle": null,
  "graph_turtle": null,
  "reason": "Retain the inspected operation count"
}
```

To replace a summary without repeating its old text, you can use `set_turtle`:

```json
{
  "add_turtle": null,
  "remove_turtle": null,
  "set_turtle": "@prefix q: <urn:bootstrap:> . @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> . q:Continuation rdfs:comment \"The implementation is saved; verification is next.\" .",
  "graph_turtle": null,
  "reason": "Replace the continuation summary"
}
```

#### Errors and behavior

Choose one edit mode: an add/remove patch, `set_turtle`, or a complete graph
replacement. Do not combine the modes.
Each Turtle snippet needs its own prefix declarations. Relative RDF links use
the saved base IRI, which initially points to the original graph file's location.

For a patch, the tool removes the specified triples before adding new ones.
Adding a triple already in the graph leaves one copy. Trying to remove a triple
that is not there causes the update to fail.

With `set_turtle`, the worker replaces all existing values for each subject/property
pair named in the supplied triples. If a pair has no existing values, it adds the
new ones. Other pairs stay untouched. You can supply several new values for one
pair in the same call. This mode avoids copying long old values; it does not guess
which properties should change. Blank nodes cannot appear in the supplied set
triples. To remove values without replacing them, use an exact removal patch or
a complete graph replacement.

You can provide `graph_turtle` for a complete replacement; in that case,
`add_turtle`, `remove_turtle`, and `set_turtle` must be null. Blank nodes are
supported in complete replacements but rejected in patches and property sets
because their identifiers do not reliably identify nodes across parses.
RDFLib serialization can reorder and reformat patched graphs. Replacement text
retains its supplied layout, with a saved base declaration prepended where needed.

Every resulting graph must preserve the [entry convention](#graph-entry-convention).
To change the entry operation, retarget `q:Process q:entryPoint` and declare the
new operation and its procedure in the same update. Its name is not fixed.
The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** does not impose a path through the remaining operations.

The tool saves the graph and its metadata in a new revision directory, then
switches the `current` link to that revision in one step. The previous revision
stays active until the new one is ready. Older revisions are kept according to
the [retention setting](#revision-retention).

A successful save ends the current cycle and requests fresh context from the
committed graph. Batch related edits in one call and include needed findings and
the next action. Send `update_state` as the final tool call in its response;
later calls are recorded as errors without being executed. Do not combine it
with `reflect` or `finish_cycle`.

The full save result remains in the execution journal. The next cycle receives
the updated graph and a compact receipt instead of the old conversation. The
receipt is a user-message JSON object with `type: "graph_revision"`, `revision`,
`status`, and `reason`. Status is `saved` for an acknowledged save, `loaded` for
a committed revision loaded at a later start, or `reloaded` when a changed
revision was detected. A cleanup warning is included as `retention_warning`
when available; `save_error: true` identifies recovery after a failed acknowledgement.
These fields describe the loaded revision, not additional task history.

A failed save stays in the current context if the active revision is unchanged.
The Host checks the saved state after an error. If the revision changed despite
the error, it starts fresh context from the verified state. If it cannot establish
the outcome, it pauses with `uncertain_graph_commit`; inspect the saved graph
before starting fresh rather than resuming that transcript.

Call and cycle limits still apply. A save can succeed even when the allowance
prevents another model call. Ending a run after saving therefore normally takes
a fresh cycle in which the model calls `finish_cycle` with `continue_running: false`.

If the saved graph has changed since the snapshot supplied to the model, the
worker rejects the save. The Host does not silently apply the edit to that newer
graph. Use `read_state` to see the current graph, then reconsider the edit before
retrying. A successful read or save supplies the snapshot for the next model
response. Calls chosen together in one response share the same revision check;
wait for a save's result before issuing another save. Invalid Turtle, an invalid
entry point or empty resulting graph, blank nodes in patches/property sets, absent
removal triples, or mixing edit modes also return errors without activating the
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

The tool can successfully run a command that itself fails. In that case, `ok`
is `true`, but `returncode` is nonzero. You can check `returncode` to distinguish
a completed command from a successful command. If the command cannot be launched,
the tool returns an error instead.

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

### `request_message`

This tool requests input through the Conversation sidebar or a connected API
client and waits for a response. Direct CLI runs return `unavailable` immediately.
The tool does not end the cycle.

#### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `message` | string | Nonempty, self-contained request, at most 64 KB in UTF-8 |

#### Returned fields

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | string | `answered`, `timeout`, or `unavailable` |
| `answer` | string or null | Submitted text for `answered`, including an empty string; otherwise `null` |
| `request_id` | string | Host-assigned identifier for this request |
| `message_id` | string or null | Identifier for the human answer when answered; otherwise `null` |

All four fields are present on success. Timeout and unavailable input are
successful results reporting those statuses, not tool errors.

#### Example

```json
{"message": "Which local document should I investigate next?"}
```

#### Errors and behavior

In a direct CLI run, the tool immediately returns `unavailable`; it never reads
terminal input. For conversation, use the GUI or a [Host API client](api.md).
With either interface, `human_timeout = 0` waits for submission. A positive timeout
applies until typing begins; the answer can then be completed without that deadline.
The panel’s main composer becomes **Send reply** while the request is waiting.
Pause releases it with `unavailable` before the Host checkpoints the tool result.

A late reply can be queued with its request reference. If a request ends while
you submit, your draft remains available; it is not silently discarded. Queued
input does not start an idle instance automatically.

The answer enters the current conversation through the native tool result. The
model can use its `message_id` as a reply reference. Neither the answer nor its
identifier is automatically saved in the graph.

### `send_message`

This tool delivers a reply, update, or observation without waiting for human input
or ending the cycle. The next model request retains the originating call and its
acknowledgement, so the model can continue working.

#### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `message` | string | Nonempty text to deliver, at most 64 KB in UTF-8 |
| `reply_to` | string or null | Human `message_id` delivered to this instance, including an earlier cycle or run, or `null` for an independent message; include the field in every call |

#### Returned fields

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | string | `accepted`: the Host recorded the message; this does not confirm that a human read it |
| `message_id` | string | Host-assigned identifier for the outgoing message |
| `reply_to` | string or null | The supplied reply reference |

#### Example

```json
{"message": "I have checked the first document and will compare the second next.", "reply_to": null}
```

#### Errors and behavior

The Host records acceptance before displaying the message. In the panel,
explicit messages appear with a Message label, while ordinary assistant text is
marked Commentary. The terminal displays sent text in normal output modes. JSON
modes keep that text in recorded events instead of mixing prose into stdout.

A reply reference must identify human input delivered to this instance. It can
refer to an earlier cycle or run, including after restarting the Host. The model
needs to retain the identifier in its graph if it wants to use it in fresh context;
the Host does not replay the earlier message or supply a list of old identifiers.
Use `null` for an independent message. Unknown IDs, model-message IDs, and IDs
registered only in another instance are rejected.

The Host registers delivered human-message IDs in
`<home>/human-message-ids.sqlite3`. This private SQLite index contains identifiers
only, not message text or reasoning. It is separate from the graph and execution
records, so record retention does not remove valid reply references. Keep it with
the instance when moving its home. Removing the index removes those older
references; it does not change the graph or delete messages from execution logs.

Explicit resume retains the completed send acknowledgement; the Host does not
resend it. A fresh cycle still discards the preceding conversation.

Sending does not save pending work into the graph. Before completing a cycle,
the model chooses what knowledge and next actions to preserve. Call limits and
Pause can suspend execution after a send; normal resume checks still apply.
If an interruption leaves completion uncertain, the Host does not automatically
replay the message.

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

All four fields are present on success. A `queued` result means the prompt is
ready to be included in the next request. The model has not answered it yet.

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

The tool does not make a separate model call. The **Host** includes the prompt in
the next ordinary request, which follows the same call and rate limits as other
requests. If a limit pauses the run first, the saved checkpoint keeps the prompt
and its originating call. Resuming sends that conversation without running
`reflect` again. The exchange is not automatically carried into the next cycle.
The model can save information from it in the graph or a workspace file.

Missing/extra arguments, blank or non-string prompts, and roles outside the
**[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**'s allowlist return errors without inserting a message. Do not combine
`reflect` with `update_state` or `finish_cycle` in one response: that reflection is rejected rather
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

The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** rereads and validates the saved graph before accepting completion.
If that check fails, the tool returns an error and the cycle stays unfinished.
A successful `update_state` already ends its cycle. Use `finish_cycle` in a later
cycle when the saved graph says the work is complete, or request fresh context
without another mutation. Do not combine the two tools in one response.
The summary is recorded in the log, but is not added to the graph or supplied to
the next cycle automatically.

With `continue_running: true`, the **Host** starts another cycle from the latest saved
graph if the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**'s limits permit. With `false`, it stops. Tools
following an accepted `finish_cycle` in the same model response are not executed.
A normal text response without a successful save or this tool pauses the run
instead of completing a cycle. See [completed and paused cycles](#completed-and-paused-cycles).

### Shared state result

Both `read_state` and `update_state` put the fields below inside their successful
response's `result` object. For `read_state`, they describe the current revision;
for `update_state`, they describe the revision just saved.

| Field | Type | When present | Meaning |
| --- | --- | --- | --- |
| `revision` | string | Always | Identifier of this saved revision, available for inspection and history; the Host manages save preconditions |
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

Each tool response uses one of these two JSON structures. A successful tool call
returns `ok: true` with its results:

```json
{"ok": true, "result": {}}
```

A failed tool call returns `ok: false` with an error description:

```json
{"ok": false, "error": "Description of the failure"}
```

| Field | Type | When present | Meaning |
| --- | --- | --- | --- |
| `ok` | boolean | Always | Whether the tool invocation succeeded |
| `result` | object | When `ok` is `true` | The tool-specific fields documented in each tool section |
| `error` | string | When `ok` is `false` | Description of the failure |

Ordinary tool errors return to the model so it can decide what to do next.
A save error requires checking the active revision: unchanged state allows
correction in the same context, changed state starts fresh context, and an unknown
outcome pauses the run for inspection. Arguments, results, and errors are recorded
in the invocation's `events.jsonl`.

## Execution behavior

### Instance files

An instance's home directory brings together its **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** inputs, saved graph,
workspace, and execution records. You can use separate home directories for
independent instances.

| Packaged default | **Operator** copy | Purpose |
| --- | --- | --- |
| `bootstrap.md` | `<home>/bootstrap.md` | Initial instruction prepended to the **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-graph)** |
| `system.ttl` | `<home>/system.ttl` | **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** operating instructions |
| `graph.ttl` | `<home>/initial-graph.ttl` | Starting **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)**; not the live saved state |
| `runtime.example.toml` | `<home>/runtime.toml` | Model and execution settings |

Graph mode also maintains a Host-owned `.graph-exchange/` directory for transaction recovery.
The Host creates `human-message-ids.sqlite3` when human input is delivered.
It keeps reply references valid across cycles and runs without storing message
contents. See [Actual results and human input](#actual-results-and-human-input)
and the native [send_message](#send_message) entry for reply behavior.

Existing legacy instruction files remain supported until explicit adoption.
You can read the current **Process graph** at `<state-dir>/current/graph.ttl`.
The `current` directory is a symbolic link to a saved revision containing the
graph and its metadata. The worker switches that link only after a new revision
is ready. A graph-mode action can create one revision for the model’s edits and
another for the Host’s result before the next cycle begins.

Graph mode preserves named subject block order through stable presentation. Native mode uses RDFLib serialization for patched graphs, so their formatting and triple order may change. A complete replacement can keep the supplied Turtle layout. The saved
base declaration keeps relative RDF links anchored to the original source.

### Host execution cycle

In graph mode, each fresh cycle contains the complete saved Process graph and a revision receipt, alongside fixed System instructions. The model submits edits and at most one action. The Host saves the proposal, executes the action under the worker identity, and saves its actual result before constructing the next context. No preceding conversation is carried into that context. See [Graph exchange](#graph-exchange) for the frame, actions, and recovery rules.

The initial procedures route an unassessed result through Reflect, then choose another action or completion. The model can revise those procedures and relationships. The Host validates graph entry and exchange requests; it does not enforce traversal of the Process graph.

In native mode, responses and tool results accumulate within a cycle. A successful `update_state` ends that cycle; `finish_cycle` can request continuation or stop. A failed update can be corrected only when the saved state is known to be unchanged.

![Graph exchange cycle](images/workflow-graph-process-760x900.svg)

### System and Process instructions

The two Turtle graphs have different ownership and positions in context:

| Graph | Owner | How it enters context |
| --- | --- | --- |
| `system.ttl` | **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** | Preceded by `bootstrap.md` in the API `instructions` field |
| `state/current/graph.ttl` | Model | User message at the start of each fresh cycle |

In graph mode, the fixed [exchange contract](../src/bootstrap_graph/templates/exchange.md) follows the compiled instructions. Native mode instead supplies function-tool definitions separately as API schemas.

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

The **Host** checks that the System graph declares its Bootstrap operation with
exactly one nonempty procedure, one connection to `q:Process`, and one operating
conditions instruction set. That set must be declared and contain instructions
with nonempty literal text. The supplied Turtle layout is preserved.

Graph submissions and native `update_state` edit only the **Process graph**. **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** and tool definitions
remain fixed for the invocation. In native mode, the `reflect` tool can append model-authored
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

The **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-graph)** needs one entry point. In full RDF names, the requirements are:

- `urn:bootstrap:Process` has exactly one `urn:bootstrap:entryPoint` value, an IRI
  identifying the operation to enter.
- That operation is declared as an `urn:bootstrap:Operation`.
- The operation has exactly one `urn:bootstrap:procedure`, a nonempty text literal.

The model can rename or replace the entry operation by updating its definition
and the entry-point target together. Other operations and relationships remain
editable. See [System and Process instructions](#system-and-process-instructions).

### Tool execution and human input

Native mode’s seven tools are `read_state`, `update_state`, `shell`, `request_message`, `send_message`, `reflect`,
and `finish_cycle`. Their arguments and returned fields are defined in the
[tool reference](#tools). The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** and worker share the selected Python
environment; shell `PATH` searches its interpreter directory first, including
access to installed RDFLib. The worker receives only `PATH`, `HOME`, `USER`,
`LOGNAME`, and `LANG`, excluding **Host** credentials.

Additional tools must be installed where the worker can use them. Shell scripts
can use browser automation, but no persistent browser tool is bundled. The
workspace is a starting directory, not a filesystem sandbox. See
[deployment](deployment.md) for account boundaries.

Direct CLI runs are non-interactive, including when launched from a terminal.
`request_message` immediately returns `unavailable`; `send_message` remains
recorded and follows the selected console output mode. GUI and HTTP/SSE clients
can exchange messages through the [Host API](api.md). The model chooses what to
retain from an answer.

### Records and progress

New revision and invocation-record directories use the same UTC naming convention:

```text
YYYYMMDD-HHMMSS-ffffff-UUID
```

The six fractional-second digits keep names sortable within a second; the UUID
suffix prevents collisions. Existing directory names and paths remain unchanged.
Revision retention recognizes both dated names and existing UUID snapshot names.

The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** identifies each invocation with a `record.json` file:

| Field | Meaning |
| --- | --- |
| `invocation_id` | Name of this invocation's records directory |
| `instance_home` | Instance directory associated with the run |
| `created_at` | Start time as a Unix timestamp |
| `status` | `running` at startup, then `stopped`, `waiting`, or `paused` when the run ends normally |
| `resume_source` | Records path supplied with `--resume`, or `null` for a fresh run |
| `finished_at` | End time as a Unix timestamp, added when the run stops or pauses |

Interrupted invocations remain marked `running` and are kept for inspection.

A single invocation can create several graph revisions or none. Revisions saved
during a run record its `invocation_id`; later runs can read the same revision
without changing that identifier. Saves made outside a **Host** run may omit it.
Events also identify the graph revision at the start of a cycle and after saves,
and `state_ready` records the initial preparation of working state. These details link invocation records to graph revisions. In graph mode, action
results also carry a Host execution ticket so the model can identify each result
and the action that produced it.

The terminal prints the invocation's records directory at startup and its final
status when it ends, whether or not you use `--verbose`. In that directory:

- `events.jsonl` records API request bodies, model responses and usage, graph
  submissions, actions and results, cycle boundaries, and stopping or pausing
  reasons. Native mode also records tool arguments and reflection prompts.
  See [Activity events](#activity-events) for event names and fields.
- `checkpoint.json` saves the current cycle's conversation so you can investigate
  a problem or resume a supported pause.

These files can contain task data and human answers. They belong to the instance,
not the distributed package. API credentials are not intentionally logged.

You can choose how much console output to see and whether it is formatted for
reading or for another application:

| Arguments | Output on stdout | Output on stderr |
| --- | --- | --- |
| Neither flag | Public model text, when present, followed by the final JSON result | Records path and diagnostics |
| `--verbose` | Final JSON result | Readable progress, public model text, records path, and diagnostics |
| `--json` | Final JSON result only | Records path and diagnostics |
| `--verbose --json` | Live events as JSON Lines, followed by a `result` event | Records path and diagnostics |

No CLI output mode prompts for terminal input. With `--json`, argument errors
print an object containing `status: "error"` and `error.type` / `error.message`,
then exit with code 2. Operational errors use the same object and exit with code 1.
For a streaming run, an error object can follow earlier journal events. An
inspection stream can likewise end with an error after earlier valid events.

Readable verbose output summarizes cycle and API activity, tool requests, shell
output, revisions, reflection prompts, and stopping reasons. Long previews are
shortened, and full graphs and raw responses are left in the saved events.

With `--verbose --json`, the **Host** writes each saved journal event to stdout as
one complete JSON object on one line, in the same order as `events.jsonl`. Newlines
inside text are escaped, so a multiline tool result still occupies one JSON line.
The console events are not shortened: they include the same request bodies, instructions, graph
text, responses, tool results, and human answers as the saved records.

The last console line has `event: "result"`, a `time` timestamp, and the final result
fields: `status`, `reason`, `calls`, `cycles`, `home`, and `records`. If the run is
interrupted, its JSON result uses `status: "interrupted"` and omits `cycles`.
This final summary is console output only; it is not added to `events.jsonl`.
Using `--json` alone returns the final result without the event label or timestamp.
Configuration or startup errors use the JSON error object described above and
may end the command before a final run result is available.

You can pipe the live JSON to another program. For example, `tee` saves a copy
while leaving the events visible in the terminal:

```bash
bootstrap-graph run --local --home .bootstrap --verbose --json | tee live-events.jsonl
```

Closing a viewer stops console output; it does not stop the run or its saved
logging. The run continues until it completes, pauses, or is interrupted.

### Completed and paused cycles

A control-panel pause uses the reason `operator_stop` and supports explicit resume
when the saved conversation and state pass the normal checks.

In graph mode, an accepted submission completes a cycle after its action result is saved. Stop and wait directives end the invocation. A cycle ceiling pauses at a safe boundary and can be resumed with a new allowance.

In native mode, a **completed cycle** ends with a successful graph save, an observed revision
change, or an accepted `finish_cycle` call. If another cycle follows, its
context contains the saved graph, without the preceding conversation or
tool results. The prior transcript remains on disk as a record.

A **paused run** has not completed its work. A call or cycle limit, oversized input,
API error, incomplete response, or uncertain exchange can pause it. In native mode,
a response without a save or `finish_cycle` also pauses the run.
A normal Start uses fresh context from the saved graph; it does not restore the
paused conversation.

You can continue a supported pause by supplying that run's records path with
`--resume`:

```bash
bootstrap-graph run --local --home .bootstrap \
  --resume ".bootstrap/records/<invocation>"
```

You need to replace the example path with the records directory printed by the
paused run. Resume restores the original instructions, conversation, and completed
tool results without running those tools again. The model, API endpoint, execution protocol, worker
account, and saved graph must match the paused run. An unfinished graph exchange
is also bound to its execution paths; inspect it before relocating an instance.

Each invocation has a new call and cycle allowance. If `max_input_bytes` caused
the pause, you may need to increase it before resuming, within the model's context
capacity. If the checkpoint contains unfinished tool calls, or the run was
interrupted or returned an incomplete response, you need to inspect it first;
those cases cannot be resumed automatically. Graph-exchange conflicts, uncertain
actions, and failed input delivery also require inspection rather than Resume.

| Final reason | Meaning |
| --- | --- |
| `model_requested_stop` | The model selected stop, or native `finish_cycle` chose to stop |
| `model_requested_wait` | The graph directive ended the invocation with waiting status |
| `exchange_uncertain` | An action may have started but lacks a durable outcome; inspect it before a fresh start |
| `exchange_conflict` / `exchange_error` | Transaction state needs inspection; automatic resume is unavailable |
| `input_delivery_error` / `invalid_graph_response` | Input delivery or graph response could not be accepted safely |
| `cycle_limit` | A cycle finished, but the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**'s cycle ceiling prevents another |
| `cycle_call_limit` | The current cycle reached its model-call allowance |
| `run_call_limit` | This invocation reached its total model-call allowance |
| `input_size_limit` | The next request would exceed the configured input-size limit |
| `api_error` | The API call failed without an eligible retry, or exhausted its retries |
| `incomplete_response` | The API returned a response that did not complete |
| `response_without_finish_cycle` | The model returned without saving or calling `finish_cycle` |
| `uncertain_graph_commit` | The save outcome could not be verified; inspect the active state and start fresh |

The command's exit status tells you how it ended:

| Exit status | Meaning |
| --- | --- |
| `0` | The command completed |
| `1` | An operational error, such as invalid configuration or unreadable records |
| `2` | The run paused, or command-line arguments were invalid |
| `130` | The run was interrupted |

Invalid command-line arguments produce a diagnostic on stderr, or a JSON error
on stdout when `--json` is selected; they do not create a recorded pause. The
final JSON counts calls and cycles for this invocation only. Its `cycles` count includes a cycle that started but paused
before completion.
