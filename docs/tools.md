# Tool reference

The Host supplies these five tools through the OpenAI function-calling interface.
The graph guides their use; it does not define or replace their implementations.
The authoritative schemas are in [tools.py](../src/bootstrap/tools.py).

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

An error is returned to the model so it can decide what to do next. A tool failure
alone does not end the cycle. Arguments, results, and errors are recorded in the
invocation's `events.jsonl`.

## `read_state`

Read the active saved graph, bootstrap command, and revision metadata.

Arguments:

```json
{}
```

The result contains `revision`, `parent`, `reason`, `base_iri`, `graph`, and `seed`.
`graph` is Turtle text; `seed` is the bootstrap command text. `parent` is `null`
for the initial revision. The revision identifies the paired graph and seed,
not just the graph. Use it as `expected_revision` in an update.

Reading validates that the graph parses as nonempty Turtle and the seed is
nonempty text. Missing, unreadable, or invalid state returns an error.

## `update_state`

Save a new revision of the graph, bootstrap command, or both.

| Argument | Type | Meaning |
| --- | --- | --- |
| `expected_revision` | string | Revision returned by the latest state read or update |
| `add_turtle` | string or null | Triples to add |
| `remove_turtle` | string or null | Exact existing triples to remove |
| `graph_turtle` | string or null | Complete replacement graph, instead of a patch |
| `seed` | string or null | Replacement bootstrap command |
| `reason` | string | Reason for saving this revision |

For example, add a retained finding without changing the bootstrap command:

```json
{
  "expected_revision": "REVISION_FROM_READ_STATE",
  "add_turtle": "@prefix q: <urn:bootstrap:> . q:Continuation q:finding q:Finding01 . q:Finding01 q:description \"The inspected file contains three operations.\" .",
  "remove_turtle": null,
  "graph_turtle": null,
  "seed": null,
  "reason": "Retain the inspected operation count"
}
```

Each Turtle snippet supplies its own prefixes. Relative IRIs resolve using the
saved base IRI, initially the original graph file's location. Patches remove exact
triples before adding triples. Adding an existing triple does not duplicate it.
Removing an absent triple fails the update.

Use `graph_turtle` for a complete replacement, leaving `add_turtle` and
`remove_turtle` null. Blank nodes are supported in replacements but rejected in
patches because their identifiers do not reliably identify nodes across parses.
RDFLib serialization can reorder and reformat patched graphs. Replacement text
retains its supplied layout, with a saved base declaration prepended where needed.

To change only the bootstrap command, supply `seed` and leave all three Turtle
arguments null. The new seed must be nonempty; the resulting graph must parse and
contain at least one triple. The Host does not enforce a particular entry node,
workflow, or connection between the seed's wording and the graph.

A successful result contains the full saved state, in the same form as
`read_state`, including the new revision. The graph and seed are written together
and activated by one atomic pointer switch. Earlier revisions remain on disk.
Saving does not end the cycle or replace its existing conversation. The next fresh
cycle receives the latest saved pair.

A revision conflict means another update changed the active revision. Read the
state again and reconsider the edit before retrying. Invalid Turtle, an empty
resulting graph or seed, blank-node patches, absent removal triples, or mixing
replacement text with a nonempty patch also return errors without activating the
proposed revision.

## `shell`

Run Bash as the worker in its configured workspace.

```json
{"command": "pwd && ls -la"}
```

The result contains `returncode`, `timed_out`, `stdout`, `stderr`,
`stdout_truncated`, and `stderr_truncated`. A nonzero command exit is a successful
tool invocation reporting that exit code; inspect `returncode` rather than only
`ok`. Launch failures return a tool error.

`tool_timeout` limits the shell command's running time. On completion or timeout,
the worker kills remaining processes in that command's process group. Processes
that deliberately detach are not contained by this mechanism. `output_limit`
limits the bytes returned from each output stream; it does not limit how much
output the command writes to its temporary capture files.

Commands receive no interactive stdin. The environment is fixed to `PATH`,
`HOME`, `USER`, `LOGNAME`, and `LANG`, rather than inheriting the Host's environment.
The shell's Python may differ from the Host's virtual environment. Task tools must
be installed where the worker can use them. File and network access follow the
worker's permissions and deployment; the workspace is a starting directory, not
a filesystem sandbox. See [separate-user deployment](deployment.md).

## `ask_human`

Ask a self-contained question in the operator's terminal.

```json
{"question": "Which local document should I investigate next?"}
```

The result contains `status` and `answer`:

| Status | Answer | Meaning |
| --- | --- | --- |
| `answered` | string | The human submitted an answer, possibly empty |
| `timeout` | null | No typing began before the configured timeout |
| `unavailable` | null | No interactive terminal or input was closed/skipped |

With the default `human_timeout = 0`, input waits for Enter. Ctrl-D on an empty
line skips the question. A positive timeout applies until typing begins; afterward
the human can finish typing and press Enter without that deadline. The answer
enters the current conversation. It is not saved in the graph automatically.

## `finish_cycle`

End the current cycle and request either fresh context or a stopped run.

```json
{
  "summary": "Saved the finding and a concrete next investigation.",
  "continue_running": true
}
```

The result contains the active `revision` and supplied `summary`. The Host rereads
and validates saved state before accepting completion. Save any graph or bootstrap
changes with `update_state` first: the summary is logged but is not automatically
added to the graph or supplied to the next cycle.

With `continue_running: true`, the Host starts another cycle from the latest saved
seed and graph if the operator's limits permit. With `false`, it stops. Tools
following an accepted `finish_cycle` in the same model response are not executed.
A normal text response without this tool pauses the run instead of completing a
cycle. See [completed and paused cycles](usage.md#completed-and-paused-cycles).
