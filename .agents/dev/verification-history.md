# Verification history

Historical observations, not current instructions or a substitute for rerunning
checks. Read only when investigating a covered behavior or prior verification.

## Live verification record

On 2026-12-20, the Operator reported a successful Bootstrap Graph 0.2.0 check
through OpenRouter using `openai/gpt-4o-mini`: `read_state`, tool-result replay,
and `finish_cycle` completed in two API calls with `model_requested_stop`.
This check did not exercise graph mutation, reflection, or other models.

## Control panel implementation

On 2026-12-20, control-panel verification used synthetic model responses only.
The 226-test suite passed in the checkout and a clean wheel installation. A
standalone installed-wheel launch served the panel assets outside the checkout.
A headless Chrome check rendered the embedded graph, submitted a human answer,
and observed normal completion without browser script errors. Tests also cover
real worker graph mutation, pause/resume without tool replay, input delivery
across retries and spacing, and optimistic configuration writes. Separate-user
panel deployment and a paid end-to-end GUI run have not been exercised.

On 2026-12-20, the Activity table refinement passed 229 tests in the checkout and
a clean wheel installation, including the optional Node column-geometry cases.
Headless Chrome checks exercised pointer/keyboard resizing, saved/live switching,
expanded details during new events, browser reloads, and contained overflow in a
narrow workspace. These checks used synthetic model responses, not paid calls.

The footer follow-up passed the 229-test suite and a synthetic browser check of
button alignment, scrolling, collapse, Start/Pause, and short/narrow windows.

## Human messaging invariants

On 2026-12-20, human communication verification passed all 246 tests in both the
checkout and a clean wheel installation. Wheel initialization, source archive
rebuild, Twine validation, and documentation checks passed.
Synthetic Chrome checks exercised send/request/reply/continue, reply links, the
shared composer, retained late drafts, and pause/resume without duplicate sends.
No paid model calls were used for these checks.

## Activity navigation

On 2026-12-20, all 246 Python tests passed in the checkout and a clean wheel
installation, including the optional Node navigation checks. Package builds,
source archive rebuild, Twine validation, and documentation checks passed. A synthetic Chrome check covered empty, current/live, earlier selection,
pause/resume, stable history during a new invocation, browser reload, table
resizing, and contained scrolling. No paid calls were made.

## Live update transport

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

Offline Chrome checks covered multi-types, untyped nodes, retained predicate
edges, search/details, empty views, URL reload/history, and filtered SVG output.
Embedded checks covered a real synthetic graph revision, per-instance switching,
stale message rejection, and contained layout. No paid API calls were used.

Turtle Explorer passed 19 tests and artifact checks. Bootstrap Graph passed its
264-test checkout suite plus two focused filter tests, then all 266 tests in a
clean wheel installation. Wheel initialization, source rebuild, Twine validation,
and documentation checks passed.

## Server launch and directory selection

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

## Version 0.3.0 publication

The Operator confirmed PyPI publication after release preparation. The milestone
tag is `bootstrap-graph-v0.3.0`; preparation and publication are complete.

All 285 tests passed against the release wheel installed outside the checkout.
The wheel and source archive independently passed initialization and a scripted
first run, including saved graph state, packaged GUI assets, and server binding.
Twine validation passed. Exact UTF-8 README content, current viewer/tree assets,
entry point, version metadata, and exclusion of private instance directories were
checked in the artifacts. No paid model calls were used.

## Code review — 2026-12-21

Reviewed Host execution, worker/state boundaries, packaging, and browser code.
Corrected legacy error guidance to name the directory tree and New instance,
and corrected cycle-limit help: reaching that limit stops the invocation.
The final checkout run passed 285 Python tests; all 30 Node cases, package builds,
and Twine checks passed. No paid calls, deployment checks, or fresh browser
interaction checks were performed in this review.

## Hidden graph viewport — 2026-12-21

Reproduced the Operator’s sequence in Chrome: start from Activity, complete a
scripted read/update/finish run, then return to Graph. The iframe reloaded on a
saved revision while hidden and fitted to zero dimensions, leaving a tiny graph
at the corner. A temporary instance and synthetic credentials were used; no paid
calls or existing instance changes were made.

The embedded viewer now defers fitting until visible. ResizeObserver retains the
last usable dimensions and preserves pan/zoom and the graph point at the center
when resizing an existing view. Hidden layout does not change sidebar preference.
Chrome checks covered the reported sequence, repeated switches after manual pan
and zoom, and resizing while hidden. Turtle Explorer shares the fitting code;
the same correction and a hidden-iframe browser regression were applied there.

Verification passed: 286 Bootstrap Graph Python tests, 30 Node cases, package
builds and Twine checks; Turtle Explorer passed 25 tests with its optional Chrome
suite enabled. No release or publication was performed.

