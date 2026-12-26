# Agent development instructions

This document is maintained by agents for agent-led development. It is not part
of the Operator documentation. Read the sections relevant to the change; historical
verification is indexed separately in [.agents/dev/README.md](dev/README.md).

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

Development notes and working plans belong in `.agents/dev/`; keep Operator documentation
in `docs/`. See `.agents/dev/README.md` for the development workspace index.

- `src/bootstrap_graph/cli.py`: commands, input selection, initialization, migration.
- `records.py`: read-only invocation listing, event filtering, and summaries.
- `runtime.py`: provider adapter, shared messaging services, checkpoints, and event journal.
- `graph_runtime.py`: graph-mode requests, input delivery, fresh cycles, and checkpoints.
- `graph_frame.py`, `graph_presentation.py`, `graph_exchange.py`: framing, selective edits, stable serialization, action transactions, and recovery.
- `graph_reflection.py`: pending graph-resident self-prompts and handoff consumption.
- `turtle_transcript.py`, `transcript_exchange.py`, `transcript_runtime.py`: default accumulating Turtle source, comment controls, durable actions and explicit consolidation. Explicit `graph` execution retains the per-action compatibility protocol.
- `retries.py`: retry classification, header parsing, and exponential backoff.
- `diagnostics.py`: allowlisted, bounded provider error fields with credential redaction.
- `web.py`, `interaction.py`, `viewer.py`, and `web_assets/`: TCP control panel, human inbox, and embedded viewer.
- `configuration.py`: form schema and lossless TOML previews through TOML Kit.
- `endpoints.py`: URL validation, normalization, and explicit endpoint selection.
- `archives.py`: UTC archive naming and Host-owned record retention.
- `executor.py` and `worker.py`: identity boundary and worker operations.
- `worker.py`: graph validation, revision storage, and shell execution.
- `host_graph.py`: System graph validation and bootstrap compilation.
- `reflection.py`: validation of the inactive compatibility setting in older graph configs.
- `src/bootstrap_graph/templates/`: authoritative bundled Operator inputs.
- `docs/reference.md`: commands, arguments, configuration, tools, execution behavior.
- `docs/deployment.md`: separate-user installation and verification.
- `docs/research.md`: hypotheses and unresolved questions.

Module filenames above are relative to `src/bootstrap_graph/`. Keep public
interface details in the reference rather than duplicating them here. Templates
are not instructions for development agents.

## Identity and filesystem boundary

Update repository knowledge graphs only when the Operator requests it or approves
a proposed update; do not maintain them automatically after routine edits.

The Host owns Operator inputs, the instance lock, migration intent, graph-exchange
recovery metadata, and execution records. The worker owns revision state and its workspace. Production uses root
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

Graph exchange binds each submission to the model-visible saved revision. Keep
worker CAS checks and Host transaction recovery; never authorize an unseen edit by
reading the latest revision after the request. See graph_exchange.py and its tests.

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

Explicit execution_protocol="graph" or "turtle_transcript" may execute. Each
requires matching System instructions; protocol changes do not convert inputs or
state. Missing or native protocols in legacy configurations remain inspectable but cannot execute. Keep
reflection_roles validated as inactive compatibility data; omit it from new
inputs and form controls. Retain graph_exchange_v1 and state format 2 compatibility.

Graph-mode instructions append exchange.md; transcript instructions append the
comment-only transcript-contract.ttl. Do not send native tool
schemas. Each accepted submission saves its proposal and actual action outcome
before fresh graph-only context in that compatibility profile. Preserve literal body bytes, inherited prefix
scope, revision binding, conservative recovery, and worker identity checks. Human
input is committed once; never reinsert it after model pruning. Keep the protected
transaction ledger compact and separate from model-authored history. Reflect saves a
model-authored literal-body prompt and pending graph marker in the same proposal
commit. Keep it pending across errors and pauses until a subsequent submission is
accepted; consuming the marker does not prove semantic reflection. Do not recreate
model-pruned history or execute a self-prompt as a worker command.

