# Agent development instructions

This document is maintained by agents for agent-led development. It is not part
of the Operator documentation.

## Environment and verification

Python 3.11+ on Linux. Use the Operator's selected environment or a local `.venv`.
Install development dependencies with `python -m pip install -e ".[dev]"`.
Hatchling is the build backend; Hatch is optional and is not a runtime dependency.

```bash
python -m unittest discover -s tests -v
python -m hatchling build
python -m bootstrap_graph --help
```

Run the formal suite and build for implementation changes. For documentation-only
changes, check links, anchors, example syntax, and correspondence with the CLI and
configuration. Run `git diff --check` before committing. No CI is required.

Use scripted model responses for routine tests. They verify mechanics, not live
behavior or reasoning improvements. Account separation requires permission checks
on the actual deployment; constructing privileged launch arguments is insufficient.

## Code and documentation map

Development notes and working plans belong in `dev/`; keep Operator documentation
in `docs/`. See `dev/README.md` for the development workspace index.

- `src/bootstrap_graph/cli.py`: commands, input selection, initialization, migration.
- `runtime.py`: API requests, cycle boundaries, checkpoints, and event journal.
- `retries.py`: retry classification, header parsing, and exponential backoff.
- `web.py`, `interaction.py`, `viewer.py`, and `web_assets/`: TCP control panel, human inbox, and embedded viewer.
- `configuration.py`: form schema and lossless TOML previews through TOML Kit.
- `endpoints.py`: URL validation, normalization, and explicit endpoint selection.
- `archives.py`: UTC archive naming and Host-owned record retention.
- `executor.py` and `worker.py`: identity boundary and worker operations.
- `worker.py`: graph validation, revision storage, and shell execution.
- `host_graph.py`: System graph validation and bootstrap compilation.
- `tools.py` and `reflection.py`: native tools and allowed reflection roles.
- `src/bootstrap_graph/templates/`: authoritative bundled Operator inputs.
- `docs/reference.md`: commands, arguments, configuration, tools, execution behavior.
- `docs/deployment.md`: separate-user installation and verification.
- `docs/research.md`: hypotheses and unresolved questions.

Module filenames above are relative to `src/bootstrap_graph/`. Keep public
interface details in the reference rather than duplicating them here. Templates
are not instructions for development agents.

## Identity and filesystem boundary

The Host owns Operator inputs, the instance lock, migration intent, and execution
records. The worker owns revision state and its workspace. Production uses root
plus a fixed unprivileged worker through `runuser`; local mode has no user isolation.
Keep the installation, interpreter, import paths, and Host working directory outside
worker-writable locations. Use isolated Python invocation in production.

Launch the fixed trusted worker with an allowlisted environment. Do not pass API
credentials to it. Do not resolve worker-owned snapshot paths or read external
`--graph` sources with Host privileges. The Host may read its own prepared
`initial-graph.ttl` and pass that text to the worker for validation.

Keep automatic Host records private. Model-authored history in the graph or linked
workspace artifacts is allowed. Preserve raw records and original paths when
reviewing or relocating an instance; do not rewrite them to fit an interpretation.

## State and initialization invariants

Validate worker state on reads and writes. Preserve atomic revision updates,
revision conflict checks, and the entry contract: `urn:bootstrap:Process` has one
IRI `urn:bootstrap:entryPoint` targeting a declared Operation with one nonempty
procedure. Remaining topology and procedures are model-editable. The Host does
not enforce traversal or require a particular graph-development edit.

`init` exposes Operator inputs without active state or API calls; `--purpose`
is init-only. `run` requires prepared configuration and instructions, plus the
prepared seed when state is absent. Never copy defaults or repair missing inputs
during `run`; direct the Operator to `init`. `run` initializes missing active state
from the reviewed seed before execution. Preserve existing inputs and active state; seed
edits must not replace developed state. Check for missing state under the worker
identity and distinguish absence from damaged or legacy state. Preserve source
base IRIs when copying validated graph text. Do not reconstruct an original seed
from developed state.

