# Research question: context-dependent latency and behavior

Agent-maintained research question, not a finding. Deferred while the process-
representation study proceeds. This note contains no private conversation transcript.

## Question

Can a reproducible contextual structure, including self-referential relationships,
produce a persistent change in response latency and task behavior across otherwise
matched model requests?

Distinguish this observable question from the proposed mechanism: extra recurrent
latent computation before token emission. A timing effect alone does not identify
its internal cause. Generating hidden tokens, processing the prompt, cache behavior,
serving-system work and adaptive latent computation are distinct explanations.
Repeated slow responses from a context are a candidate observation to reproduce,
not evidence that a particular mechanism has been established.

## What would be useful evidence

Preserve candidate contexts and the preceding contexts where behavior was ordinary,
with appropriate consent and private storage. Replay them in fresh requests,
interleaved with controls. Record the model/version, endpoint, effort, input size,
cache information, output allowance, tools and service settings.

Change self-referential relationships selectively. Control length, facts, instructions
and task difficulty as closely as possible; document what cannot be held fixed.
Look for reproducible appearance, persistence and disappearance of timing and
behavior differences. Define the latency event and task-quality measures before
comparing conditions, rather than selecting striking responses afterward.

Measure request submission, first stream event, first visible output, subsequent
output timing and completion separately. A stream event is not necessarily a model
token; first visible output need not be the first token generated internally.
Retain reported reasoning-token counts as counters, not proof of a reflective process.
Client timings cannot fully separate provider queueing, prompt processing, hidden
work and delivery behavior without additional telemetry.

The retail controllers used non-streaming requests and measured total request time.
They did not instrument this question. A long first-output delay cannot be inferred
from their end-to-end duration alone. Access to an instrumented open model could
later distinguish additional internal iterations from token-mediated computation.

## Why graphs may help investigate it

A graph offers named relationships that can be preserved and altered deliberately.
If the effect can be represented in that form, it may be easier to study than a long
conversation in which task content, self-reference and ordering change together.
This is a hypothesis about experimental tractability, not an established advantage
of graph continuation.

## References

- [NVIDIA AIPerf timing definitions](https://docs.nvidia.com/aiperf/dev/reference/ai-perf-metrics-reference): distinguishes first-token and first-output measurements.
- [OpenAI reasoning guide](https://developers.openai.com/api/docs/guides/reasoning): documents reasoning tokens before response output.
- [Recurrent-depth latent reasoning](https://arxiv.org/html/2502.05171v2#S6.SS1): demonstrates adaptive iteration in a particular research architecture; it does not identify the architecture behind a hosted API.

## Current priority

Continue the [process-representation study](process-factorial-plan.md). Do not add
latency interventions to its three-factor comparison. Future streaming measurements
should have their own explicit contract and controls. Revisit this question when a
replayable candidate context or an instrumented model makes a discriminating test
possible. No special prompt or historical citation has been verified by this note.
