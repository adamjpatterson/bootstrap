# Turtle transcript mechanics

Agent-maintained prototype notes. The published application's protocol has not
changed. See the [design](../../dev/turtle-transcript-design.md) and
[implementation progress](../../dev/turtle-transcript-progress.md).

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