Turtle transcript work appends exact source and actual result comments until an
explicit consolidation starts fresh graph context. Bind every submission and
worker save to the inspected revision, exact source digest and base IRI. Read raw
UTF-8 bytes without universal-newline normalization. Recover only known outcomes;
explicit Resume must not dispatch a later invocation's pending transaction. Keep
pending execution identity fixed. Quiescent state can be rebound on a fresh Start.
Use peek/ack for the GUI inbox: persist a batch before acknowledging it, and drain
durable backlog before accepting another full batch. Preserve arbitrary human
literal content through Turtle escaping and consolidation. Interpret prune operands
in the scope at their block, not after subsequent prefix/base declarations.

New transcript System templates contain their own Bootstrap comments. Send that
source unchanged, then append the exchange contract. Select assembly by the
declared protocol, not by comment wording. Preserve separate bootstrap.md inputs in existing instances;
compile them before system.ttl without rewriting either file. The Process graph is a separate user message.
Never promote worker statements to Host authority based on their IRIs. Legacy
Markdown instructions are supported only for explicit graph execution. System adoption
must validate the selected protocol before replacing instructions.

Consolidation starts a fresh Turtle transcript cycle without temporary comments.
Ordinary appends retain working comments. Compatibility graph cycles receive
saved RDF without the previous exchange transcript. Explicit
resume restores an eligible paused transcript using its original instructions;
verify model, resolved API endpoint, execution identity, revision, and graph before
resuming. Refuse endpoint-unknown pauses rather than inferring a historical SDK
environment override. Record the resolved endpoint and pass it explicitly to the SDK;
configuration overrides `OPENAI_BASE_URL`, which overrides the OpenAI default. Do not replay
completed tools or silently resume uncertain completion. After explicit transcript consolidation,
discard temporary comments; ordinary appends and stop/wait retain them. Keep location paths in tool-result metadata and
recompute them after relocation, not in persistent graph content.

Rate-limit every model request. SDK retries
remain disabled. Host retries must count every attempt toward both call limits,
respect minimum spacing and Retry-After, preserve the request, and never replay
completed tools. Log classifications, delays, and bounded structured provider fields through
`diagnostics.py`; never log raw SDK exception text, HTTP headers, or whole error
bodies. Redact known credentials before truncation and keep retry classification
independent of diagnostics.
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

Documentation SVGs are generated by `docs/images/render.py`. Commit source and
images together; change an image's filename when its content changes to avoid
GitHub caching. The dashed restart arrow represents the Host starting a fresh
cycle, not a Process graph edge. Include public docs in source distributions.

## Documentation scope

Treat tracked `.agents/` material as public-facing source: humans and other agents
may review it. Curate research into self-contained notes with methods, observations,
limits, and evidence availability. Exclude personal discussions, correspondence,
credentials, raw session records, and unnecessary private deployment references.
Review selected content rather than copying private research directories wholesale.


Keep human-facing documentation conventional and useful over time: explain usage,
configuration, behavior, and requirements. Do not add test reports, verification
status, release-readiness notes, or development commentary to the README,
reference, or deployment guide. Record those observations in `.agents/dev/` instead. Research
hypotheses and proposed experiments belong in `docs/research.md`.

Before finishing a documentation change, check for statements that will become
stale after a test or release. Replace temporary status with lasting operational
guidance where needed; omit it otherwise. Keep version numbers only when they
serve a concrete purpose, such as an installation pin or compatibility requirement.

Keep `docs/reference.md#activity-events` aligned with emitted journal event names,
fields, and triggers. Distinguish saved journal events from live GUI notices and
console-only summaries.
Build each API body through the adapter’s `prepare_request`, journal it as
`api_request.request`, then pass that same body to `respond_request`. Do not
reconstruct a logging-only payload or include transport credentials or headers.

## Control panel implementation

The panel invokes the same CLI application entry point through an injected
interaction interface; it does not parse console output or redirect global streams.
Keep human input and progress out of the browser server's execution logic. New
messages enter the graph only at API boundaries; defer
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
record test observations in `.agents/dev/verification-history.md`.

