# Controlled retail diagnostic: what we learned

Agent-maintained research notes. The diagnostic is complete. It uses one previously
inspected development scenario, not held-out benchmark testing.

## The main finding

**The customer's wording changed the direction of the interaction across formats.**
The earlier graph score cannot be treated as a demonstrated graph memory failure.
A matched follow-up also did not reproduce a graph disadvantage relative to transcript.
It did not demonstrate a graph advantage either.

We ran 60 identical-input decision probes and 30 complete conversations. The second
opening differed only by adding: “Is there anything else I can try?”

## The next decision

After a constructed authentication/account/order lookup:

| Customer opening | Transcript | Fixed JSON | Graph |
| --- | --- | --- | --- |
| Complaint only | Offered a return: 5/5 | Offered a return: 5/5 | Offered a return: 5/5 |
| Added troubleshooting question | Product lookup: 5/5 | Product lookup: 4/5; human transfer: 1/5 | Product lookup: 5/5 |

At the opening-only snapshot, all 30 first actions asked the customer for account
information. Actions in these probes were proposed, not executed. We manually checked
the return-offer descriptions rather than equating any occurrence of “return” with
an offer. These probes receive no official success score.

## The complete conversations

Each cell below contains five fresh conversations with the same initial message,
public policy, mock starting database and simulator settings.

| Customer opening | Transcript passed | Fixed JSON passed | Graph passed |
| --- | ---: | ---: | ---: |
| Complaint only | 3/5 | 4/5 | 4/5 |
| Added troubleshooting question | 0/5 | 2/5 | 0/5 |

The original scorer checks the expected database change: a return. All 17 failures
ended in human transfer before that return. Their visible actions and handoff
summaries concern troubleshooting outside the available retail tools. These traces
do not establish that an earlier account or order fact was forgotten.

The opening was not the whole explanation. In some complaint-only conversations,
the agent offered return/exchange **and troubleshooting**. The simulated customer
selected troubleshooting, and the agent transferred the issue. One customer
explicitly requested human troubleshooting before deciding about a return.

All 13 return actions followed an explicit affirmative customer response in the
recorded dialogue. One successful fixed-JSON episode requested a return and later
transferred to support; its database still matched the scorer. A human transfer is
therefore not automatically a scored failure. The original reward remains a limited
outcome check, not an exhaustive service-quality or policy audit.

Fixed JSON had two successes with the explicit question, while transcript and graph
had none. Five repetitions on this one scenario cannot establish a reliable format
ranking. Subsequent customer replies remain adaptive and differ between conversations.

## What was controlled

Saved request payloads confirm one byte-identical common system block and one model-
parameter set across every condition. All four wording/snapshot fixtures were
byte-identical across conditions and repetitions before representation encoding.
The shared workflow text appeared once at user priority in each initial context.
Reflect and unequal task-specific examples were removed. The graph used a minimal
editable process. Production templates and existing instances were unchanged.

Representation adapters, memory maintenance, message segmentation and process
mutability still differ. This compares controlled continuation packages, not Turtle
syntax alone. No condition underwent compaction.

The model was gpt-6.2-sol with medium reasoning and a 4096 output-token limit. Trials
rotated condition order. The simulator's first message was frozen instead of
independently generated; its subsequent behavior used the upstream simulator prompt.
The constructed authenticated snapshots supplied account/order observations to all
conditions; they were not natural trajectories produced by the tested agents.

## Tokens and protocol behavior

Agent totals for the complete conversations, including rejected attempts:

| Condition | API responses | Input tokens | Output tokens | Reported reasoning tokens |
| --- | ---: | ---: | ---: | ---: |
| Transcript | 58 | 288,366 | 3,755 | 396 |
| Fixed JSON | 72 | 342,415 | 13,420 | 392 |
| Graph | 59 | 310,164 | 8,874 | 187 |

Reasoning tokens are included in output. Cached tokens are included in input.
These counters do not measure thought quality. Conditions performed different
amounts of work: transcript made 58 actions, fixed JSON 71, and graph 59.
Higher total tokens cannot therefore be read as a pure representation penalty.
Graph generated less output than fixed JSON here, unlike the first pilot; these
observations do not establish a fixed token ordering between formats. The aggregate
results also retain measured API-request seconds by condition, including customer
calls. They exclude time outside the request timer and are not an end-to-end latency
comparison.

The decision probes had three rejected fixed-JSON submissions; the full conversations
had one. All recovered. Transcript and graph had none in either cohort. No provider,
truncation, action-limit, or early-stop failures occurred in the behavioral cohorts.

A separate first preflight exposed ambiguous literal-header wording: one transcript
case made two rejected submissions. We retained it, clarified syntax before the
cohort, and froze that clarification for both stages. It is not a behavioral retry.

## Verification and cost

All 30 complete episodes were independently replayed through the original upstream
environment. Every accepted observation and terminal outcome matched. Provider
usage was independently summed for all 90 behavioral cases. The research checks
passed: 36 in the execution image, then 38 locally including reporting checks.

The work ran in a read-only isolated container sharing the healthy VPN namespace,
without the production volume. Private requests, responses, fixtures, final graphs
and executed source bundles were retained. The production application kept running.

Including the separate preflight, there were 254 agent and 72 customer calls. The
conservative usage estimate was **$3.60**, not an account invoice. It charges all input
at $2.50/M and output at $10/M without cache-read savings, based on the checked
[model pricing](https://developers.openai.com/api/docs/models/gpt-6.2-sol).
The Operator removed the proposed monetary ceiling; finite schedules and per-episode
call, action, input and time guards remained.

See the [design](controlled-follow-up.md), [controller](controlled.py),
[offline assessor](assess_controlled.py) and [aggregate results](controlled-results.json).
Full private dialogues are not reproduced here.

## What to do next

Stop tuning this earbud scenario. We have identified request interpretation and
interactive branching as major influences; no production Host fix is indicated by
these results. Preserve the controlled adapters and test a longer task where earlier
constraints and evidence must support later decisions. That would give structured
continuation an opportunity to help, rather than asking a short retail interaction
to demonstrate an advantage it may not need.

A [follow-up inspection](graph-follow-up-inspection.md) traces the complaint-only
Graph failure, enumerates the treatment changes, and measures the reduction in
model-authored resource connections.
