# Benchmark selection and three-condition pilot

## Decision

Use the original **τ-bench Retail** for a small compatibility pilot. It offers
public tasks, simulated customers, domain tools, and an existing outcome scorer.
This addresses the same kind of interactive task evaluated in SKILL.state.
It does not yet reproduce that paper's numerical results.

The source audit itself used no paid calls. The external adapter and subsequent
calibration are recorded in [the pilot workspace](tau-pilot/README.md). No
application or deployment code changed.

## Sources and pinned revisions

- [SKILL.state, version 3](https://arxiv.org/html/2608.26263v3), sections 3–5:
  fixed domain-schema execution state, immutable procedure, latest observation;
  evaluated on SkillExecBench and public interactive benchmarks. Our fixed-state
  condition will be a documented reimplementation, not the authors' released code.
- [Original τ-bench](https://github.com/sierra-research/tau-bench/tree/59a200c6d575d595120f1cb70fea53cef0632f6b),
  audited commit `59a200c6d575d595120f1cb70fea53cef0632f6b`, MIT licensed.
- [Maintained successor](https://github.com/sierra-research/tau2-bench/tree/9daa383b5fe51615248e320759c86a9e100ba5fa),
  inspected commit `9daa383b5fe51615248e320759c86a9e100ba5fa`.
  At this commit its README calls the release τ-bench 2.0 and provides frozen
  text benchmark sets. The older repository's redirect description calls it
  τ³-bench. Use repository commits and task manifests, not those changing names,
  to identify an experiment.

The paper's exact benchmark commit and complete retail schema have not been
established. Nor has an official SkillExecBench implementation been located in
this audit. Recreating synthetic environments from descriptions is a separate
reimplementation. Do not label the planned pilot an exact replication.

## What the original source establishes

The retail source contains 500 training tasks, 20 development tasks, and 115 test
tasks. Its tools directory contains 16 tool implementations. The simulator
provides the customer's opening message, then responds when the agent takes the
`respond` action. Other domain actions execute against an isolated mock database.
The standard agent interface is `solve(env, task_index, max_num_steps=30)`.

The outcome scorer in `tau_bench/envs/base.py` compares the resulting database
with the database produced by the task's reference actions. Some tasks also
require specified strings in agent responses. Those response checks are
case-insensitive substrings with commas removed from the candidate response.
This is an outcome test, not a complete audit of every policy or reasoning step.
The scorer replays reference actions and changes environment data; score a
finished episode once and do not continue agent work in that scored environment.

`tau_bench/run.py` reports average reward and pass^k: reliability across repeated
trials, rather than the chance of at least one success. Keep unsuccessful and
interrupted episodes in the report. Report infrastructure failures separately
alongside the all-attempt success denominator.

### Integration hazards found

1. `EnvResetResponse.info` and subsequent response metadata contain the full
   `Task`, including hidden customer instructions, reference actions, and expected
   outputs. The agent must receive only the public policy, tool descriptions,
   and actual observation. Never serialize the whole environment response into
   its graph, transcript, or diagnostics visible to the agent.
2. `LLMUserSimulationEnv.generate_next_message` replaces `total_cost` with the
   latest call cost. Its getter therefore does not account for the full episode.
   Collect each provider response's usage independently, including simulator
   setup calls. Do not use that getter as our total-cost measurement.
3. The stock agent consumes only the first tool call from a response. The pilot
   must apply one environment action per accepted submission in every condition.
4. The stock runner turns exceptions into zero-reward records. Retain their
   classifications and actual partial trajectories rather than treating every
   zero as a reasoning failure.
5. A random seed controls Python task ordering; it does not guarantee identical
   model-generated customer conversations. Compare matched tasks with repeated
   trials and balanced condition order, not claims of identical observations.
6. Dependency versions are broadly lower-bounded. Freeze the installed environment
   and record its lock or resolved package manifest before live execution.

## Comparison contract

| Condition | Information available on the next model call |
| --- | --- |
| Transcript | Public policy and tools, accumulated public messages, actions, and observations |
| Fixed state | Same policy and tools, model-maintained domain-schema JSON state, latest observation; preceding transcript omitted |
| Bootstrap Graph | Same policy and tools, complete model-maintained Process graph including retained results; preceding transcript omitted |

The fixed-state schema will be authored using training material only and frozen
before pilot scoring. It may retain useful facts and uncertainties, but may not
contain task-specific solutions or a prefilled customer record. The graph begins
with general procedures and no task solution. Publish exact initial inputs.

Use one shared text action envelope and the same backend action dispatcher for
the three research conditions. Domain arguments still have to conform to the
benchmark's tools; do not give the graph arm a more powerful shell or file access.
Keep model settings, policy priority, customer model/strategy, allowed actions,
and effective budgets identical. Keep each representation's instructions and
maintenance cost visible in reporting. A native-tool stock agent, if tested,
is an additional baseline, not a substitute for this transport-matched comparison.

This is initially a comparison of complete continuation designs. It does not
isolate RDF syntax, process mutation, self-reference, or Reflect individually.
The fixed-state condition helps distinguish explicit memory from the additional
features of Bootstrap Graph; later ablations can separate those features.

## Pilot specified before execution

1. Write an external benchmark adapter; keep the production Host and existing
   instances unchanged. Feed actions through the benchmark's real `Env.step`.
   Give the model a task-facing bridge, never access to evaluator objects or files.
2. Test the bridge without API calls: observation allowlist, hidden-data exclusion,
   equivalent action dispatch, unknown actions, termination, and unmodified scoring.
   Test usage accounting with multiple scripted customer and agent calls.
3. First calibrate on development task 0 once per condition with a $2 allowance.
   Measure duration, usage and interface behavior before expanding. Then run
   development task IDs **0–4**, three trials each, under all three conditions:
   **45 episodes**. These are integration results, not a headline benchmark score.
   Use the existing Operator-selected `gpt-6.2-sol` for the agent; initially use
   that same model for the customer with the benchmark's `llm` simulator strategy.
   Freeze supported API parameters and exact model identifiers in the run manifest.
4. Balance condition order across tasks/trials. Use one episode at a time initially.
   Cap each episode at 30 environment actions and 60 agent API attempts, including
   state-only submissions and retries. Cap output at 4096 tokens per agent call.
   Log whether token/attempt limits prevented an environment action. Apply the
   same model-context limit and explicit pause/failure policy to all conditions.
5. Use the benchmark's normal termination and official reward. A model declaring
   itself done is not sufficient for success. An agent stop before environment
   termination is a separate early-stop outcome with no invented success reward.
6. Retain full private inputs, outputs, action observations, graph/state versions,
   termination reasons, resolved dependency versions, and task/data digests.
   Publish a sanitized reproduction package with prompts, adapters, manifests,
   scoring commands, and aggregate results after review.

Measure official success, paired task outcomes, actions, agent calls, invalid
submissions, early stops, latency, input/output/cached tokens, and separately
agent/customer cost. Include all state-maintenance and reflection calls. Report
peak input size and cumulative usage; cached input is part of total input, not an
additional token category to add again. Record provider prices and retrieval date
when estimating money. Never infer monetary cost from token counts alone.

Before launching, inspect current VPN/container health and obtain a conservative
cost estimate from observed scripted payload sizes and current provider pricing.
The initial total allowance is $5 including calibration. An explicit Operator
extension must be recorded without discarding earlier attempts. Check a conservative
reservation before every agent/customer request, and document that this is an
estimate rather than a provider-enforced dollar cap. Keep Operator call
limits effective. If the pilot cannot fit, stop and report partial coverage rather
than silently reducing trials or changing models.

After the pilot, fix interface defects using development tasks. Freeze the protocol
and inputs again before a held-out evaluation on all 115 original retail test
tasks, with trial count chosen in advance. Report uncertainty using tasks as the
sampling unit; do not treat repeated trials of one task as independent tasks.
A maintained-successor evaluation should be a separate, pinned study because
its tasks, policies, and scoring have changed.

## Implementation status

The external bridge, three continuation contexts, shared action dispatcher,
per-request usage accounting, and bounded controller are in
[tau-pilot](tau-pilot/README.md). Thirty-one offline checks pass locally. The
execution images passed their earlier 26- and 30-check sets with networking
disabled. The application regression suite also passes (353 tests), and
wheel/source builds succeed.

The three calibration episodes completed with original rewards independently
recomputed by replaying their recorded actions and customer observations. They
are a mechanics and cost check, not a claim about a graph advantage. The balanced
development pilot is complete: see [findings](tau-pilot/findings.md) and
[per-attempt results](tau-pilot/results.json). Its outcomes are development results,
not held-out benchmark performance. All model failures and the quota interruption
are retained. The Operator authorized a larger allowance during execution; the
final estimates remained below $6 including calibration.
