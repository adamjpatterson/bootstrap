# Turtle transcript implementation

Historical implementation record, including prototype checks, independent review,
and promotion to the public default. Stage-specific statements describe the state
at that point. The [Operator reference](../../docs/reference.md#turtle-transcript)
is the current interface contract.

## Stages

1. **Parser and consolidation — verified.** New proposals append exact source.
   Real comment spans come from RDFLib parsing, not a line regex over literals.
   One command, prune/add consolidation, stop/wait and Host-only result controls
   are distinguished. Prefix/base scope, literal hashes, boundary collisions and
   anonymous-node restrictions have focused checks.
2. **Worker transactions — verified for shell.** An opt-in source-preserving
   worker save leaves existing `update_state` behavior unchanged. Host intent,
   execution claim, actual outcome and final source are durably correlated.
   Interrupted commits recover; uncertain execution is never automatically repeated.
   State changes that preserve RDF meaning but alter source still conflict.
3. **Live mechanics — passed one trial.** Four model calls, no rejected proposals:
   create/inspect a file, consolidate retained findings, verify again, stop. The
   task explicitly requested a handoff, so this is not evidence of a preferred
   consolidation frequency, reasoning improvement or caching benefit.
4. **Host integration — implemented and checked as opt-in.** Messaging, file reading,
   limits, API retries, pause/resume, events and protocol-specific loading are wired.
   Do not mix pending transactions from different protocols. Keep existing instances
   inspectable and executable through their explicit existing protocol.
5. **GUI integration — checked; public promotion outstanding.** Scripted backend
   tests cover queued input and reply linkage. An isolated container/browser test
   covers human questions, consolidation, graph display, tab switching, server
   restart and pause/resume. New templates and an opt-in reference section exist.
   Change defaults only after these checks; no production switch has occurred.

## Verified baseline

- Full suite: 386 tests passed after the parser/transaction changes, including
  33 transcript tests and actual local worker saves.
- Parser suite: passed with RDFLib 7.6.0/Python 3.14 and 7.1.0/Python 3.13.
  RDFLib 7.1.0 itself failed to import on Python 3.14; that combination did not
  reach protocol tests and must not be reported as a protocol compatibility pass.
- Wheel and source distribution built. The built candidate is a prototype, not a
  release artifact to upload with the unchanged version number.
- `tests/transcript_smoke.py` passed in a separate-user, read-only Docker container
  with no network or production volume: UID 10001, credential filtering, protected
  Host files, source prefix preservation, recovery, consolidation and viewer render.
  The first diagnostic mistakenly checked a worker-owned shell's environment;
  corrected it to target the root controller PID, then reran successfully.

The live trial used `gpt-6.2-sol`, medium reasoning, a maximum 8,192 output tokens,
and an isolated VPN-connected container. It used 5,010 input tokens and 633 output
tokens, with zero reported cached input. Exact source and immutable image identity
were frozen before calls in private research records. No production volume was
mounted and the existing GUI server remained running.
The worker/workspace identity guard was added after that frozen live run and
verified separately by deterministic tests and the rebuilt container diagnostic.

Offline replay checked request identity, valid Turtle context and each accepted
proposal's source prefix. Actual Host outputs showed matching file bytes before
and after consolidation; the controller also recorded a successful final file
check. No separate workspace snapshot was captured in this first mechanics trial.

## Protocol refinements during implementation

The LF prototype uses optional `final=strip` to remove a framing newline when the
payload did not end with one. This is needed for exact text recovery; a separate
line terminator alone cannot represent an absent final newline.

Normal stdout/stderr are literal comment payloads. CR/NUL-containing values remain
encoded in Host metadata rather than being silently normalized. Model proposals
currently require LF. Supporting CRLF proposals needs explicit tests and contract
changes before it can be advertised.

Only a unique public final response can execute. Public intermediate commentary is
retained as inert comment blocks; private reasoning items are not inspected or
converted into transcript content. Model attempts to supply Host result controls
are rejected. This is distinct from the existing production response parser.

The prototype advertises shell only. JavaScript payload framing is tested, but a
JavaScript interpreter is not an installed or advertised worker capability yet.
No broad timing, cost or architecture ranking follows from this mechanics trial.

## Integrated Host checks (2026-12-26)

The full suite passed 397 tests. A subsequent GUI initialization correction passed
all three focused CLI/Panel tests and the integrated container/browser diagnostic.
The correction passes the selected protocol into form-based input preparation;
without it, that path selected old templates. Readiness now uses the same matching
System-instruction validator as execution, before provider calls.

The rebuilt candidate passed `tests/transcript_smoke.py` with UID 10001 and no
network, verifying credential filtering, protected Host files, source preservation,
known-outcome recovery without repeat execution, failed-consolidation history,
and viewer rendering. `tests/transcript_container_smoke.py --browser` used a
scripted HTTP provider and a disposable volume: initialize through the public API,
queue human input, execute one boundary-checking shell command, request/answer a
human question, pause at the call limit, restart the server, resume, consolidate,
send a human message and stop. The command counter remained one across resumes.
Chromium loaded the graph and message and switched the three tabs without page
errors. This is mechanics verification, not a new live-model result.

Queued human batches are durably recorded before delivery. Delivered IDs remain
Host bookkeeping independent of model pruning, preventing automatic reinsertion.
Pending work blocks switching protocols. Records expose their saved execution
policy, and the GUI does not offer Resume for a different selected protocol.

Wheel and source distribution builds pass at the unchanged prototype version.
The public default is still graph exchange. No production container, instance,
release tag or published package was changed during these checks. Next: a live
integrated trial, then review default/template/documentation promotion together.

## Independent review and corrections

See [integration review](turtle-transcript-review.md) for the corrected source,
recovery, parsing and human-delivery cases. The revised full suite passed 412
tests; isolated worker and scripted container/browser diagnostics passed again.
Astra's focused re-review found no remaining blocker in the reported scenarios.
An integrated live trial passed against a frozen candidate image through the VPN
with a separate volume: nine calls, two call-limit resumes, one consolidation, no
rejected submissions, exact files and a linked reply. See the
[trial notes](../research/turtle-transcript/README.md#integrated-host-trial).
Production and public defaults remain unchanged.


## Public-default preparation (2026-12-26)

Prepared version 0.11.0 with Turtle transcript as the default for new inputs.
Canonical system.ttl and graph.ttl now contain that profile; the previous templates
remain available as graph-exchange-system.ttl and graph-exchange-graph.ttl for
explicit graph configuration. Existing inputs and active state are preserved.
System adoption and legacy instruction loading validate the selected protocol
before copying or replacing inputs. No automatic protocol conversion is offered.

The complete suite passed 416 tests. Wheel and source-distribution installations
passed default execution, explicit graph compatibility, and input-preservation
checks from outside the checkout. Twine accepted both 0.11.0 artifacts. Python
3.11 syntax was checked, rather than claiming execution under that interpreter.

A rebuilt preview image passed the isolated separate-worker diagnostic and both
scripted container/browser workflows, including human messaging, server restart,
Resume, and prevention of completed-command replay. These checks used scripted
providers, not paid model calls. Independent focused review verified the input
validation corrections and found no remaining material documentation mismatch.
Documentation targets, new SVG XML, and browser rendering were checked.

README and reference now describe ordinary source appends, working result comments,
explicit consolidation, pruning, and conservative recovery. The separate graph
exchange reference preserves the older protocol documentation. New diagrams match
the default workflow. A separate GUI-only preview is available on loopback port
8081 with its own volume and no API credentials. Production remains unchanged.
This preparation does not constitute a tag, PyPI publication, or production deployment.


## Self-contained System input

New transcript instances now copy three Operator inputs: system.ttl,
initial-graph.ttl, and runtime.toml. The opening Bootstrap comments are part of
system.ttl; the fixed transcript contract is appended when preparing API
instructions. Compilation preserves the complete System source as supplied.
Assembly follows the declared protocol rather than recognizing comment wording.

Existing instances with bootstrap.md preserve that file and still prepend its
content. The older graph-exchange template retains its separate-file workflow.
No instance conversion or production deployment is performed by these edits.
GUI inventory, reference, deployment examples, README and the System diagram
follow the new layout. An installed-wheel workflow and the isolated scripted
container/browser diagnostic passed, including messaging, consolidation, server
restart and Resume without replay. Neither verification made paid API calls.