The panel uses three viewport-height columns. Conversation is independent of
workspace tabs; keep its composer anchored and its waiting indicator available
when collapsed. Column layout preferences are browser-owned UI state, not graph
content. The embedded viewer is adapted with a left details pane and its own
Refresh control. When changing layout, check desktop and narrow geometry, both
drag and keyboard resizing, iframe boundaries, and absence of outer-page scroll.
See `.agents/dev/gui-terminology.md` for the shared layout names.

Activity column geometry lives in `web_assets/activity-table.js`. The optional
Node 18+ tests (`tests/test_activity_table.cjs`) run through the Python suite
when a suitable Node executable is present; Node is not an application dependency.
Keep column preferences browser-owned and validate stored values. Live updates
replace table rows, so preserve expanded details by event identity. Column changes
must not alter journal data, collection, or the surrounding page's scroll extent.

The Instance summary and footer sit outside `#instance-content`, so scrolling
instance controls cannot hide identity/status or Start/Pause/Resume. Hide all three
regions when collapsing that sidebar. At constrained widths, opening a sidebar
prioritizes it over the other sidebar instead of immediately collapsing it again.

## Human messaging invariants

Both execution profiles offer `request_message` and `send_message` actions. Do not rewrite
Operator inputs or developed graphs when upgrading. The default `human.ask_human` callback is non-interactive: return `unavailable`
without terminal access, regardless of TTY status or output flags. GUI and
headless API runs inject the Interaction callbacks; preserve their waiting,
typing, and messaging behavior. Do not restore terminal prompting in direct runs.

Save queued input as a graph resource with its Host-assigned ID.
Only human IDs delivered to the same instance are valid send reply references.
Keep IDs valid across cycles, invocations, and Host restarts in the private
`human-message-ids.sqlite3` index. Store no message text or reasoning there; never
inject its contents into fresh context. The CLI instance lock serializes writers.
Create the database with mode 0600 and keep it Host-owned, outside the worker's
writable state/workspace and independent of execution-record retention. Checkpoint
in-memory delivered IDs for explicit resume and register restored IDs as needed.
The model must preserve its own references in the graph. Do not replay old messages
or silently migrate unrelated Host records into model context.

Persist and fsync `message_sent` before UI/console delivery. Acceptance means
Host-recorded, not human-read. Preserve its durable acknowledgement in the normal
checkpoint before another request. Resume must not replay completed sends; keep
uncertain before-API or interrupted checkpoints ineligible for automatic replay.
Neither communication action issues an inner API call. Save its actual result
before the next model request; transcript appends remain in the same cycle. Historical native journals remain read-only evidence.

The main composer answers a pending request. Stale submissions keep their draft;
a later submission can queue it with a request reference. Queued input while idle
must not launch an invocation. Distinguish explicit messages from ordinary public
commentary without hiding either. Keep JSON stdout free of standalone sent prose.

## Activity navigation

Activity reads the selected invocation journal, avoiding a mixture of events from
successive runs. An empty selector value follows the newest run; explicit paths
remain selected across new runs. A removed archive stays visibly unavailable
rather than silently returning to live activity. Guard asynchronous responses
against changed selections and instance switches. Do not rebuild an unchanged
selector during live updates. Footer Resume availability uses the newest record’s paused checkpoint
flag, independently of Activity selection; recheck the latest record on click.
Full resume validation remains in the Host.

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

## Viewer type filters

Ported from Turtle Explorer commit 705fad0, retaining the embedded left
details pane, toolbar, and MIT attribution. Node metadata includes every declared
RDF type with stable full identifiers; legacy kind/group still determine layout
and color. Visibility uses any-enabled semantics, with separate Resource/Literal
categories. Filter nodes and incident edges, never edges merely because their
predicate's node is hidden. Search/full facts still expose hidden resources.

