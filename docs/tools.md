# Tool reference

The Host supplies these five tools through the OpenAI function-calling interface.
The graphs guide their use; they do not define or replace their implementations.
`update_state` and `read_state` operate only on the editable process graph, not
the Host-owned `system.ttl`. Instruction priority and ownership are described in
[Host instruction graph](host-graph.md).
The authoritative schemas are in [tools.py](../src/bootstrap_graph/tools.py).

Examples below are JSON arguments supplied to the named tool, not shell commands.
Every listed argument is required by the API schema. Nullable arguments use `null`
when no change is requested. Additional arguments are not accepted by the schema.

## Results and errors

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
| `result` | object | When `ok` is `true` | The tool-specific fields documented below |
| `error` | string | When `ok` is `false` | Description of the failure |

An error is returned to the model so it can decide what to do next. A tool failure
alone does not end the cycle. Arguments, results, and errors are recorded in the
invocation's `events.jsonl`.

## Shared state result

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
| `migration_id` | string | Only on the revision created by migration | Identifies the migration transaction for Host recovery; subsequent ordinary updates omit it |

### Locations

These fields are supplied during a CLI run:

| Field | Type | Meaning |
| --- | --- | --- |
| `graph_path` | string | Absolute path to the exact saved revision file matching `graph` |
| `workspace` | string | Absolute path to the directory where shell commands start |
| `entity_home` | string or null | Absolute path to the entity’s home; `null` when embedding the Host without supplying an entity home |
| `records_directory` | string | Absolute path to the current invocation’s event and checkpoint directory |

Use `graph_path` to inspect this snapshot rather than searching for it or reading
a starting template. Later updates create different files; the returned path still
identifies the original snapshot. Locations are recomputed after moving an entity
and for each invocation. Worker access permissions still apply to these paths.

## `read_state`

Read the active saved graph and revision metadata.

### Arguments

No arguments.

### Returned fields

