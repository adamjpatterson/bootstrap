# Plan: Graph-Only Execution Transition

Status: implemented on `refactor/graph-only-execution`; release verification is
recorded in [the implementation record](graph-only-transition-progress.md).
Prepared 2026-12-25 from the
[native-mode removal review](native-mode-removal-review.md).

## Goal and boundaries

Retire native function-tool execution while preserving the current graph workflow,
its worker boundary, observability, messaging, and safe recovery. Keep historical
records readable. Retiring the separate role-based reflect tool is an intentional
capability change; do not add a replacement mechanism in this refactor.

Keep the pending documentation/instruction patch separate. Develop implementation
on a dedicated branch after recording its starting commit. Use focused commits
at the checkpoints below. No existing instance, current GUI container, or deployed
configuration is to be rewritten as part of development. Preserve the preceding
release and an independent candidate image for comparison and rollback.

A green test count alone is not a gate: preserve the assertions protecting each
surviving contract. Do not remove failing tests by classifying shared behavior as
native-only. Record every retired assertion and its reason, or its replacement.

## Stage 0 — Freeze the baseline and compatibility cases

- Record source commit, package version, test environment, and the current passing
  baseline (413 tests at review time; use the actual count at implementation start).
- Inventory native imports, inherited services, template selection, configuration,
  checkpoints, Docker helpers and native-driven tests from the review.
- Capture disposable fixtures for: an existing graph config with reflection_roles;
  a supported graph pause; native config and native pause; an omitted-protocol
  legacy config; uncertain and malformed checkpoints; historical native events.
- Preserve a small scripted graph workflow before refactoring for differential
  request/event checks. Use fixtures and temporary state, never production captures
  containing task data or credentials.

**Gate:** a reproducible baseline and explicit compatibility expectations. No
runtime changes. Commit the fixtures/inventory that later stages need.

## Stage 1 — Cover graph behavior currently tested through native mode

Add graph equivalents while all existing native tests still run:

- Actual SDK request body equals the journaled request; custom endpoint selection,
  no native schemas/parallel-tool flag, stateless options and output allowance.
- Retry classifications, Retry-After/backoff and call accounting; identical retry
  input; bounded credential-redacted diagnostics; incomplete responses do not execute.
- CLI normal/verbose/JSON/JSONL contracts, exit codes, closed pipes and continued
  durable logging. No interactive terminal prompts.
- Headless HTTP initialize/start/question/answer/reply/stop workflow and SSE state.
- Reply IDs across fresh cycles and Host restart; wrong-instance/unknown references;
  unavailable questions, empty valid answers, durable acceptance before display.
- Graph Resume model, endpoint, worker, revision and protocol checks; eligible
  pre-refactor graph checkpoints remain usable without repeating completed actions.
- Input preservation, existing configuration, atomic state, provenance, revision
  and record retention; historical event inspection stays read-only.

Replace the test helper that silently changes graph settings to native with graph
frames in the new tests. Keep native-specific tests intact until their behavior is
explicitly retired. Reuse existing graph fixtures without creating another runner.

**Gate:** the complete existing suite plus added graph coverage passes. Assert the
behaviors at public CLI/API and SDK/worker boundaries, not just helper outputs.
Commit coverage separately from production changes.

## Stage 2 — Extract shared services without changing either protocol

- Extract protocol-neutral initialization and the three shared messaging methods
  from Runtime. GraphRuntime must no longer initialize native tool schemas or
  depend on native dispatch. Keep the extraction small; retain module locations
  where moving them offers no benefit.
- Preserve Limits, Journal, provider adapter/client closure, clocks, retry policy,
  message reference storage and injected interaction callbacks.
- Make checkpoint policy explicit without changing graph_exchange_v1 or state
  format 2. Keep native behavior working during this stage.
- Separate shared Docker diagnostic helpers from the native smoke runner so the
  graph diagnostic can survive that runner's later removal.
- Compare pre/post scripted graph requests, selected actions, result bindings,
  events and checkpoint fields. Normalize only known volatile timestamps, IDs and
  temporary paths. Do not normalize roles, contents, settings or ordering.

**Gate:** both protocols' suites pass, graph requests and outcomes match the frozen
baseline, and graph execution no longer depends on native dispatch/schema creation.
Commit the behavior-preserving extraction separately.

## Stage 3 — Retire native execution and apply compatibility rules

- Make graph exchange the only executable protocol. Keep explicit
  execution_protocol = "graph" in configs; do not reinterpret omitted legacy or
  explicit native settings as graph instructions.
- Remove native run/resume dispatch, tool schemas, reflection delivery, native
  template selection and bundled native templates. Keep worker read_state,
  update_state, shell, state migration and System adoption operations needed by
  graph mode and Operator workflows.