Prune snapshots only after a durable revision commit, under the worker state lock.
Keep the current revision and nearest available parents; never use timestamps to
choose ancestry. `max_revisions` is Operator-controlled (0/unlimited by default).
A cleanup failure returns `retention_warning` on a successful save, not a failed
update. Do not prune model-authored graph content, workspace files, or Host records.

New archive IDs use UTC microseconds plus a UUID. Retain existing paths and support
UUID snapshot names in pruning. Record retention is Host-side and instance-scoped;
`max_records` defaults to 0/unlimited. Prune only identified, closed invocation
records after stop/pause, preserving current records, direct resume sources, and
active invocations. Unknown records are not deletion candidates. Cleanup failures
must not change the run outcome. Keep invocation provenance in revision metadata,
not in the editable Process graph.

State format 2 stores `graph.ttl` and `metadata.json`. Migration requires explicit
entry and instruction choices. Write a durable Host-owned intent before changing
instructions; correlate the worker commit through `migration_id` before recovery.
An uncertain response does not prove rollback. Block execution on unresolved
migration intent. Test migration on fixtures or copies, not active instances.

## Context and tool protocol

Compile the instance's Operator-owned `bootstrap.md` before `system.ttl`, separated
by two newlines, into API instructions. The Process graph is a separate user
message; native tools are separate schemas. Never promote worker statements to
Host authority based on their IRIs. Legacy Markdown instructions remain supported;
explicit adoption must preserve existing state and records.

Fresh cycles receive saved graph state without the previous transcript. Explicit
resume restores an eligible paused transcript using its original instructions;
verify model, resolved API endpoint, execution identity, revision, and graph before
resuming. Refuse endpoint-unknown pauses rather than inferring a historical SDK
environment override. Record the resolved endpoint and pass it explicitly to the SDK;
configuration overrides `OPENAI_BASE_URL`, which overrides the OpenAI default. Do not replay
completed tools or silently resume uncertain completion. After a completed cycle,
discard transient messages. Keep location paths in tool-result metadata and
recompute them after relocation, not in persistent graph content.

`reflect` queues a model-authored message through the normal request loop. Retain
its originating native call and matched output, complete all tool outputs before
appending role messages, and preserve prompt order. Reject reflection combined
with `finish_cycle`. Expose Operator-allowed roles in the schema and validate them
again in the handler. Preserve queued prompts on pause, discard them at fresh-cycle
boundaries. Higher-priority roles do not change physical credential or call controls.

Rate-limit every model request, including reflection continuations. SDK retries
remain disabled. Host retries must count every attempt toward both call limits,
respect minimum spacing and Retry-After, preserve the request, and never replay
completed tools. Log safe classifications and delays, not SDK exception text.
Allowances reset per invocation. Persist journal events before
notifying progress observers; console output must not change execution or resume
behavior when its output stream closes. `--verbose` selects live events; `--json`
selects machine-readable stdout. JSON events must match saved events without
truncation; the final console-only `result` event must not change journal format.
Keep standalone model prose and human prompts out of JSON stdout. Plain `--json` prints only
the final result. Preserve default output when neither flag is supplied.

## Packaging and publishing

Distribution and executable: `bootstrap-graph`; import: `bootstrap_graph`.
Hatch reads the single version source, `src/bootstrap_graph/__init__.py`, through
`[tool.hatch.version]`. Use `hatch version` to inspect it and `hatch version patch`
or `hatch version minor` to update it. Package metadata derives from that source;
do not add a static version to `pyproject.toml`. Use minor pre-1.0 bumps for
interface changes. New milestone tags use `bootstrap-graph-v<VERSION>`; the older
`v0.2.0` tag is a different historical milestone and must not be moved.

Bundle templates directly as package data. Do not add root copies, force-include
mappings, or source-checkout fallbacks. Verify wheel and source installs from an
empty working directory after packaging changes, including `init` and a mocked
run. Check built artifacts with Twine and use explicit filenames for uploads.
The Operator performs PyPI publication. Do not create GitHub Releases or release
ZIPs. Keep private instances, execution transcripts, and credentials out of commits.

