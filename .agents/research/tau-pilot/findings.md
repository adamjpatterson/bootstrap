# Retail pilot: results in plain language

## Outcome

A subsequent [prompt and customer audit](prompt-audit.md) found instruction and
customer-wording confounds. The score ordering below does not isolate a continuation-
format effect. The subsequent [controlled diagnostic](controlled-findings.md) is
now complete.

The graph did **not** outperform the other approaches in this pilot. It scored
lower and used more tokens. The fixed JSON state had the highest observed score.

We ran five original τ-bench Retail **development** tasks three times under each
approach: 45 completed cases, using `gpt-6.2-sol` for both agent and simulated
customer. This was a small development comparison, not held-out benchmark testing
or an exact reproduction of SKILL.state.

| Continuation | Original scorer success | Input tokens, agent only | Output tokens, agent only |
| --- | ---: | ---: | ---: |
| Transcript | 13/15 | 575,500 | 7,162 |
| Fixed JSON state | 14/15 | 545,885 | 22,098 |
| Editable graph | 12/15 | 747,882 | 27,379 |

Token totals include every pilot attempt, including one quota-interrupted
transcript attempt. They exclude the three preliminary calibration episodes.
Cached input is already included in input totals. There were five distinct
task scenarios, not 45 independent tasks.

For the 12 task/trial groups where **all three** approaches succeeded, mean agent
input was approximately 40,488 tokens for transcript, 38,110 for fixed state,
and 54,237 for graph. That conditional comparison excludes failed/interrupted
attempts; the overall totals and per-attempt records retain them. The graph's
extra input is visible even on equally covered, successfully completed work.

## What failed

All approaches passed every trial of the first four scenarios. All six scored
failures occurred in the fifth scenario, concerning malfunctioning earbuds.

The customer opened with a troubleshooting question. The benchmark's hidden
customer goal and reference database change required a refund. Successful runs
elicited a return request, obtained confirmation, and submitted the return.
The zero-reward runs transferred the technical issue to a human before reaching
that refund workflow. Those simulated handoffs ended the benchmark episode and scored zero.

This distinction matters: the available retail tools do not provide technical
troubleshooting. A handoff can reflect how the agent understood the visible request and the
services it could provide, rather than loss of an earlier fact. We retain the original
scores, but these traces do not establish a graph memory failure or a general
reasoning disadvantage. The customer simulator generated its own conversations
in each run, so paired tasks did not imply identical observations.

The graph had **three rejected submissions**, all recovered from:

- Twice, an `Edit: add` retained the existing continue directive while adding
  execute, leaving two directive values.
- Once, a patch retained continue while supplying active action fields and a body.

These are protocol failures. They were distinct from the refund-scenario outcome
failures. There were no provider errors or output-truncation interruptions.

## Cost and time

Calibration, the pilot, and the quota-interrupted attempt together made **613 API
calls**. Running the episodes one after another took **1,214.5 seconds**, about 20 minutes;
implementation, offline tests, image builds, and analysis are not included.

At the published Standard short-context model rates, the token-based estimate is
**$4.85**. The deliberately conservative spending calculation was **$5.86**.
Neither number is an account invoice. The rate calculation includes input, output,
cache reads and cache writes; usage reported 64,177 cached input tokens and
294,438 cache-write tokens. The maximum reported input was 10,511 tokens.
The rate estimate separates ordinary input from cached/read and cache-write
buckets before applying their rates; cached and written input are not counted
again at the ordinary input rate. Rates were checked against the [model pricing page](https://developers.openai.com/api/docs/models/gpt-6.2-sol).

The original $5 conservative controller paused after 34 completed cases, during
the next case. An Operator-authorized extension finished only the remaining
scheduled cases. The quota-interrupted mock case restarted from a fresh database;
its first attempt and cost remain in the records. No failed model outcome was
rerun to obtain a better score. There were **46 pilot attempts for 45 completed
scheduled cases**, plus three completed calibration episodes.

## What this tests

The research adapter uses the real upstream tools and outcome scorer, a shared
text action body, and matched model settings. The graph condition reuses Bootstrap
0.10.0 framing, stable graph edits, entry validation, and Reflect bookkeeping,
with benchmark-specific fixed instructions and a retail action dispatcher. It is
an adapted continuation condition, not a measurement of the full production Host.

Every episode began fresh. The longest observed input was far below a long-context
limit. We did not test learning transfer between tasks or extended operation across
hundreds of actions. No graph episode changed its procedure literals or
Operation-to-next flow, and none chose a Reflect handoff. Three added next links
on inquiry/result resources; those were not changes to the Operation workflow.

The result therefore weighs against an automatic graph advantage on these short
retail workflows. It does not answer whether mutable procedures or structured
continuation help over a much longer inquiry. The individual scores are too
clustered and few to establish a reliable ranking between architectures.

## Checks and evidence

- 31 offline research checks pass. The initial pilot image passed 26 checks;
  the budget-continuation image passed 30. The additional reporting check ran locally.
- The existing 353 application tests pass; wheel and source builds succeed.
- Offline replay reproduced the accepted observations from all 49 attempts and
  independently recomputed all 48 terminal rewards, including the six zero scores.
  The quota-interrupted attempt had no terminal score to recompute.
- Token totals were independently summed from provider responses.
- Live calls used a healthy VPN-connected, read-only research container with no
  production instance volume mounted. Existing instances and the application
  release were unchanged.

[Structured results](results.json) include all pilot attempts, source revision,
counters and verification scope. [Methods and commands](README.md) describe the
adapter. Full synthetic customer/model trajectories, executed code bundles, and
graph snapshots are retained privately; they are not included in this curated
public note. The aggregates alone are not a complete independent replay package.

## Next direction

Before a larger paid comparison, audit the fifth scenario's goal-elicitation and
handoff behavior and choose tasks that require longer continuation. Keep this
pilot unchanged. Separately, the three recovered graph errors justify checking
whether the exchange instructions make replacement of Round directives clear.
Do not change serialization semantics or infer a reasoning improvement from that
interface correction.