- Accept well-formed reflection_roles in existing graph configs as inactive
  compatibility input. Omit it from new templates/form controls; preserve old
  TOML rather than silently deleting it. Explain its inactive status when present.
- Keep configuration repair, graph viewing and old-journal readers available for
  unsupported instances. Share execution-eligibility checks between CLI and GUI/API.
  Refuse unsupported Start/Resume before API construction or state mutation.
- Make Resume candidacy policy-aware. Preserve graph resume eligibility and its
  full identity checks; native/unknown/uncertain checkpoints must not enable Resume.
- Preserve historical event parsing, filtering, Activity rendering, metadata and
  retention behavior. Do not rename graph action events to erase native terminology.
- Port the surviving mixed tests, then remove only native-exclusive assertions,
  fixtures and the native smoke runner after their shared dependencies are gone.

**Gate:** all graph/shared tests pass. Compatibility cases verify no automatic
conversion, no replay, no unexpected writes, and continued read-only access.
A retired-test ledger accounts for coverage changes. Commit functional removal.

## Stage 4 — Align public interfaces, documentation and artifacts

- Update command/config/API descriptions and GUI availability explanations to
  describe the graph-only application and intentional native retirement.
- Remove active native tool documentation and stale controls. Keep dated research
  and historical records clearly historical; do not rewrite their observations.
- Update AGENTS/maintenance maps and development notes only where current guidance
  changed. Leave the Operator's concurrent README edits intact and reconcile them
  explicitly before release preparation.
- Build wheel and source distribution; inspect contents for retired templates and
  accidental private material. Test each artifact installed outside the checkout,
  including init, a mocked graph run, inspection and rejection of legacy execution.
- Check CLI help, form fields, API responses, links, diagrams and dependency imports.

**Gate:** instructions and interfaces match actual behavior; independent package
installs and Twine checks pass. No version upload or deployment yet. Commit docs.

## Stage 5 — Verify the isolated deployment and browser workflow

Build a separate candidate image. Use a scripted provider and disposable volume:

- Confirm real unprivileged worker identity, credential filtering, protected Host
  inputs/records/installation, workspace writes and RDFLib availability.
- Exercise GUI/API init, graph updates, question/reply/send, queued input and IDs.
- Pause at call/cycle limits and during a question; resume with fresh allowances.
  Restart the candidate server and resume a supported graph pause.
- Count actual shell side effects to prove completed actions are not repeated.
  Fault-inject uncertain effects and lost save acknowledgements using existing tests.
- Exercise a preserved copy of the pre-refactor graph config and graph checkpoint.
  Confirm old native graphs/records remain viewable but cannot execute or Resume.
- Inspect browser Configuration, Start/Pause/Resume, Conversation, Activity and Graph;
  check disabled states, drafts, graph refresh, SSE and absence of page errors.

**Gate:** complete Python/Node suite, graph Docker diagnostic and browser workflow
pass. Record environment substitutions and remaining limits. No replacement of the
working GUI container or source instances. Commit any necessary corrections separately.

## Stage 6 — Bounded live confidence check and release preparation

- Run one new isolated graph instance through the VPN with the configured model:
  perform useful work, save connected findings, continue in fresh context, and send
  a completion message. Observe requests, actual results and saved state separately.
- Inspect its frames, graph-only boundaries, messaging IDs, stopping status and
  independent task checks. Preserve unexpected or unfavorable outcomes; do not
  retry until a preferred trajectory appears. Diagnose a fault before proceeding.
- Recheck the final diff against the original baseline and the coverage ledger.
  Verify that the change removed native execution without adding unrelated behavior.
- Prepare the next appropriate pre-1.0 minor version with Hatch, build and validate
  explicit artifacts, and commit/tag/push under the normal release workflow.
  The Operator performs PyPI upload. Keep the pending patch a distinct milestone.
- Adopt the candidate deployment only as a separate rollout after release review,
  a verified backup, and confirmation that the deployed application is idle.

**Gate:** reviewed mechanical and live evidence supports the unchanged graph path;
intentional compatibility changes are documented. Publication does not by itself
replace the running container. Retain the previous release for rollback.

## Stop conditions

Stop the next stage if graph behavior changes unexpectedly, a graph pause becomes
unusable, historical data is rewritten, a shared assertion lacks replacement, an
unsupported instance can execute, or an action is replayed. Preserve the failing
case and fix or reconsider that stage before continuing. Do not weaken checkpoint,
identity, revision or credential boundaries to make compatibility tests pass.

Report progress after each stage: changes, checks, intentional retirements,
unresolved issues and the next gate. These checkpoints guide autonomous work;
they do not require repeated permission for already authorized reversible steps.
