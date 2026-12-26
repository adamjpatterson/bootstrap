# Retail pilot: prompt and customer audit

Agent-maintained research note. This is a post-hoc audit of the preserved first
pilot, not a new experiment. No additional paid calls were made for this audit.
Private dialogues and identifying details are omitted.

## Finding

The pilot cannot isolate an effect of continuation format. Both the format-specific
instructions and the customer openings differed. Keep the original scores and raw
records; do not interpret their ordering as a demonstrated architecture ranking.

## Checks performed

Read all 358 archived agent request payloads across calibration, pilot and completion
stages. The public retail policy, advertised action definitions, and common opening
instruction block were byte-identical across conditions. Each condition used one
unchanging system message. All agent requests used the same model, medium reasoning,
4096 output-token limit, default service tier, and store=false.

The complete system messages were different:

- Transcript supplied the action frame and retained conversation history.
- Fixed JSON supplied seven domain-specific state fields, retention guidance, and
  a worked authentication example asking for an email address.
- Graph supplied additional process and edit guidance, entry validation requirements,
  and an optional self-prompt mechanism. Its user-role seed also supplied procedures.
  Generic Finish wording about waiting for human input did not fit the benchmark
  bridge, which did not offer that directive.

All conditions could respond to the simulated customer and transfer to upstream
human support. No Bootstrap human-contact tool was exclusive to graph.

None of the 16 graph episodes, including calibration, accepted a Reflect submission.
This establishes non-use of the explicit mechanism, not absence of internal reflection.
Its availability and descriptive instructions still differed between conditions.

No condition underwent compaction. Graph input included its protocol, seed and saved
request/result records; output included edits. Three rejected graph submissions
added overhead. These factors complicate attributing token differences to RDF itself.

## Failed-scenario openings

Inspected the actual first agent inputs for all nine earbud episodes. Six openings
explicitly asked whether there was anything else to try; all six failed the original
scorer. Three openings described the complaint without that explicit further-
troubleshooting question; all three passed. Generic requests for help were classified
separately from an explicit request for further troubleshooting.

| Condition | Complaint-only openings: passed / total | Further-troubleshooting openings: passed / total |
| --- | ---: | ---: |
| Transcript | 1 / 1 | 0 / 2 |
| Fixed JSON | 2 / 2 | 0 / 1 |
| Graph | 0 / 0 | 0 / 3 |

Failures transferred the technical issue before completing a return. Passing runs
elicited the refund request and completed the return. The benchmark's hidden goal
required a refund; it was not fully expressed in every opening. This perfect
association is descriptive evidence of a confound, not proof that wording caused
the outcomes. Later simulated replies also varied.

## Recommended focused follow-up

Use the failed scenario as a diagnostic; include both successful and unsuccessful
opening variants. Do not select only failed trajectories. Freeze each opening
across all three conditions, balance order, and repeat. Leave the original pilot
unchanged and label this follow-up as development on an inspected scenario.

First test a controlled continuation comparison:

1. Share the exact objective, retail policy, actions, retention guidance, and
   decision/review guidance. Put this common block first.
2. Keep format adapters minimal. Remove the fixed arm's task-oriented worked example
   or supply equivalent examples to all conditions.
3. Remove the graph-only Reflect option and Reflect-specific instructions from the
   research condition. Remove inapplicable waiting and human-message procedures.
4. Use a minimal editable Process graph. Supply the same substantive workflow
   guidance to the other conditions in their instructions. Match initial factual
   information, not byte length or serialization syntax.
5. Preserve adaptive later customer replies and explicitly acknowledge that these
   still diverge. Use a scripted customer diagnostic if isolating opening wording
   requires holding later replies fixed; report that separately from upstream
   interactive scoring.
6. Record original reward, handoff versus return actions, visible customer requests,
   invalid submissions, tokens and elapsed time. Define comparisons before execution.

This comparison changes several unequal components together to create a controlled
baseline. It cannot identify the individual effect of removing Reflect or changing
seed topology. Test those separately only if the baseline motivates that question.
After diagnosis, assess generalization on additional uninspected scenarios rather
than presenting this selected case as a benchmark-wide result.

The [revised follow-up design](controlled-follow-up.md) separates identical-input
decisions from full conversations and adds a prompt-parity audit before execution.