Documentation SVGs are generated by `docs/diagrams/render.py`. Commit source and
images together; change an image's filename when its content changes to avoid
GitHub caching. The dashed restart arrow represents the Host starting a fresh
cycle, not a Process graph edge. Include public docs in source distributions.

## Documentation scope

Keep human-facing documentation conventional and useful over time: explain usage,
configuration, behavior, and requirements. Do not add test reports, verification
status, release-readiness notes, or development commentary to the README,
reference, or deployment guide. Record those observations here instead. Research
hypotheses and proposed experiments belong in `docs/research.md`.

Before finishing a documentation change, check for statements that will become
stale after a test or release. Replace temporary status with lasting operational
guidance where needed; omit it otherwise. Keep version numbers only when they
serve a concrete purpose, such as an installation pin or compatibility requirement.

## Live verification record

On 2026-12-20, the Operator reported a successful Bootstrap Graph 0.2.0 check
through OpenRouter using `openai/gpt-4o-mini`: `read_state`, tool-result replay,
and `finish_cycle` completed in two API calls with `model_requested_stop`.
This check did not exercise graph mutation, reflection, or other models.

## Control panel implementation

The panel invokes the same CLI application entry point through an injected
interaction interface; it does not parse console output or redirect global streams.
Keep human input and progress out of the browser server's execution logic. New
messages enter as user messages only at API boundaries after tool results; defer
them during retries so a retry repeats the same request. An Operator pause waits
for tool completion and checkpoints an eligible `operator_stop` transcript.

Use one running instance per panel. Read model-owned state through Executor, even
when the panel Host is root. Keep instance locks and optimistic configuration
writes. Keep loopback Host checks strict by default. Explicit non-loopback binds
accept published authorities, with same-authority HTTP/HTTPS Origin checks and the
random capability path; mutations also require its token header. Graph data must remain
escaped in the sandboxed viewer. Never interpolate it into the parent page as HTML.

The embedded viewer and graph-data layout are adapted from ttl-explorer under MIT;
retain `web_assets/TTL-EXPLORER-LICENSE.txt`. The copy is intentionally bundled,
without depending on ttl-explorer's private CLI module. Review upstream changes
explicitly rather than copying them automatically. Public docs describe operation;
record test observations here.

On 2026-12-20, control-panel verification used synthetic model responses only.
The 226-test suite passed in the checkout and a clean wheel installation. A
standalone installed-wheel launch served the panel assets outside the checkout.
A headless Chrome check rendered the embedded graph, submitted a human answer,
and observed normal completion without browser script errors. Tests also cover
real worker graph mutation, pause/resume without tool replay, input delivery
across retries and spacing, and optimistic configuration writes. Separate-user
panel deployment and a paid end-to-end GUI run have not been exercised.

The panel uses three viewport-height columns. Conversation is independent of
workspace tabs; keep its composer anchored and its waiting indicator available
when collapsed. Column layout preferences are browser-owned UI state, not graph
content. The embedded viewer is adapted with a left details pane and its own
Refresh control. When changing layout, check desktop and narrow geometry, both
drag and keyboard resizing, iframe boundaries, and absence of outer-page scroll.
See `dev/gui-terminology.md` for the shared layout names.

Activity column geometry lives in `web_assets/activity-table.js`. The optional
Node 18+ tests (`tests/test_activity_table.cjs`) run through the Python suite
when a suitable Node executable is present; Node is not an application dependency.
Keep column preferences browser-owned and validate stored values. Live updates
replace table rows, so preserve expanded details by event identity. Column changes
must not alter journal data, collection, or the surrounding page's scroll extent.

On 2026-12-20, the Activity table refinement passed 229 tests in the checkout and
a clean wheel installation, including the optional Node column-geometry cases.
Headless Chrome checks exercised pointer/keyboard resizing, saved/live switching,
expanded details during new events, browser reloads, and contained overflow in a
narrow workspace. These checks used synthetic model responses, not paid calls.

The Instance summary and footer sit outside `#instance-content`, so scrolling
instance controls cannot hide identity/status or Start/Pause/Resume. Hide all three
regions when collapsing that sidebar. At constrained widths, opening a sidebar
prioritizes it over the other sidebar instead of immediately collapsing it again.
The footer follow-up passed the 229-test suite and a synthetic browser check of
button alignment, scrolling, collapse, Start/Pause, and short/narrow windows.