## Inspectable API requests — 2026-12-21

Renamed the emitted `api_requested` event to `api_request`. The adapter builds a
request body once; the Runtime journals it under `request` and passes that body to
the SDK adapter. Activity summarizes model, call number, and input bytes while
keeping the full event expandable. The event reference covers all 22 saved types,
request body fields, and the separate GUI/console-only outputs.

Mock HTTP transport verified equality between logged bodies and SDK JSON on each
attempt, including retries, without transport headers or credentials in the body.
Regression checks also cover copying mutable inputs, optional reasoning settings,
tool-result continuation, concise summaries, and existing JSON/journal equality.
Chrome exercised a temporary scripted read/update/finish run and expanded all
three request events; the graph tab regression remained fixed. No paid calls or
existing instance changes occurred.

All 289 Python tests and 30 Node cases passed. Builds, Twine validation, event
inventory coverage, new reference anchors, and diff formatting checks passed.
The viewport correction and API request changes were verified independently.

## Release preparation: 0.4.0 — 2026-12-21

Minor version bump for the `api_request` event name and full request body. The
release also includes deferred viewport fitting and the Activity event reference.
All 289 tests passed against the wheel installed outside the checkout. Independent
wheel and source-archive installations passed initialization, a scripted first run,
request-journal checks, GUI asset checks, and server binding. No paid calls were
made. Builds and Twine checks passed; version metadata, entry point, README,
reference inclusion, source/asset equality, and private-file exclusion were checked.

Milestone tag: `bootstrap-graph-v0.4.0`. PyPI upload is performed by the Operator;
no upload was performed during this preparation.

## Instance-scoped reply references — 2026-12-21

Addressed explorer_2’s rejected reply to human input from an earlier cycle. The
Host keeps delivered human IDs valid across fresh cycles and subsequent runs.
`human-message-ids.sqlite3` stores only IDs under the instance home, mode 0600,
independent of graph revisions and execution-record retention. There is no log
scan, automatic graph mutation, old-message replay, or registry injection into
model context. Identifiers are recorded as input is delivered; existing experiment
records were not backfilled or edited.

Regression cases cover requested answers across cycles, new Runtime/channel
instances, graph-only input, private ID-only storage, moved homes, deleted records,
and rejection of unknown IDs, model-message IDs, and IDs from another instance.
The final 294-test suite passed, including 21 messaging tests and explicit
corrupt-index errors, along with 30 Node cases, package builds, Twine checks,
and documentation/diff checks. The bug fix is versioned 0.4.1. Chrome verified a linked reply in cycle two and
another after a complete Host restart, using a temporary scripted instance.
No paid calls or existing instance changes were made. Separate-user deployment
of the new index was not exercised. Reflection behavior was not changed.

## Non-interactive CLI and Host API — 2026-12-21

Direct CLI runs no longer read or prompt on a terminal. Both `request_message`
and the unadvertised `ask_human` compatibility handler return `unavailable` unless
an interaction callback is injected. GUI/headless HTTP clients retain the same
question, typing, answer, queue, linked-reply, pause, and resume machinery.
No Process graph, System graph, or developed instance was changed.

Added `runs`, `summary`, and `events` for read-only investigation without model
credentials or worker startup. Tool filters correlate cycle/call IDs; summaries
recompute recorded counts without attributing model reasoning. Shared log readers
check instance ownership; the private home records directory retains visibility
of legacy and relocated records. Full CLI journals and bounded GUI retrieval
remain distinct. Incomplete final lines are skipped; complete malformed lines
are reported by CLI inspection. JSON errors and command-specific help are covered.

`--serve --json` emits a connection descriptor for external clients. The API now
also exposes current graph JSON and returns queued-message IDs immediately.
`docs/api.md` specifies routes, snapshots, selection guards, configuration digests,
message lifetime, and an executable-style standard-library example. This does not
add a new execution engine, durable inbox, or remote-authentication layer.

Scripted HTTP integration verified a request/answer/send/finish exchange without
a browser. A real temporary subprocess verified startup discovery, JSON-only
stdout, successful status retrieval, and clean shutdown. Existing SSE and GUI
regressions remain part of the suite. No paid model calls were made. The Reflect
investigation is still outstanding; this refactor improves access to its evidence
without enforcing graph traversal.

Final checks passed: 304 Python tests, 30 Node cases, wheel/source builds, Twine,
and local documentation links/anchors. A wheel installed into a temporary target
outside the checkout successfully loaded packaged code, initialized an instance,
listed empty records, and displayed the new command help. API documentation is
included in the source archive. Changes remain uncommitted for review; the
package version and publication state were not changed.

