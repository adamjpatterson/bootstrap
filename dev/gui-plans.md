# GUI plans

Staged GUI work, agreed decisions, and open questions.
Use [GUI terminology](gui-terminology.md) when discussing interface areas.

## Roadmap

1. **Activity table — complete:** resizing, roomier spacing, and browser preferences.
2. **Instance footer — complete:** Start/Pause/Resume are anchored at the bottom;
   instance identity and status remain near the top.
3. **Human communication tools — complete:** implemented and verified;
   see the agreed continuation and identity rules below.
4. **GUI refinement — complete:** form-based Configuration, live Activity, and
   directory-tree instance selection are implemented.
5. **GUI-first README — complete:** onboarding follows the interface.
6. **Practical use — next:** use the laboratory for a sustained task before
   expanding the feature list.

## Instance footer

Status: implemented and verified. Start, Pause, and Resume are
anchored at the bottom of the Instance sidebar, balancing the Conversation composer. Keep the
selected instance and status near the top. The buttons remain visible while
instance controls scroll.

## Human communication tools

Status: implemented and verified.

| Tool | Input | Behavior |
| --- | --- | --- |
| `request_message` | `message` | Display a request and wait for an answer, timeout, or unavailable status |
| `send_message` | `message`, nullable `reply_to` | Deliver a reply or unsolicited message without waiting or ending the cycle |

### Decisions

- Acceptance means the Host recorded a message, not that a human read it. Each
  outgoing message has a Host-assigned ID.
- Queued human input enters the API as a user-role JSON envelope containing its
  ID and text. Requested answers return their own IDs through the native tool
  result. Only human IDs from the current cycle can be reply references; an
  explicit resume preserves that scope. Unknown references fail before sending.
- Persist and fsync a sent receipt before display. Keep the originating call and
  acknowledgement in the ordinary transcript/checkpoint. The next request can
  continue work, reflect, request input, revise the graph, or finish the cycle.
- A supported pause/resume does not replay a completed send. An uncertain crash
  remains ineligible for automatic replay. Exactly-once human delivery is not
  promised.
- Fresh cycles still use saved graph state. Sending does not save the next action
  or communication history automatically. Human-visible messages and Host records
  are not silently replayed into fresh model context.
- One composer handles replies and queued input. It answers a pending request;
  if a request ends, a draft remains available and can be queued as a late reply
  with its request reference. Input while stopped does not start a paid run.
- Explicit messages, requests, and ordinary assistant commentary remain visible
  with distinct labels. JSON stdout retains its machine-readable contract.
- Advertise the two new tool names, while retaining `ask_human` as an unadvertised
  handler for existing inputs/transcripts. Do not rewrite Operator inputs or
  developed graphs. Update bundled defaults and public reference terminology.

### Verification

Cover send followed by more work, request/answer/send, a send followed by pause
and resume, saved graph continuation into a fresh cycle, scope reset, unknown
references, timeouts, late replies, interrupted acceptance, and JSON/terminal
output. Browser checks exercise the shared composer, reply links, retained drafts,
resuming after a late reply, and absence of duplicate sends.

## Plan: Resizable Activity Table

Status: implemented and verified.

### Outcome

Activity columns have comfortable default spacing and can be resized without
changing event collection or the surrounding application layout. Activity navigation
is now governed by Simplify Activity Navigation below.

### Steps

1. **Set readable defaults.** Start Time at 120 px, Cycle at 70 px, and Event at
   180 px. Details fills the remaining space, with a usable minimum width. Keep
   headers on one line and increase cell padding.
2. **Add column resizing.** Add visible drag handles to header edges, including
   the Details column. Support pointer capture and keyboard resizing. Enforce
   minimum widths so labels and controls remain usable.
3. **Contain overflow.** Let the table grow wider than its available space and
   scroll horizontally inside Activity. Keep the header sticky and the outer
   app free of scrollbars. Preserve expanded event details while resizing.
4. **Remember preferences.** Store chosen widths in browser storage, separate
   from instance configuration and model context. Preserve widths as live rows
   arrive, when switching views, and after reloading. Fall back safely if storage
   is unavailable or saved values are invalid.
5. **Verify behavior.** Check mouse and keyboard resizing, minimum widths,
   narrow workspaces, expanded multiline details, live updates, saved events,
   and browser reloads. Confirm event collection and run selection still work.
   Run the relevant regression tests and package checks.
6. **Document and commit.** Update GUI terminology and reference guidance as
   needed. Keep verification observations in MAINTENANCE.md. Commit reviewed
   changes and push; retain the unpublished 0.3.0 version for this refinement.

## GUI-first documentation

Status: implemented and reviewed.

The README introduces the GUI workflow:

1. Install Bootstrap Graph and set the API key.
2. Launch the panel with `bootstrap-graph --serve --open`.
3. Create a directory, review Configuration, initialize the instance, and start it.
4. Exchange messages and inspect the graph and activity.

Keep installation and the GUI launch command in the README. Put detailed CLI
workflows, command arguments, and configuration settings in `docs/reference.md`,
with a clear README link for terminal and automation users. Preserve the README's
human-friendly voice and align instructions with the actual interface labels.

## Plan: Simplify Activity Navigation

Status: implemented and verified.

Activity follows the current run by default and shows the latest run when idle.
A single Run selector loads historical events directly; historical selections
remain fixed as new runs start. Labels show local timestamps and run status.
Execution controls now follow the consolidated footer design below. Logging, checkpoint validation, and the fresh-cycle
boundary are unchanged. Column resizing and expandable details remain in place.

Check initial idle state, live arrival, history selection, new runs, removed
archives, stale HTTP responses, pause/resume, and table geometry. Public guidance
belongs in the reference; keep verification observations in MAINTENANCE.md.