## Human messaging invariants

Advertise `request_message` and `send_message`; retain `ask_human` only as an
unadvertised handler for existing inputs and transcripts. Do not rewrite Operator
inputs or developed graphs when upgrading. The internal terminal reader may keep
its Python `ask_human` name; it is not an advertised model tool.

Expose queued human input in a user-role JSON envelope with its Host-assigned ID.
Only human IDs delivered in the current cycle are valid send reply references.
Checkpoint that ID set for explicit resume; reset it for fresh cycles. The scope
is Host bookkeeping, not extra graph content or a replay of historical messages.

Persist and fsync `message_sent` before UI/console delivery. Acceptance means
Host-recorded, not human-read. Preserve its native acknowledgement in the normal
checkpoint before another request. Resume must not replay completed sends; keep
uncertain before-API or interrupted checkpoints ineligible for automatic replay.
Neither communication tool issues an inner API call or implicitly ends a cycle.

The main composer answers a pending request. Stale submissions keep their draft;
a later submission can queue it with a request reference. Queued input while idle
must not launch an invocation. Distinguish explicit messages from ordinary public
commentary without hiding either. Keep JSON stdout free of standalone sent prose.

On 2026-12-20, human communication verification passed all 246 tests in both the
checkout and a clean wheel installation. Wheel initialization, source archive
rebuild, Twine validation, and documentation checks passed.
Synthetic Chrome checks exercised send/request/reply/continue, reply links, the
shared composer, retained late drafts, and pause/resume without duplicate sends.
No paid model calls were used for these checks.

## Activity navigation

Activity reads the selected invocation journal, avoiding a mixture of events from
successive runs. An empty selector value follows the newest run; explicit paths
remain selected across new runs. A removed archive stays visibly unavailable
rather than silently returning to live activity. Guard asynchronous responses
against changed selections and instance switches. Do not rebuild an unchanged
selector during live updates. Footer Resume availability uses the newest record’s paused checkpoint
flag, independently of Activity selection; recheck the latest record on click.
Full resume validation remains in the Host.

On 2026-12-20, all 246 Python tests passed in the checkout and a clean wheel
installation, including the optional Node navigation checks. Package builds,
source archive rebuild, Twine validation, and documentation checks passed. A synthetic Chrome check covered empty, current/live, earlier selection,
pause/resume, stable history during a new invocation, browser reload, table
resizing, and contained scrolling. No paid calls were made.

## Live update transport

The browser uses one EventSource connection to `api/stream`; commands and journal
retrieval remain HTTP requests. Interaction changes notify a panel condition;
do not acquire the panel lock from an Interaction callback. Snapshot serialization
and socket writes happen outside the notification condition, and writes never
hold execution locks. Stream capacity is capped at 16 viewers, writes time out
after five seconds, and idle streams send a heartbeat every 15 seconds. A closed
viewer does not stop the Host. Server shutdown wakes and closes stream handlers.

Each frame replaces retained UI state and carries a server-epoch/version ID.
Every connection, including reconnects with an old Last-Event-ID, starts with a
fresh snapshot of the bounded buffers. Full historical activity stays in the
invocation journals. No command/tool replay occurs through this transport. Browser
rendering coalesces bursts; preserve historical Activity selections and composer
drafts. Connection status is distinct from execution status. Explicitly notify
Host start and completion; thread liveness alone can race the final notification.

On 2026-12-20, synthetic Chrome checks exercised Activity navigation, pause/resume,
reload, resizing, offline/online reconnection, recovered queued input, retained
drafts, and absence of idle polling. Transport tests cover multiple viewers,
heartbeat/shutdown, buffer-gap reconnects, selection, capacity/origin checks, and
closing a viewer while the Host is waiting for human input. No paid calls were used.

SSE verification passed all 253 tests in the checkout and a clean wheel
installation; wheel initialization, source archive rebuild, Twine validation, and documentation
checks also passed.

