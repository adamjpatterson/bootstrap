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