## Plan: Server-Sent Events

Status: implemented and verified.

Replace the recurring browser poll with one EventSource connection. HTTP remains
responsible for commands, configuration, and journal retrieval. Each stream frame
is a replaceable snapshot with a server-scoped revision ID; reconnection always
sends retained state, rather than requiring an unbounded replay queue. Existing
bounded conversation/event buffers and saved journals retain their own roles.

Interaction changes wake stream handlers through a condition, including pending
requests, typing, messages, and completion. Heartbeats detect disconnected viewers.
Limit connected streams and time out slow writes outside execution locks. Browser
rendering coalesces pending snapshots. Keep connection status separate from run
status, preserve drafts and historical selection, and never replay commands on
reconnection. Closing a viewer must not stop the Host.

## Activity header

Use the current viewing label as the panel heading above the Run selector.
Left-align the run status beneath the selector. Execution controls and their
explanation live in the Instance footer. Avoid a second Activity title that repeats
the workspace tab, and avoid margins on status text that misalign adjacent controls.

Browser checks confirmed heading/status alignment at 1440, 800, and 500 px,
with run selection, live updates, pause/resume, and table resizing preserved.

## Plan: Consolidate Run Controls

Status: implemented and verified.

Keep Start, Pause, and Resume visible together in the Instance footer. Disable
unavailable actions; Start requires prepared configuration and no active run.
Pause remains enabled until pausing is requested. Resume targets only the latest
run, independently of the Activity selector, and rechecks that target on click.
Full resume validation stays in the Host. Tooltips explain the fresh-context,
request-boundary, and conversation-resume behavior. When Start and Resume are
both available, show the distinction beneath the controls. Activity contains no
execution button. Keep all three buttons on one row at minimum sidebar width.

## Plan: Form-Based Configuration and Initialization

Status: implemented and verified.

Initialization lives in Configuration. A new directory previews bundled defaults
without writes; Initialize saves the reviewed configuration only when absent and
prepares missing inputs through CLI-shared logic. Preserve existing inputs and
active state. An existing runtime.toml must be saved explicitly before initializing
other missing inputs if the configuration draft differs. Purpose is available
only for a new seed with no active state. Keep the CLI init/review/run workflow.

The form and TOML editor share a draft. TOML Kit preserves comments and formatting;
conversion errors leave the draft intact. Inventory/readiness revisions travel
through SSE so other viewers can refresh without overwriting unsaved edits.
Configuration stays locked during execution, with CAS checks on save/init.

## Legend type filters

Ported from Turtle Explorer commit 705fad0. Legend buttons toggle all declared RDF
types, with any-enabled semantics for multi-typed nodes and categories for untyped
resources/literals. Retain predicate edges between visible endpoints. History/URL
filters, hidden search annotations, full facts, empty view, and SVG export agree.
The parent panel remembers filters per instance. Sandboxed viewer messages must
match both the iframe source and current viewer request ID to reject stale loads.

## Stable graph header

Status: implemented and verified in both viewers.

Keep title/counts/revision and toolbar in a wrapping header-top row. The legend is
a separate full-width sibling below that row; its population must not affect
whether controls fit beside the title. At narrow widths the toolbar wraps above
the legend, with related controls grouped. Preserve standalone and embedded
sidebar differences. Tested short and 80-type legends at 1260/900/500/360 px,
including filters, view changes, and SVG export; embedded outer scrolling stays
contained. Existing Turtle Explorer and Bootstrap Graph suites pass.

## Directed relationships and process exploration

Status: planned; implementation deferred.

Make evolving processes easier to understand when viewing Operation nodes.
Every RDF triple is directed from subject to object. `q:next` is an
application-defined property whose meaning is a process transition; its name is
not a universal RDF convention. A mutated graph may introduce other properties.

- Make edge direction visible with readable arrowheads, including reciprocal
  edges and self-loops. Keep direction legible at different zoom levels.
- Expose predicate labels on demand and let users select relationships by their
  full predicate identifiers, alongside the existing node-type filters.
- Allow exploration of process paths through selected predicates without
  hard-coding `q:next` or treating every directed relationship as control flow.
  Use available vocabulary definitions to explain meanings; leave ambiguous
  process semantics for the Operator to interpret.
- Keep filtering, navigation, counts, and SVG exports consistent. Visualization
  controls must not change graph contents or model execution.

Start with generic direction and predicate controls in Turtle Explorer, then
integrate them into Bootstrap Graph. Evaluate a process-oriented layout separately
once direction and relationship selection are usable. Check branches, cycles,
reciprocal edges, self-loops, and newly introduced predicates.

## Flexible server launch and instance selection

Status: implemented and verified.

Serving and browser opening are separate. TCP binding supports explicit addresses
and ports; the default remains loopback. GUI startup without `--home` selects
nothing. The sidebar opens or creates Host-side directories, with browser-owned
recent paths. New directories lead to Configuration review and initialization.
CLI initialization and execution retain their existing workflow.


## Plan: Instance Directory Tree

Status: implemented and verified.

Keep active instance identity and execution controls anchored outside folder
navigation. Root precedence is explicit `--browse-root`, browser preference, then
Host launch directory. An unavailable remembered root falls back; an explicit
root never silently falls back. Root selection does not change execution paths
or permissions. Use the existing picker for Choose root.

Expand folders on demand. Selection and keyboard navigation never open instances.
Open instance is explicit; New instance creates beneath the selected folder and
opens Configuration. Browsing remains available during runs; instance mutation
and switching remain locked. Preserve drafts, recent shortcuts, and contained
scrolling. Guard late root, refresh, and picker responses; represent failures
inline. Avoid recursive scanning and ancestor-link expansion loops.

After this refinement, prioritize a sustained task over further GUI features.