Node text defaults to Name only; explicit URL/history choices take precedence.
Filter and node-text state belong to the view URL/history, not model state. The parent keeps
these preferences per instance during its session, passes them into refreshed iframes, and
accepts updates only from that iframe with the matching request ID and instance.
Reject stale/foreign messages; do not grant the sandbox same-origin access.
Show all, empty views, history, and SVG export must use the same visibility state.

A hidden graph iframe has zero viewport dimensions. Defer fitting a new view until
positive dimensions are observed. Retain the last usable viewport size across
hide/show and preserve zoom and the graph point at its center on resize. Do not
auto-fit an existing view merely because its tab became visible.

## Asynchronous browser boundaries

See `.agents/dev/review-2026-12-20.md` for the integration review. Configuration editing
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
same-authority Origin validation on non-loopback binds. Viewer request IDs must
also work on remote HTTP: use getRandomValues, not secure-context-only randomUUID.

No-selection snapshots must remain usable over SSE. Reject instance operations
until a home is selected. Directory browsing is read-only on the Host filesystem;
creation accepts a single final name under an existing parent and never reuses an
existing path. Creation and selection require an idle panel. New directories have
no inputs until Configuration initialization. Browser-owned recent paths are not
model state; preserve configuration/message drafts and stale-request guards.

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

## CLI inspection and API clients

Keep `runs`, `summary`, and `events` read-only and independent of Executor, API
credentials, and execution-configuration validation. Explicit `--log-dir` must
allow inspection even with malformed runtime.toml. Match tool IDs together with
cycle numbers; do not infer API purpose from adjacency. Preserve full payloads.
Use `record.json.instance_home` for shared-log ownership; the home’s own records
directory also accepts unknown legacy or relocated records. GUI readers remain bounded.

Keep command-specific help and structured `--json` errors aligned with
`docs/reference.md`. `--serve --json` prints one connection descriptor on stdout;
other server diagnostics must not corrupt it. Maintain `docs/api.md` alongside
HTTP/SSE routes. `api/state` uses the same Executor boundary as the viewer. A
queued-message acknowledgement is not delivery to the model and never starts a run.

Execution and inspection must share records-path resolution: default to
`<home>/records`; resolve a configured relative `log_dir` beside its selected
configuration. Preserve repeated `--event` / `--tool` values across root and
subcommand parsers. Tool filters correlate human reply IDs and delivery notices
as well as native call IDs. Do not report unreadable or non-directory record
paths as empty histories. Include pipeline-friendly examples in the reference.

## Container deployment

Dockerfile builds a wheel into a root-owned installation, then runs the existing
Host as root and tools as bootstrap-worker (UID/GID 10001). Compose uses a named
volume, loopback port publication, no-new-privileges, and SIGINT shutdown with a
grace period. No model work starts just because the server or container restarts.
Keep VPN specifics and credentials outside the image and repository. The
.dockerignore allowlist must exclude local instances, environment files, Git
metadata, installed skills, and execution records from the build context.

`--worker-user` is an init/server default for new configuration, never a run-time
identity override or an edit to existing configuration. Both GUI and CLI share
prepare_inputs. Root initialization may provision missing direct children of a
protected root-owned home using directory FDs and O_NOFOLLOW. Change ownership
only on newly created directories; never recurse, open existing worker-owned
contents, or provision arbitrary external paths. Keep runuser resolution limited
to trusted /usr/bin/runuser and /usr/sbin/runuser locations.

After container changes, build the image and run the opt-in integration diagnostic.
Also run it for cycle-boundary, messaging, or resume changes when Docker is
available; its scripted provider must follow the current tool protocol:

```bash
docker build -t bootstrap-graph:local .
python tests/container_smoke.py --image bootstrap-graph:local
```

It uses temporary Docker resources and a scripted HTTP provider, not paid model
calls. Check real worker permissions, initialization, messaging, graph mutation,
graceful shutdown, persistent data, and resume without tool replay. The optional
--browser mode requires Playwright and an installed Chromium/Chrome browser.
Record results in .agents/dev/verification-history.md, not in the deployment guide.
