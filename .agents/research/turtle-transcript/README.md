# Turtle transcript mechanics

Agent-maintained records of the prototype and integrated Host trials. Their
original conditions and evidence limits are preserved below. See the
[design](../../dev/turtle-transcript-design.md),
[implementation progress](../../dev/turtle-transcript-progress.md), and
[current protocol](../../../docs/reference.md#turtle-transcript).

The first live trial asked the model to create a file containing quotes, a
backslash and a final newline, inspect it, consolidate before a final verification,
then verify again and stop. The request explicitly required that handoff; this was
a protocol mechanics test, not a spontaneous consolidation or reasoning study.

The model used four calls without a rejected submission:

1. Added artifact/task triples and requested a shell command to create and inspect
   the file's bytes.
2. Retained an observation, its qualification and pending verification as triples,
   then requested consolidation.
3. Compared the actual file bytes with the retained expected contents.
4. Recorded the verification outcome and stopped.

Actual Host outputs and the controller's final file check agreed. Offline replay
checked the request contexts and source transformations. The [assessment](mechanics-assessment.json)
records that scope, including the absence of an independent workspace snapshot.
Raw requests, responses and execution records remain private.

The trial used gpt-6.2-sol with medium reasoning and at most 8,192 output tokens.
It consumed 5,010 input and 633 output tokens; reported cached input was zero.
One short trial does not measure a caching advantage or an architecture ranking.

`trial.py` is an isolated root-Host/separate-worker driver for the candidate image.
It is not the application's public launch interface. The exact executed sources
and image identity were frozen before the first call. Subsequent prototype guard
changes have separate deterministic tests; current checkout source is not a claim
of byte identity with an earlier executed image. Do not silently replace original
failed or successful trial records when the controller changes.

## Integrated Host trial

A second trial used the ordinary CLI Host and bundled transcript inputs after
independent review. It completed nine calls, with no rejected submissions and
one consolidation. Two deliberate four-call pauses resumed successfully.

The model did the following:

1. Created a file containing quotes, a backslash and a literal `# consolidate` line.
2. Read the actual file and asked for a review label.
3. Retained the answer and connected next steps, then consolidated.
4. Read the file again, created and verified a verdict file, sent a linked reply,
   and stopped.

Before consolidation it added procedures for verifying the sample, writing and
checking the verdict, and reporting. Those procedures referred to the file and
review-label resources. The next request received the retained graph without the
temporary command/result comments. It then performed those remaining steps.
This is a concrete example of retaining continuation as connected RDF, although
the task explicitly asked for that handoff.

An independent workspace snapshot confirmed both exact files. Each API context
parsed as Turtle; ordinary appends preserved the earlier source prefix. Only the
two intended file-writing shell commands were submitted. Usage was 30,713 input
and 1,538 output tokens; reported cached input was zero.

The controller's first final checks used an unsupported internal worker operation
and failed. The application's file-read actions worked normally. A subsequent
worker-side byte check and the workspace snapshot confirmed the results. The
original controller checks were preserved with that limitation. See the
[integrated assessment](integrated-assessment.json) for counts and source sizes.

This was one integration trial with a fixed controller answer, not an independent
human judgment or a comparison of reasoning performance. Production and the
published default were unchanged. Raw records remain private.
