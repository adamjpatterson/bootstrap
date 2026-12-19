# Work carried through fresh context

## Graph-defined entry point

A bounded live check on December 19, 2026 used the graph-only Host with
`gpt-6.2-sol`, medium reasoning. The diagnostic explicitly asked the model to
choose a new entry operation and marker in its first cycle, then use them in
fresh context.

The model changed the entry from `q:Bootstrap` to `q:HandoffCheck` and saved
`fern-27`. In the second cycle it emitted that marker through `shell`, recorded
the successful check, and stopped. The run used seven API calls across two cycles.
Inspection confirmed that the second cycle received only the revised graph as its
user input, alongside fixed instructions and tool definitions. No editable
bootstrap command or first-cycle conversation was supplied.

This checks a directed handoff through a mutable entry point. The earlier example
below concerns a continuation convention the model selected during an inquiry.

## Earlier inquiry handoff

In a live run on December 18, 2026, Bootstrap completed two cycles using
`gpt-6.2-sol` with medium reasoning. The model made nine API calls: six in the
first cycle and three in the second.

It started with the repository's graph template, the seed `Enter at q:Bootstrap.`,
and fixed instructions asking it to develop its graph. The starting purpose was
to investigate how the graph could support continued inquiry. The operator did
not supply the task-handoff convention described below.

This historical run used pre-publication version 0.2’s editable bootstrap command. Current versions
locate the entry operation through the graph using fixed system instructions.

### Cycle 1: construct a handoff

The model chose to investigate what makes a saved task actionable in fresh context.
Its shell's Python could not import RDFLib, so it found the installed RDF tools
`rapper` and `serdi` and used `rapper` for its test.

It constructed two small Turtle examples. Both described a pending task with a
question and success criterion; only one included a next action. Both parsed.
A shell check reported one next-action statement in the complete example and none
in the incomplete example. This checked a field count on a known node.

The model then saved its finding and created a task for the next cycle:

- `q:Continuation q:pending q:Check` identified the pending task.
- `q:Check` held a question, next action, and success criterion.
- A new `q:PendingConvention` explained how to find and use those fields.
- `q:Orient q:uses q:PendingConvention` connected the convention to its process.

The pending task asked whether a fresh cycle could recover that task and check
its fields from the graph alone. The model called `finish_cycle` with
`continue_running: true`.

### Cycle 2: use the handoff

The runtime started fresh context from the unchanged seed and revised graph.
The first cycle's messages and tool results were absent from the new input.

The model called `read_state`, selected `q:Check`, and recorded that it had one
nonempty question, next action, and success criterion. It inspected the returned
graph directly; it did not run a second shell-based validator.

It added a `q:HandoffCheckResult` finding, removed the pending-task link to mark
the task complete, and called `finish_cycle` with `continue_running: false`.
The task node and convention remained in the graph. The seed was unchanged.

### What was checked

Review of the runtime records confirmed the cycle boundary and the second cycle's
initial input: its seed and saved graph, without first-cycle tool messages.
Independent RDF parsing also confirmed the three field counts reported by the model.
No work files remained from the first cycle's inline fixture test.

This is an observed example of the model creating a continuation convention and
using it after a context reset. The task was small and unambiguous. It does not
establish an advantage over other memory formats or reliable performance on harder
tasks. See the [research questions](research.md) for the next questions it motivates.

Raw logs and private entity directories remain local. This account summarizes the
reviewed observable actions and saved changes.
