# Host bookkeeping and model decisions

> Scope: Historical native-workflow design. The current Turtle transcript protocol uses source-bound submissions and exact pruning rather than native update_state/set_turtle tools.

Move mechanical work to the Host when it already has the necessary information
and the transfer preserves the model's choices and the worker boundary.

## Implemented: revision preconditions

Native update_state no longer asks the model to copy a revision ID. Runtime binds
an edit to the snapshot supplied at the last model request, initially the graph
in context and subsequently a successful read/save result. The worker still checks
the complete revision under its state lock before parsing or saving the edit.
Do not reread the latest state to manufacture the precondition immediately before
saving; that would silently rebase an edit over information the model never saw.

Freeze the precondition across all tool calls from one response. A successful
save or refresh in that response informs the next model request, not other edits
already selected in the same response. Preserve this on retries and explicit
resume. Failed/uncertain writes do not refresh the snapshot; require read_state.
Journal the Host-supplied expected_revision separately from original tool arguments.
Keep explicit worker/Executor preconditions for non-model clients and migration.
A historical explicit argument may agree with the bound snapshot but never override it.

## Implemented: property-value replacement

`set_turtle` makes the model's requested replacement explicit. The worker groups
new triples by subject/predicate and replaces all old values for those keys while
holding the revision lock. Other properties stay untouched. The model chooses
which keys and which complete value sets; the Host never infers this from a failed
remove patch. Keep set_turtle separate from add/remove and full replacement modes.
Reject blank nodes and validate the final entry contract before committing.

This removes exact copying of an old literal for the common replacement case.
Exact removals remain strict. Clearing an entire property without naming old values
is not part of this operation; use an appropriate explicit removal or full graph.

## Other candidates, not implemented

| Work | Assessment |
| --- | --- |
| Repeating known Turtle prefix declarations | The worker could expose/resolve known namespace bindings explicitly. Never guess unknown prefixes or silently change explicit patch bindings. |
| Repeating full state just to obtain revision metadata | Removing model-managed preconditions avoids many such reads. A metadata-only read could help other clients, but no new tool is justified yet. |
| Call/cycle allowance arithmetic | Host can expose remaining allowances deterministically. Keep those counters operational metadata, not model-authored graph state. |
| Reproducing human reply IDs | The Host can validate or offer explicit references. Choosing which message to answer remains a model decision; do not default to the latest sender. |
| Interpreting a failed save as completed work | Expose accurate save outcomes; do not choose graph content or force a save/Reflect/finish sequence on the model. |

Already Host-owned: native call correlation, human-message IDs, revision names
and ancestry, atomic writes, validation, retries/limits, tool identity, checkpoints,
location metadata and archive retention. Do not automatically add this bookkeeping
to the graph; model-authored references remain a model choice.

Review outcomes as separate dimensions: code/tests, artifacts, successful graph
persistence, and the model's claimed completion. A correct implementation alone
does not establish a complete continuation.