Returns the [shared state result](#shared-state-result).

### Example

```json
{}
```

### Errors and behavior

Reading validates that the graph parses and satisfies the
[entry convention](usage.md#graph-entry-convention). Missing, unreadable, or invalid
state returns an error.

## `update_state`

Save a new graph revision.

### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `expected_revision` | string | Revision returned by the latest state read or update |
| `add_turtle` | string or null | Triples to add |
| `remove_turtle` | string or null | Exact existing triples to remove |
| `graph_turtle` | string or null | Complete replacement graph, instead of a patch |
| `reason` | string | Reason for saving this revision |

### Returned fields

Returns the [shared state result](#shared-state-result) for the new revision.
`parent` identifies the revision that was active before this update, and
`locations.graph_path` points to the new snapshot.

### Example

Add a retained finding:

```json
{
  "expected_revision": "REVISION_FROM_READ_STATE",
  "add_turtle": "@prefix q: <urn:bootstrap:> . q:Continuation q:finding q:Finding01 . q:Finding01 q:description \"The inspected file contains three operations.\" .",
  "remove_turtle": null,
  "graph_turtle": null,
  "reason": "Retain the inspected operation count"
}
```

### Errors and behavior

Each Turtle snippet supplies its own prefixes. Relative IRIs resolve using the
saved base IRI, initially the original graph file's location. Patches remove exact
triples before adding triples. Adding an existing triple does not duplicate it.
Removing an absent triple fails the update.

Use `graph_turtle` for a complete replacement, leaving `add_turtle` and
`remove_turtle` null. Blank nodes are supported in replacements but rejected in
patches because their identifiers do not reliably identify nodes across parses.
RDFLib serialization can reorder and reformat patched graphs. Replacement text
retains its supplied layout, with a saved base declaration prepended where needed.

Every resulting graph must preserve the [entry convention](usage.md#graph-entry-convention).
To change the entry operation, retarget `q:Process q:entryPoint` and declare the
new operation and its procedure in the same update. Its name is not fixed.
The Host does not impose a path through the remaining operations.

The graph and metadata are saved as a revision
and activated by one atomic pointer switch. Earlier revisions remain on disk.
Saving does not end the cycle or replace its existing conversation. The next fresh
cycle receives the latest saved graph.

A revision conflict means another update changed the active revision. Read the
state again and reconsider the edit before retrying. Invalid Turtle, an invalid
entry point or empty resulting graph, blank-node patches, absent removal triples, or mixing
replacement text with a nonempty patch also return errors without activating the
proposed revision.

## `shell`

Run Bash as the worker in its configured workspace.

### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `command` | string | Bash command to execute |

### Returned fields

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

### Example

```json
{"command": "pwd && ls -la"}
```

### Errors and behavior

A nonzero command exit is a successful
tool invocation reporting that exit code; inspect `returncode` rather than only
`ok`. Launch failures return a tool error.

`tool_timeout` limits the shell command's running time. On completion or timeout,
the worker kills remaining processes in that command's process group. Processes
that deliberately detach are not contained by this mechanism. `output_limit`
limits the bytes returned from each output stream; it does not limit how much
output the command writes to its temporary capture files.

Commands receive no interactive stdin. The environment is fixed to `PATH`,
`HOME`, `USER`, `LOGNAME`, and `LANG`, rather than inheriting the Host's environment.
`PATH` searches the Host interpreter's directory first. Shell `python` therefore
uses that environment, including its installed RDFLib. Additional
task tools must be installed where the worker can use them. File and network access follow the
worker's permissions and deployment; the workspace is a starting directory, not
a filesystem sandbox. See [separate-user deployment](deployment.md).

## `ask_human`

Ask a self-contained question in the operator's terminal.

### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `question` | string | Self-contained question to display to the human |

### Returned fields

| Field | Type | Meaning |
| --- | --- | --- |
| `status` | string | One of `answered`, `timeout`, or `unavailable` |
| `answer` | string or null | Submitted text for `answered`, including an empty string; `null` for the other statuses |

Both fields are always present on success. A timeout or unavailable terminal is a
successful tool invocation reporting that status, not an `ok: false` error.

### Example

```json
{"question": "Which local document should I investigate next?"}
```

### Errors and behavior

| Status | Meaning |
| --- | --- |
| `answered` | The human submitted an answer, possibly empty |
| `timeout` | No typing began before the configured timeout |
| `unavailable` | No interactive terminal, or input was closed/skipped |

With the default `human_timeout = 0`, input waits for Enter. Ctrl-D on an empty
line skips the question. A positive timeout applies until typing begins; afterward
the human can finish typing and press Enter without that deadline. The answer
enters the current conversation. It is not saved in the graph automatically.

## `finish_cycle`

End the current cycle and request either fresh context or a stopped run.

### Arguments

| Argument | Type | Meaning |
| --- | --- | --- |
| `summary` | string | Concise account of the contribution and continuation |
| `continue_running` | boolean | Request another fresh cycle when `true`, or stop when `false` |

### Returned fields

| Field | Type | Meaning |
| --- | --- | --- |
| `revision` | string | Active saved revision confirmed at cycle completion |
| `summary` | string | The supplied summary, retained in the execution record |

Both fields are always present on success. `continue_running` is an argument,
not a returned field; the final run status is reported separately by the CLI.

### Example

```json
{
  "summary": "Saved the finding and a concrete next investigation.",
  "continue_running": true
}
```

### Errors and behavior

The Host rereads and validates saved state before accepting completion. A failure
to read or validate state returns a tool error and leaves the cycle unfinished. Save any graph
changes with `update_state` first: the summary is logged but is not automatically
added to the graph or supplied to the next cycle.

With `continue_running: true`, the Host starts another cycle from the latest saved
graph if the operator's limits permit. With `false`, it stops. Tools
following an accepted `finish_cycle` in the same model response are not executed.
A normal text response without this tool pauses the run instead of completing a
cycle. See [completed and paused cycles](usage.md#completed-and-paused-cycles).