On 2026-12-20, consolidated footer controls passed the 253-test suite and Node
navigation checks. Synthetic browser checks covered Start/Pause/Resume, latest-run
resume independent of historical Activity selection, initialization enabling Start,
button tooltips, and one-row fit at 240 px and 200 px sidebar widths. Builds and
documentation checks passed. No paid API calls were used.

## Configuration editing and initialization

`configuration.py` owns the form schema and TOML Kit round trips; validate through
CLI `validate_configuration`. Unknown or invalid content must remain repairable
in raw TOML without silent conversion loss. Form/TOML switching never writes to
disk. Do not drop comments or normalize unchanged numeric spellings. Keep form
fields aligned with supported Host and Limits settings.

GUI initialization reviews defaults first; CLI initialization still prepares
inputs before review. Both call `prepare_inputs` under the instance lock. GUI
initialization writes runtime.toml only if absent and its digest still matches.
Existing configuration requires an explicit save, and purpose cannot replace an
existing seed or active state. Preserve partial failures as partial inputs rather
than overwriting them on retry. Do not replace dangling links or unusable paths.
SSE input revisions refresh clean drafts; preserve dirty drafts and require reload
on conflicts. Start requires ready inputs; mutations remain blocked during a run.

On 2026-12-20, Configuration form work passed all 264 tests in the checkout and
an isolated wheel installation. Formal cases cover comments and numeric spelling,
dotted/inline limits, invalid/unknown fields, defaults without writes, reviewed
purpose/settings, partial input preservation, explicit config save, conflicts,
raw repair, and active-state preservation. Synthetic Chrome checks exercised
form/TOML round trips, comments, invalid draft retention, external-save conflicts,
readonly running controls, graph preservation, and 1440/800/500 px layouts.
Wheel initialization, source archive rebuild, Twine validation, and documentation
checks passed. No paid calls were used.

## Viewer type filters

Ported from Turtle Explorer 705fad0 (0.3.0 candidate), retaining the embedded left
details pane, toolbar, and MIT attribution. Node metadata includes every declared
RDF type with stable full identifiers; legacy kind/group still determine layout
and color. Visibility uses any-enabled semantics, with separate Resource/Literal
categories. Filter nodes and incident edges, never edges merely because their
predicate's node is hidden. Search/full facts still expose hidden resources.

Filter state belongs to the view URL/history, not model state. The parent keeps
filters per instance during its session, passes them into refreshed iframes, and
accepts updates only from that iframe with the matching request ID and instance.
Reject stale/foreign messages; do not grant the sandbox same-origin access.
Show all, empty views, history, and SVG export must use the same visibility state.

Offline Chrome checks covered multi-types, untyped nodes, retained predicate
edges, search/details, empty views, URL reload/history, and filtered SVG output.
Embedded checks covered a real synthetic graph revision, per-instance switching,
stale message rejection, and contained layout. No paid API calls were used.

Turtle Explorer passed 19 tests and artifact checks. Bootstrap Graph passed its
264-test checkout suite plus two focused filter tests, then all 266 tests in a
clean wheel installation. Wheel initialization, source rebuild, Twine validation,
and documentation checks passed.

## Asynchronous browser boundaries

See `dev/review-2026-12-20.md` for the integration review. Configuration editing
tracks changed fields and draft revisions; delayed loads/conversions must not
replace newer edits. Capture instance home and config digest before awaiting.
Keep controls locked during pending config work. Preserve large TOML integers
as strings at the browser boundary and reject unsafe form numeric conversions.

The browser sends URI-encoded `X-Bootstrap-Instance` on per-instance HTTP requests;
validate it under the panel lock. Graph frames carry their expected home in the
query. Explicit select and global status/stream endpoints intentionally follow
the shared panel selection. Clients without a header retain the existing API
behavior; headless clients should supply it when issuing instance-specific work.
No header or view state changes worker permissions or model API controls.

Use one snapshot application path for explicit selection and SSE. Reconnect the
EventSource on cached-page restoration and ignore old source callbacks. Neither
reconnection nor draft recovery may replay commands or tool calls.


## Server launch and directory selection