## CLI workflow review — 2026-12-21

Reviewed direct execution, JSON/JSONL streams, exit statuses, saved-state and
journal inspection, and the HTTP/SSE route for live interaction. Found and fixed
four concrete inspection gaps: alternate-config default record paths differed
from execution; root/subcommand repeated filters dropped earlier values; human
replies and failed-delivery notices were missing from their tool-filtered view;
unreadable/non-directory record paths could be reported as empty histories.
Regression tests cover these cases, including parser reuse and no worker/model
startup. The reference now includes `jq` pipelines and Bash `pipefail`.

No additional CLI control layer was introduced. Live message delivery and
cooperative pause/resume remain available through the documented Host API;
direct runs and read-only inspection retain their distinct responsibilities.

Review verification passed: 308 Python tests and valid wheel/source builds with
Twine checks. Real installed-wheel subprocesses piped `runs`, `summary`, and
filtered `events` through `/usr/bin/jq`; alternate configuration and split repeated
filters selected the expected records and events. No paid calls or existing
instance changes occurred. Review fixes remain uncommitted with the preceding
CLI/API work.

## Basic container deployment — 2026-12-21

Added a source-built Python 3.13/Debian image and Compose service. The image
installs a wheel into a protected environment, creates bootstrap-worker UID/GID
10001, uses the existing root Host and runuser worker path, and serves JSON
connection discovery on TCP 8080. Compose publishes on loopback, uses a named
volume and init process, sets no-new-privileges, and requests SIGINT shutdown
with a two-minute grace period. No model run starts automatically.

Container use exposed two setup requirements. The new --worker-user init/server
default prepares only new configuration; existing settings are preserved. Shared
initialization creates missing worker-owned direct-child state/work directories
under a protected root-owned home using directory FDs and O_NOFOLLOW. It does not
recurse, change existing ownership, or provision custom external paths. Debian
places runuser in /usr/sbin; Executor now selects only the known /usr/bin or
/usr/sbin locations and reports a missing utility clearly.

Built and exercised the actual image through public CLI and HTTP interfaces,
with a scripted provider and dummy credentials. The worker ran as UID 10001,
imported RDFLib, read the current graph, wrote its workspace, and could not read
Host environment/inputs/records or write the installation. The scripted workflow
accepted a human answer, saved a graph revision, sent a linked reply, and stopped.
A second invocation was stopped while waiting for input. After container restart,
the graph revision and workspace counter persisted; explicit resume completed
without repeating the shell action. Chrome loaded the graph and linked reply
without page errors; screenshot saved outside the repository.

The supplied Compose service was also started in a separate disposable project.
Verified its GUI/API initialization defaults, loopback port mapping, named volume,
init process, no-new-privileges setting, and clean SIGINT exit. All temporary
containers, volumes, and networks were removed. The local image tags remain for
Operator use. No paid API calls, real credentials, existing instances, or VPN
settings were involved. VPN routing/authentication remain deployment-specific
future work. The native regression suite passed all 315 tests.

## Default action routing and provider diagnostics — 2026-12-22

The bundled Act procedure now identifies reads, saves, and checks as actions.
Preserve identifies information to retain and routes required tools through Act,
so results return through Reflect. Topology, editable procedures, and existing
instance inputs/state are unchanged. The README and execution reference describe
the same route; no diagram edges changed.

API errors retain allowlisted request_id, error_code, error_param, and error_message
when available. Diagnostics redact configured credentials, credential-shaped
strings, and credential values found in the Host environment before truncation.
Messages are capped at 2048 characters, other fields at 256, and control characters
are removed. Unknown error bodies and raw SDK exception text remain omitted.
Activity summaries and readable progress expose the same saved diagnostics.
Retry classification, limits, and pause/resume behavior are unchanged.

All 321 Python tests passed, including Node-backed browser logic tests, SDK mock
transport credential redaction, nested compatible-provider bodies, diagnostic
limits, and non-retry of HTTP 400. Wheel and source builds passed Twine validation.
A wheel installed with its declared dependencies into a disposable virtual
environment outside the checkout loaded version 0.5.0, the revised graph, and
diagnostics, and completed CLI initialization.
The release image passed the scripted Docker integration diagnostic: real worker
permissions, initialization, graph mutation, messaging, persistence, graceful
shutdown, and resume without completed-tool replay. Disposable containers and
volumes were removed; the running deployment was unchanged. No paid model calls
were made during release checks.

Version 0.5.0 is set through Hatch's single-source version mechanism. The minor
release includes the previously committed container/worker-user interface. The
Operator performs PyPI upload; no GitHub Release or release ZIP is created.


## 2026-12-22 — Host-managed graph-save mechanics (0.6.0)

