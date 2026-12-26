# Retail continuation pilot

Research code for the [benchmark plan](../benchmark-pilot.md). This is an external
adapter, not a change to the installed application or a claimed SKILL.state
replication. The first live stage is three episodes: development task 0 once per
condition. It is cost calibration, not a performance comparison with statistical
power. No test tasks are used for development.

## Interfaces

- `bridge.py --source CHECKOUT`: inspect a clean pinned upstream checkout and emit
  its source/data digest manifest as JSON; no model calls.
- `test_bridge.py`: real upstream environment and reward calculation, with a
  scripted customer. Checks observation isolation, action validation, termination,
  conservative recovery, and per-request usage accounting.
- `contexts.py`: transcript, fixed JSON state, and editable RDF continuation.
  All use the same JSON action body and upstream backend. The graph arm reuses
  Bootstrap's GEP parser, stable edits, entry validation, and Reflect bookkeeping.
  Its `benchmark` action is a research extension, not a production Host action.
- `test_contexts.py` and `test_calibrate.py`: scripted contexts and end-to-end
  calibration, including the actual customer class's constructor/reset calls.
- `summarize.py --records PRIVATE_DIRECTORY`: report coverage, original outcomes,
  actions, latency, estimated cost and tokens. pass^k is omitted when a condition
  lacks the planned task/trial coverage. Cached tokens remain a subset of input.
- `verify.py --source CHECKOUT --records PRIVATE_DIRECTORY`: replay recorded
  actions with recorded customer replies, recompute the original reward, and
  compare token totals with provider responses. No API calls.
- `calibrate.py --source CHECKOUT --output PRIVATE_DIRECTORY`: preflight only.
  Adding `--live` starts the frozen three-episode calibration. The output directory
  must not exist. It holds full private records; never use a tracked directory.

The fixed schema has customer, orders, products, constraints, completed, pending,
and uncertainties fields. Their contents are model-maintained objects. Field
patches replace supplied fields and null deletes a field. This schema was chosen
from public retail policy/tool interfaces, without inspecting development answers.
It is our implementation of the fixed-state idea, not an author-provided schema.

The graph starts from the bundled graph with workspace-specific Act/Preserve
wording adapted to retail actions and a general retail purpose. It can revise its
process or use Reflect. Its fixed instructions are the benchmark-specific text in
`contexts.py`, rather than the production System graph. Every episode starts with
a fresh graph/state/transcript; there is no learning transfer between tasks. Results retain the actual request and observation at the
model-named destination. No arm can read files, execute shell commands, or inspect
hidden evaluator data. Controller records never become model tools.

## Reproduce offline checks

Create an isolated Python 3.13 environment. Clone
`https://github.com/sierra-research/tau-bench` and check out
`59a200c6d575d595120f1cb70fea53cef0632f6b`. Install this directory's
`requirements.txt` and Bootstrap Graph 0.10.0. Then, from the application checkout:

```bash
TAU_BENCH_SOURCE=/path/to/tau-bench python -m unittest discover \
  -s .agents/research/tau-pilot -p 'test_*.py' -v
```

The tests prohibit socket connections and replace provider calls. They do not
require an API key. The environment, state transitions, tool schemas, and reward
calculation come from the pinned upstream source. The small fixture episodes
exercise scoring branches; one check also executes a real Retail read-only tool.
They do not establish live model performance.

## Calibration limits and accounting

The initial allowance is **$2 across all three episodes**, with 30 environment
actions, 60 agent attempts and 60 customer attempts per episode, 4096 output
tokens per call, 100,000 input bytes, and 20 minutes per episode. No automatic
retries. A provider, infrastructure, or budget interruption stops the calibration;
preserve it rather than silently retrying a condition. Condition order is
transcript, fixed, graph for this mechanics stage. A subsequent scored comparison
must balance order as specified in the plan.

The controller checks a conservative reservation before every request, including
customer setup. It estimates input at $2.50/M and output at $10/M from the
[Standard short-context model rates](https://developers.openai.com/api/docs/models/gpt-6.2-sol).
Charging all input at the cache-write rate deliberately takes no cache-read
savings. Input-byte length plus framing headroom provides the preflight bound;
measured provider tokens settle the reservation afterward. An uncertain request
retains its full reservation. These figures are estimates, not invoices or a
provider-enforced spending cap. Recheck prices before reusing this controller.

The actual API input/output/cached token counters and elapsed time are retained
separately for agent and customer. Cached tokens are included in input totals.
The original simulator's cost getter is not used as the episode cost. Missing
usage or cost remains unknown rather than being reported as zero.

The model is `gpt-6.2-sol` for both roles, medium reasoning, Responses API,
Standard/default service tier, and no native tools. The original customer prompt
and its conversation behavior are retained through a provider-call adapter.
This differs from the upstream default model and from SKILL.state's experiments.
Exact requests, dependencies, condition instructions, source hashes, and results
are saved for review. Raw provider records and hidden task material remain private.

## Larger development pilot

After successful calibration, `--stage pilot --calibration-records CALIBRATION_DIRECTORY`
runs development tasks 0–4 three times per condition (45 episodes). The schedule
rotates condition order within each task so every condition occupies each position
once across its three trials. The $5 total estimate ceiling includes calibration;
all earlier per-episode limits remain. The first budget or infrastructure failure
stops the schedule, leaving unfinished coverage explicit. These are development
results, and calibration task 0 is intentionally reused. They must not be presented
as held-out test performance or as an exact reproduction of SKILL.state.

An Operator may raise the allowance explicitly with `--ceiling-usd`. If a pilot
stopped at its budget, `--previous-pilot PREVIOUS_DIRECTORY` skips completed cases,
including failed model outcomes, and starts only the remaining cases. A partially
executed quota-interrupted case starts with a fresh mock database; its original
records and costs remain part of the study. This is not a production instance
resume operation. Continuation checks the task-facing code hashes, dependency
versions, models, and limits against the preceding manifest before issuing calls.

The completed [pilot findings](findings.md) and [per-attempt aggregates](results.json)
retain the unsuccessful outcomes and the authorized budget interruption.

## Controlled failure diagnostic

The [post-hoc audit](prompt-audit.md) identified unequal instructions and customer
openings in the first pilot. The [revised design](controlled-follow-up.md) describes
an identical-input probe followed by interactive episodes on that inspected scenario.
`controlled.py` implements these separate stages; `test_controlled.py` checks prompt
parity, disabled Reflect, opening variants, schedule balance and fixture equivalence.
`assess_controlled.py` independently checks usage, shared request blocks and, with a
pinned source checkout, replays full-episode observations and original outcomes.

Use a separate private output directory for each invocation. The first live preflight
exposed ambiguous literal-header instructions; that attempt remains outside the
behavioral cohort. Clarified instructions are frozen for the subsequent comparison.
These are diagnostic research adapters, not changes to the production templates.

The controlled diagnostic is complete: [plain-language findings](controlled-findings.md)
and [aggregate results](controlled-results.json). The original pilot remains unchanged.
