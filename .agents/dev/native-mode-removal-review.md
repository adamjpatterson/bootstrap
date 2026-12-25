# Native-mode removal review

Reviewed: 2026-12-25. Status: design review only; removal is not implemented.

## Recommendation

Proceed with a separate, staged graph-only release. Do not delete the native
runtime before extracting the services graph mode inherits, and do not delete
native-driven tests before preserving their relevant assertions in graph tests.
The pending documentation/instruction patch can be released independently.

The objective is one execution protocol with unchanged graph behavior. Retirement
of native execution and its role-based self-prompt tool is an intentional capability
change, not a promise of compatibility with native invocations.

## Dependencies found in the implementation

| Area | Current coupling | Required treatment |
| --- | --- | --- |
| `graph_runtime.py:GraphRuntime` | Subclasses `runtime.Runtime`; calls its constructor and inherits `remember_human_message`, `send_message`, and `request_message` | Extract those services before deleting native dispatch |
| `runtime.py` | Also defines `Limits`, `Journal`, `OpenAIModel`, and native resume logic | Keep shared limits, durable journals, provider configuration and client lifecycle; retire native resume separately |
| Graph initialization | Parent constructor validates reflection roles and builds native schemas, then graph mode clears its tools | Remove schema construction from graph initialization while preserving every other initialized field/callback |
| `cli.py` | Chooses templates, runtime and resume loader from protocol; validates all configuration through a shared function | Use explicit graph execution eligibility; distinguish reading old inputs from executing them |
| `configuration.py` and runtime template | Advertise both protocols and include reflection roles even in new graph instances | Simplify new UI/defaults without rejecting existing graph configurations |
| `records.py:list_records` | Paused records are candidates without checking execution policy | Keep old records readable; only supported graph checkpoints should enable Resume after removal |
| `worker.py` / `executor.py` | `read_state`, `update_state`, shell and migration operations serve graph exchange too | Keep worker operations and their preconditions even when model-facing native tools disappear |
| Graph Docker diagnostic | Imports helpers from `tests/container_native_smoke.py` | Move shared fixtures/helpers before deleting the native diagnostic |
| Tests | Many CLI/API and cross-cutting assertions use native scripted tools or omit the protocol setting | Port surviving contracts to graph fixtures; keep old-journal inspection fixtures |

Do not rename modules or checkpoint fields merely to make the cleanup look complete.
A minimal extraction can keep shared services in runtime.py, put them in a small
protocol-neutral base, and let both runtimes use it until the deletion stage.
The graph class must stop depending on native dispatch before that dispatch is removed.

## Capabilities and intended changes

| Native capability | Graph-mode counterpart or loss |
| --- | --- |
| Shell tool | Shell action under the same worker identity |
| `read_state` model tool | Complete active graph and receipt supplied on fresh context; Host/worker reads remain |
| `update_state` model tool | Framed selective edits or full replacement; worker-side atomic updates remain |
| `finish_cycle` | Continue, stop and wait directives with their existing graph semantics |
| `request_message` and `send_message` | Graph actions; shared waiting, IDs, durable acceptance and reply validation remain |
| Separate `reflect` call and selected message role | Retired with native mode; graph assessment remains an editable process, not an equivalent injected self-prompt |
| Multiple native calls in one response / transcript | Not a current graph capability; retain one action per frame, with multiple related graph edits and ordinary shell-command batching allowed |

Do not add a new graph self-prompt action as part of removal. That would be another
behavioral intervention requiring its own design and evaluation. Historical research
about native reflection remains valid as historical research.

## Compatibility decisions

1. Keep `execution_protocol = "graph"` as an explicit configuration marker for this
   release. Existing graph instances already have it. New templates continue to
   write it. Reject native execution and unmarked legacy execution rather than
   silently treating native procedures as graph exchange.
2. Continue accepting well-formed `reflection_roles` in existing graph settings as
   a deprecated compatibility field with no graph execution effect. Omit it from
   new templates and the active form. Do not make every existing graph configuration
   invalid merely by deleting it from the allowed-field list. Keep raw TOML repair
   available and explain its inactive status where an old value remains visible.
3. Separate structural configuration validity from permission to execute a supported
   protocol. Read-only CLI inspection, graph viewing, configuration repair and old
   record browsing should remain available. Unsupported Start/Resume should give
   the same clear reason through CLI and API, before model construction or mutation.
4. Preserve the graph checkpoint policy `graph_exchange_v1`, state format 2, ledger
   layout, snapshot/record IDs, and current resume checks. A refactor alone must not
   invalidate eligible graph pauses. Native checkpoint policy must never be reinterpreted.
5. Preserve all existing files. Do not automatically replace System/Process inputs,
   convert developed native procedures, delete old records, or rewrite snapshots.
   Native instances can still be run with the earlier release in their existing
   environment. An intentional conversion needs a separate reviewed copy/workflow.
6. Keep legacy state-format migration and explicit System-graph adoption unless a
   separate review retires them. Neither feature is synonymous with native execution.
7. Keep native event names readable in historical journals and CLI filters. Graph
   actions also emit `tool_requested` / `tool_result`; removing native dispatch does
   not justify renaming these events or breaking Activity's correlation.

Today list_records advertises both native and graph pauses because both runtimes
exist. A temporary-record probe confirmed that. Policy-aware candidate filtering
becomes a removal prerequisite, not evidence of a current native-resume defect.
Full resume validation must still run when the candidate is selected.

## Graph behavior that must remain unchanged

- Bootstrap/System compilation and graph placement; fixed exchange instructions.
- Request model, resolved endpoint, roles, output allowance, store behavior and
  provider fields. No native tool schemas or parallel-tool flag in graph requests.