Native update_state omits model-supplied revision IDs. Runtime binds saves to the
snapshot supplied at the model-request boundary, logs that precondition separately,
and preserves worker-side compare-and-swap. Multiple calls in one response share
the same binding. Successful reads/saves inform the next request; failed or
uncertain writes do not authorize an unseen state. Explicit worker and migration
clients retain their own preconditions. Historical matching native arguments are
accepted, but cannot override the bound snapshot.

New set_turtle replaces complete values for model-selected subject/property pairs.
The worker matches old values under its lock; other pairs remain untouched. It is
exclusive of add/remove patches and whole-graph replacement. Exact removals remain
strict, blank-node input is rejected, and the final entry contract is validated.
Bundled persistence instructions and reference examples describe the interface.

All 339 tests passed, including 11 real-worker Host-binding tests and seven
property-set tests. Cases cover external writes, explicit refresh, multiple calls
per response, fresh cycles, resume, API retries, unknown committed results,
multi-value replacement, relative IRIs, entry changes, rejected modes and unchanged
state on failure. The legacy instruction fixture was retained; its intent comparison
now accounts for the explicit Host-bookkeeping wording.

The isolated container image passed the scripted production-boundary diagnostic:
GUI/API initialization, real worker permissions, native set_turtle without a
revision argument, messaging, durable state, graceful stop and resume without
completed-tool replay. It used temporary resources and no paid model calls; the
running deployment was not replaced. Wheel/source artifacts were built and checked
with Twine. A private disposable replay preserved the original failure: after
removing the ID-copy requirement, the old exact-removal patch still failed on a
misquoted old value. An explicitly requested set operation using the new values
succeeded and preserved all unselected properties. This is functional verification,
not a new behavioral trial or a repair to the old experiment.

The delegation audit and deferred candidates are in host-bookkeeping.md. Version
0.6.0 is set through Hatch because the native tool interface changed. The Operator
performs publication; no GitHub Release or release ZIP was created.

## 2026-12-23: 0.7.0 container protocol follow-up

The optional container smoke provider still assumed update_state returned into
the same cycle. Updated its message/save order and fresh receipt handling;
asserted the next API input is exactly the committed graph and receipt. Real
Docker identity checks, graph persistence, messaging, graceful restart and resume
without shell replay pass with temporary resources and a dummy provider. The
complete standard suite still passes 356 tests. No application change or version
bump was needed. MAINTENANCE now calls for this diagnostic on execution-protocol
changes even when the Dockerfile itself is unchanged.


## 2026-12-25: explicit graph-linked file retention

Clarified both bundled System graphs and the fixed graph-exchange action description:
the active graph retains enough understanding, qualifications, next-step information
and descriptive links for continuation; detailed knowledge, evidence and model-authored
history may live in workspace files. Files persist but are not automatically loaded
or merged into the active graph. Placement and pruning remain model choices.
The reference now documents these existing capabilities and the file-read limit.

All 413 Python tests passed. After a final line-wrap edit, all 18 host-graph tests
passed again. Wheel and source builds passed Twine validation. No execution code,
tool schema, active instance, container, version number or live model behavior was
changed or tested. Built artifacts retain the development version and are not a
new publication candidate. The behavioral offloading comparison remains to be run
with explicitly recorded instruction variants.


## 2026-12-25: tracked agent workspace

Moved maintenance guidance and development notes under .agents/, keeping root
AGENTS.md as the entry point. Updated Markdown destinations, standing repository
paths, README links, and explicit source-distribution includes. Local skill
installations and the uncurated reference screenshot remain ignored.

The older local agent-first installation was preserved under ignored .archive/;
the local skill path now links to the maintained sibling checkout. AGENTS.md also
links upstream for other clones. The symlink does not fetch remote updates and is
not distributed with the project.

Relative Markdown links and source/wheel contents were checked. Both artifacts
passed Twine validation. Each was installed into a temporary virtual environment
using the existing development dependencies, then initialized and ran a scripted
graph-mode stop from an empty working directory with network requests blocked.
The imported application came from the temporary installation, not the checkout.
No model API calls, instance mutations, or container replacement were involved.
No application execution code changed after the preceding 413-test verification.

## 2026-12-25: optional file-resource descriptions

Both bundled persistence instructions now encourage dedicated file resources when
separate descriptions or relationships would help later work, while allowing
related files to share a sufficient description. The reference explains this
optional convention. No schema, node-per-file requirement, Host behavior, existing
instance input, or running container was changed.

All 413 Python tests passed. Both System graphs parsed as Turtle; wheel/source
builds and Twine checks passed. This verifies packaging and mechanics, not a
behavioral effect of the added guidance. No paid comparison or release was made.
