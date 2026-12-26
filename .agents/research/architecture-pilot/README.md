# Staged continuation architecture pilot

Agent-maintained research workspace. This is an original maintenance diagnostic,
not an established benchmark. It implements the first task in the
[architecture comparison plan](../continuation-architecture-plan.md).

## Frozen task and comparison

A small Python configuration resolver has independent resolve, inspect and export
paths. Stage 1 repairs inheritance, falsy values, validation and cycle handling.
Stage 2 adds value-origin explanations. Stage 3 changes explicit-null semantics
and requires redaction at specified output interfaces while preserving earlier
behavior. Requirements are delivered identically and also remain readable in files.
Re-reading is permitted. The frozen public fixture is 6,523 bytes.

- Transcript retains ordinary action requests, results and optional working notes.
- Hybrid retains ordinary tool history until a model-authored graph checkpoint.
  It may checkpoint voluntarily and must checkpoint at the two announced boundaries.
- Graph-mediated execution saves model edits and the actual request/result, then
  starts fresh graph-only context after each accepted submission.

The model decides what graph information to retain, connect, consolidate or prune.
No graph growth, deletion or process mutation is required. All conditions receive
identical common guidance to retain useful qualifications and relationships. Both
graph packages have the same five-operation seed. Special Reflect is disabled.

This pilot does not require a final hybrid checkpoint after stage 3. Its final
workspace and working transcript are recorded, but its last committed graph covers
the earlier handoff. Compare graph sizes at matching stage boundaries; final graph
sizes do not describe equivalent coverage. Final consolidation needs a later test.

All three use one matched text action-body interface, not provider-native tools.
Actions are shell, read_file, write_file and submit_stage. JSON action bodies are
identical across packages; graph-mediated actions also need their GEP envelope.
This is a package comparison, not an isolated test of RDF syntax or a full comparison
of native-tool versus free-form provider transport. A native hybrid requires later
engineering validation before any production change.

## Checker and execution boundary

Protected checks number 40, 47 and 55 by stage, testing both function and CLI outputs.
Expected outputs are authored separately from reference code. The checker compares
JSON types distinctly, so false cannot pass as zero. It checks scope-specific null
behavior, origins, redaction, unchanged inputs/defaults, independent interfaces,
invalid values, unknown keys and ancestry errors. Later stages retain earlier tests
except where null handling explicitly changes. Visible tests are not the full score.

The controller never imports model code. A worker probe executes it under UID 10001
and returns JSON observations; the protected controller computes scores. Hidden
checks use a root-owned evaluation copy of the actual workspace snapshot, preventing
code from changing its evaluation files. Protected check results are recorded but
never returned to the model. Stage submission acknowledges receipt, not success;
all conditions advance even after a failed stage, allowing later recovery.

Actual Docker permission gates verify that the worker can write its workspace but
cannot read the credential environment, controller process environment, protected
checker or private records. API calls run in the separate root controller. Only the
Host has CHOWN, DAC_OVERRIDE, SETUID and SETGID capabilities; the worker runs under a
different UID. Each trajectory has a fresh container, private workspace and read-only
root filesystem. No production volume or Docker socket is mounted. Network shares
the healthy Gluetun VPN namespace; resolver configuration is mounted read-only.

These are tested development boundaries, not a claim of a hardened hostile-code
sandbox. Model-controlled code is never intentionally run under the controller UID.

## Model, limits and execution order

Use gpt-6.2-sol, medium reasoning, 8,192 maximum output tokens, default service tier,
store=false and SDK retries disabled. Each trajectory permits 150 API calls,
45 actions per stage, 250,000 serialized input bytes and 1,800 seconds. Worker calls
have 20-second timeouts and bounded output; hidden probes have a 10-second limit.
Each container is limited to 768 MB, two CPUs and 256 processes. The same limits
apply to every architecture. There is no arbitrary monetary ceiling.

First run one two-stage mechanics trajectory per package: create a specified file,
checkpoint where required, then create another while preserving the first. Preserve
failures and inspect them before main work; do not rerun for a favorable result.

The main cohort has three fresh repetitions per architecture, nine three-stage
trajectories. Order rotates transcript/hybrid/graph, hybrid/graph/transcript,
graph/transcript/hybrid. This balances each architecture's serial position. It is
one task family, not nine independent scenarios or 27 independent stage tasks.

Stop for broken controller mechanics, unsafe boundaries, provider failure or
uncontrolled resource growth. Preserve behavioral failures and unfinished runs.
No automatic retries or selective successful-case replacement. Production remains
unchanged. No result establishes a general architecture ranking on this task alone.

## What is recorded

Only a uniquely identified `final_answer` message carries executable protocol;
commentary is never executed. A single unphased message is supported as a fallback.
Transcript/hybrid history retains public message phases. Graph-mediated execution
retains graph state and actual action results. All conditions omit opaque provider
reasoning-item continuation; this first pilot compares public continuation packages.
See the provider [phase guidance](https://developers.openai.com/api/docs/guides/reasoning#phase-parameter).

Private records contain exact instructions, context and request payloads, every
first output and rejection, executed actions/results, checkpoints, stage inputs,
workspace snapshots, protected observations and final context. Provider usage
includes rejected attempts, checkpoint output, cached input and reported reasoning
tokens. Token-based cost estimates are not invoices. Unmeasured provider attempts
must be reported rather than treated as zero-cost completed work.

An offline replay must validate instruction/task identity, context boundaries,
action histories, checkpoint revisions, protected-case scoring and usage before
interpreting results. A visible note or link alone does not prove an internal
reasoning mechanism. Failure at a stage and successful later recovery are separate
observations. All artifacts are private until reviewed aggregates are prepared.

## Files and reproduction

- fixture.py: public starting files and fixed stage requests.
- checker.py: protected cases and expected results; never delivered to the model.
- reference.py: trusted offline reference implementations; never delivered.
- probe.py: generic unprivileged behavioral probe, containing no expected answers.
- worker.py: fixed credential-filtered identity boundary and evaluation snapshots.
- adapters.py: three continuation contracts and shared action schemas.
- responses.py: public message phase preservation and final protocol selection.
- assess.py: offline journal replay, protected-score and token verification.
- run.py: per-trajectory controller, guards and private journal.
- launch.py: host-side Docker orchestration and exact-image gates.
- test_study.py: offline fixture/checker and continuation-boundary tests.
- regrade.py: re-execute saved model code as the worker in the frozen image, without
  API credentials or network access, and compare protected outcomes.
- build.py: prepare an allowlisted reproduction image from the checkout.

Run offline checks with the isolated research environment:

```bash
PYTHONPATH=.agents/research/tau-pilot python -m unittest discover \
  -s .agents/research/architecture-pilot -p 'test_*.py' -v
```

Build the research image separately from the production image. The launcher resolves
it to an immutable image ID. Run `launch.py --phase gates --records PRIVATE_ROOT
--resolver PRIVATE_RESOLVER` first. The mechanics and main phases additionally need
`--env-file PRIVATE_MODEL_ENV`. Never print that file or resolved container environments.

`python build.py --tag bootstrap-graph:architecture-reproduction` builds from the
checkout without the original local parent image. It uses the production Dockerfile
and copies only application inputs and research Python sources. A reproduction build
does not reproduce provider sampling or promise bit-identical dependencies. The
original immutable image ID and exact executed sources remain the execution record.

The assessment and regrade scripts are post-execution reporting tools. Adding a
reporter does not change the frozen task or the source used by an already-built
cohort. Keep that distinction in provenance rather than rebuilding a cohort midway.