`--serve` starts without a browser or selected instance. `--open` opts into browser
launch; `--bind` accepts an IP address and defaults to loopback; `--port` defaults
to an available port. CLI commands still default to `.bootstrap`. Wildcard URLs
print loopback for local use and explain published-address substitution. Never
trust forwarded headers implicitly. Keep token paths, mutation token headers, and
same-authority Origin validation on non-loopback binds.

No-selection snapshots must remain usable over SSE. Reject instance operations
until a home is selected. Directory browsing is read-only on the Host filesystem;
creation accepts a single final name under an existing parent and never reuses an
existing path. Creation and selection require an idle panel. New directories have
no inputs until Configuration initialization. Browser-owned recent paths are not
model state; preserve configuration/message drafts and stale-request guards.


TCP/sidebar verification on 2026-12-20 passed all 282 tests against an installed
wheel from outside the checkout, plus 19 Node browser-logic cases. Two asset tests
now read package resources instead of assuming the repository is the working
directory. Real IPv4/IPv6, fixed-port, occupied-port, token, and Origin checks pass.
Chrome exercised empty startup, opening ready inputs, new-directory creation,
reviewed initialization, graph rendering, recent switching, reload, and contained
1440/800/500 px layouts. The packaged UI also passed through a non-localhost HTTP
hostname mapped to loopback; this simulates a published authority, not a container
or proxy deployment. Viewer IDs use getRandomValues so remote HTTP does not depend
on secure-context-only randomUUID. Delayed directory responses cannot replace typed
paths. Builds and Twine checks pass; no paid calls or active instance edits occurred.
That verification used the 0.3.0 release candidate.


## Directory tree

`directory-tree.js` owns lazy folder state, browser root preference, roving focus,
and keyboard navigation. `--browse-root` is serve-only, validated before binding;
without it the Host supplies its launch directory and the browser may prefer a
remembered root. Never treat the root as an access-control boundary or change the
Host/worker working directory to match it. Keep instance selection separate from
folder selection. Tree operations remain available during a run; opening/creating
instances retain Host idle checks and browser draft protection.

Each folder request has a ticket and root generation. Late responses cannot
replace a newer tree; collapsing while loading must stay collapsed. Refresh the
selected folder without recursively scanning children; retain usable cached
branches and show errors inline. Detect ancestor links when expanded, not through
an eager filesystem crawl. Use textContent for folder names. Preserve tree scroll
and focus across updates; selecting a row should not rebuild it and disrupt
pointer interactions. Browser-owned tree preferences never enter model context.


Directory-tree verification on 2026-12-20 passed all 285 Python tests in the
checkout and against an installed wheel from outside the checkout, plus 30 Node
cases. Chrome checks exercised root precedence, lazy expansion, keyboard and
pointer selection, literal folder labels, draft preservation, creation beneath
the selected folder, root changes, reload, and recent shortcuts. A scripted
request_message kept a run active while browsing remained available and switching
and creation stayed disabled. Pause restored those actions. The packaged UI passed
1440/800/500 px overflow checks. Builds and Twine validation passed. No paid model
calls or existing private-instance changes were made. That verification used
the 0.3.0 release candidate.


## Release preparation: 0.3.0

Release milestone tag: `bootstrap-graph-v0.3.0`. The existing candidate version
is already 0.3.0; no further bump is needed. Preserve older `v*` tags. Public PyPI
metadata reported 0.2.0 as the latest published version during preparation.

All 285 tests passed against the release wheel installed outside the checkout.
The wheel and source archive independently passed initialization and a scripted
first run, including saved graph state, packaged GUI assets, and server binding.
Twine validation passed. Exact UTF-8 README content, current viewer/tree assets,
entry point, version metadata, and exclusion of private instance directories were
checked in the artifacts. No paid model calls were used.

The Operator performs the remaining PyPI upload with these explicit artifacts:
`dist/bootstrap_graph-0.3.0-py3-none-any.whl` and
`dist/bootstrap_graph-0.3.0.tar.gz`. Release preparation is not confirmation of
publication; check PyPI before choosing a subsequent version.