- Full prepared request journaled before the matching SDK request, with transport
  credentials excluded and structured provider errors bounded/redacted.
- One accepted frame, optional action, actual result, then fresh graph/receipt.
- Exact literal body, inherited prefixes, named-subject order, entry validation,
  revision binding, conflict rejection and atomic worker saves.
- Recovery of known outcomes without action replay; uncertain effects pause for
  inspection. Preserve execution-identity binding for unfinished exchanges.
- Human delivery, pruning without reinsertion, persistent ID-only reply references,
  typing/timeouts, empty valid answers and durable send acceptance before display.
- Operator Pause, safe Resume, call/cycle/input limits, retry spacing/Retry-After,
  bounded outputs, shell timeouts and credential-filtered worker execution.
- CLI JSON/JSONL, meaningful exit codes, read-only record inspection, GUI/SSE,
  graph refresh, configuration drafts and explicit initialization.
- Instance locks, graph/record retention, provenance, packaging and clean installs.

The Process vocabulary remains open. This refactor must not enforce traversal,
require retention content, impose node/file schemas or introduce pruning quotas.

## Test coverage review

Current graph tests cover fresh result-bearing contexts without native schemas;
request/reply/send; invalid references rejected before a save; queued input;
pruning delivered input; call-limit and cycle-limit Resume; changed-graph refusal;
Pause while waiting; identical retry payloads; input limits; claimed-action crash;
lost result/input acknowledgements; terminal wait; framing; prefix scopes;
resource reuse; stable ordering; and recovery boundaries.

Important cross-cutting coverage is still exercised through native fixtures:

- `test_api_requests.py` checks actual SDK-body/journal equality and stateless options.
- `test_endpoints.py` checks custom endpoint transport/retry and resume refusal.
- `test_diagnostics.py` checks provider-error redaction through native execution.
- `test_json_progress.py` runs output/closed-pipe/resume cases with native tools.
- `test_api_clients.py` drives headless request/answer/send through native responses.
- `test_messaging.py`, `test_progress.py`, `test_resume.py` and parts of retention,
  archive and input tests likewise mix shared assertions with native workflows.
- `test_operator_inputs.py:invoke` explicitly rewrites graph settings to native
  for scripted runs. Remove this switch and supply real graph frames instead.

Deleting these tests would lose protections for the surviving application.
Count preservation is not the goal: every surviving invariant needs an appropriate
assertion. Reflection-only and native-dispatch assertions can be retired intentionally.

## Implementation stages and release gates

### 1. Establish graph coverage before extraction

Add or port graph-mode tests for actual SDK-body/journal equality, custom endpoints,
retry classification and redaction, JSON/JSONL and closed pipes, graph Resume identity
checks, reply IDs across restarts, input preservation, retention/provenance, and
headless HTTP request/answer/send. Keep the existing native tests passing here.
Use scripted providers and disposable state; no paid calls are needed for mechanics.

### 2. Extract shared services without changing behavior

Introduce a protocol-neutral constructor/messaging service; retain Limits, Journal
and provider behavior. Make graph mode independent of native tools/reflection
imports. Preserve graph checkpoint policy explicitly; Journal's current default
policy is native and must not silently become an accidental graph checkpoint value.
Run both workflows while the extraction is reviewable. Compare representative
pre/post graph request bodies and event/action sequences, normalizing only documented
volatile IDs, timestamps and temporary paths—not roles, content, actions or order.

### 3. Retire native execution with explicit eligibility

Remove native dispatch/resume/template selection and schemas after graph parity
checks pass. Apply the compatibility decisions above. Centralize execution support
checks so GUI readiness, CLI Start and API Start agree. Keep historical readers.
Extract the shared Docker test helpers before retiring the native smoke runner.

### 4. Review docs, assets and packaging

Remove active native instructions and options from conventional reference material;
keep dated research clearly historical. Update the maintenance map and API/config
schemas. Build wheel/source artifacts, verify retired templates are absent, and
check independent installs and initialization outside the checkout. This change
merits a pre-1.0 minor release, separate from the pending patch.

### 5. Verify the production boundary before adoption

Run the complete Python/Node suite and the scripted graph Docker diagnostic on a
new candidate image. Include GUI/API initialization, human question/reply/send,
call-limit and operator Pause/Resume, server restart, real worker UID and credential
filtering, protected paths, and a counter proving completed actions run once.

Exercise a preserved copy of an existing graph instance, including an eligible
pre-refactor graph pause and config with reflection_roles. Check that native and
unmarked legacy execution are refused with no writes/API call, while their records
and graphs remain inspectable. Check malformed/uncertain checkpoints too.

Inspect the browser's configuration, Start/Pause/Resume, Activity, Conversation and
graph update on that isolated server. A bounded live graph task can follow after
mechanical checks; its purpose is integration confidence, not proof of reasoning
quality. Do not replace the working GUI container or mutate research originals
while developing this candidate. Retain the prior release for rollback.

## Review evidence and limits

Inspected runtime inheritance and both loops, CLI selection/input preparation,
configuration fields/defaults, graph exchange and worker dispatch boundaries,
record readers, UI run controls, shared messaging/progress, Docker fixtures, and
relevant test implementations. An AST call audit confirmed the three inherited
messaging methods. Configuration and disposable-record probes confirmed the
compatibility findings. No execution code, test behavior, running container,
instance, version or release was changed by this review.

The unchanged baseline passed all 413 Python tests in 78.880 seconds. Documentation
link checks passed. No Docker or paid model run was performed for this review.
This identifies removal risks and gates; it does not establish that an
unimplemented removal is regression-free.
