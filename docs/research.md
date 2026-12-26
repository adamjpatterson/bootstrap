# Research questions

> This document is agent-maintained and has not yet undergone human review. Human review is planned.

Bootstrap Graph explores whether a model can develop useful capabilities by repeatedly
revising the persistent structure that guides its work. That structure contains
both procedures and knowledge, so a revision can change what a later cycle knows
and how it approaches a task.

We are studying the model together with its **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)**, fixed instructions,
tools, and graph. Saved graph revisions let us inspect, compare, and restore
what guided the model's work. The fixed Development instruction asks the model
to develop its graph as the inquiry progresses; the model chooses whether and
what to change.

## Cumulative capability

Can successive revisions enable work that the earlier configuration could not
reliably perform? A new convention may represent a capability if it changes what
later cycles can accomplish. A larger graph alone does not show that improvement.

Useful observations include later work that depends on an earlier revision,
reuse on a different problem, and improvements that persist across fresh cycles.
Comparisons should account for extra information, tool access, and computation.

## Coherent development

Do successive changes build on one another, or produce repeated restatements?
Can the model correct, consolidate, or remove an earlier convention? When does a
specialized approach help, and when does it restrict useful exploration?

## Process and knowledge together

Does keeping editable procedures alongside retained findings help the model
organize an inquiry? Which effects depend on the relational graph, and which can
be explained by its procedural text, the fixed instructions, or ordinary use of
saved information?

## Retained evidence

What should survive a cycle? How does the graph distinguish a historical observation
from a current fact? How does a later cycle find the evidence needed to correct an
old claim after the original conversation has left context?

An inaccurate finding or unhelpful procedure can persist along with useful ones.
We should preserve inconvenient outcomes and examine changes in actual work,
including occasions where the model stops or revises its direction.

### Graph as continuation

Instead of accumulating a narrative work log in a Continuation node, the graph
could retain the current findings, dependencies, unresolved questions, and next
steps as relationships. The graph could explain why its current state exists,
with links to further detail rather than an ever-growing transcript in one node.

Distinguish two kinds of history:

- **Model-authored history:** findings, decision rationale, earlier approaches,
  and any other history the model chooses to retain. The model may organize it in
  the graph or in files linked from the graph and read those files as needed.
  The model chooses what history to create or retain.
- **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)-authored history:** automatic transcripts, checkpoints, and execution
  logs. These should remain available to the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** but outside the model's
  reach, so they do not become an implicit continuation mechanism.

Preserving history does not require loading all of it on every cycle. Selective
retrieval and consolidation are possible model choices, not mandatory deletion
rules. The aim is organized continuation, not historical amnesia. This is a design
intention: local same-user mode cannot enforce separation from **Host** records.

**Hypothesis:** an organized representation of what matters now may support
continuation better than an increasingly long account of what happened.

#### Open questions

- What evidence and rationale must survive for later cycles to revise a decision?
- Can the model consolidate history without losing the reasons behind its current
  process?
- When should it consult its own archived history rather than expand the active
  graph?

## Graph-mediated execution

Graph mode uses one submission interface for edits and action selection. Turtle describes changes to the Process graph and names the action’s result resource; a separate literal body carries a command or human message. The Host saves the proposal, performs the action, records the actual outcome in the graph, and supplies the complete graph to fresh context.

The graph carries procedures, knowledge, pending work, and results. The model can revise their relationships while the Host controls credentials, available actions, call rates, and execution limits. Native function-tool mode remains a comparison architecture.

**Hypothesis:** expressing interaction through the same structure used for process and knowledge may help the model organize and revise its direction across cycles. Successful execution and continuation establish that the interface works; comparative reasoning benefits remain an open research question.

### Open questions

- Does this organization help continuation compared with direct tool calls?
- What minimal request/result vocabulary does the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** need while leaving other
  relationships emergent?
- How should pending, completed, failed, and uncertain actions be represented so
  a restart does not blindly repeat an action? Request identifiers alone cannot
  guarantee exactly-once execution of external effects.
- Can independent requests be grouped without obscuring their outcomes?
- Which results should remain in the graph, be summarized, or become links to
  larger artifacts?
- Does restarting after each round of requests impose excessive input cost or
  latency compared with several dependent tool calls in one context?

## Stable ordering and context reuse

A possible layout would put stable definitions and procedures near the beginning
of the supplied graph, with frequently revised state and requests later. Older
nodes might be candidates for the stable region, but age alone does not establish
that their content will remain unchanged.

**Hypothesis:** keeping the beginning of the input unchanged may allow more
prompt-cache reuse as the graph develops. What matters here is the exact text
sent to the provider, including preceding messages and tool configuration.
Two Turtle files can describe the same graph but have different text, so the
graph's meaning alone does not determine cache reuse.

### Open questions

- Can serialization preserve a stable prefix across additions, deletions, and
  procedure revisions without retaining obsolete content?
- Do the selected provider's cache rules allow measurable reuse with this layout?
- How should stable-prefix placement interact with presenting vocabulary
  definitions before their use?
- Does ordering affect the model's use of the graph independently of any cache
  savings?

## Model-selected configuration

A configuration node in the graph could let the model choose which model to
request for the next cycle and which settings to use, where the provider supports
them. These could include temperature, reasoning effort, sampling controls, and
output limits. A revision made in cycle 100 could
therefore change the configuration used for the first response in cycle 101,
including the response that selects tool calls. It would not change settings
retroactively for a response already generated.

**Hypothesis:** revising inference settings alongside procedures and knowledge
may help the model vary its approach as the inquiry develops. Temperature is a
particular candidate: investigate whether changing sampling variability helps
exploration, consolidation, or recovery from an unproductive direction.

The graph could also request how its content is assigned to message roles, such
as system, user, or assistant where the API permits. Currently the graph is a user
message and fixed **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** are supplied separately. Role assignment
would be a distinct change from editing the graph's procedural content.

The intended direction is broad model discretion under **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**-defined controls.
The **Operator** could restrict or override settings, particularly model selection,
spending limits, and call rates. Requests must fit the selected provider's role
protocol and supported parameter combinations.

The model needs to know which settings are actually in use, as well as which it
requested. The **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** could report them as graph data or in a separate message,
including settings that were rejected, overridden, or left at provider defaults.
It should be clear which information came from the **Host** and which settings
were requests written by the model.

### Open questions

- Does choosing temperature or other settings improve subsequent work compared
  with a fixed configuration?
- Which settings should apply only at fresh-cycle boundaries, and could any
  usefully change between calls within a cycle?
- How should the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** expose effective settings without treating an unspecified
  provider default as a known numeric value?
- How should the **Host** handle unsupported requests or a switch to a model with
  different parameter and tool capabilities?
- What does changing message-role assignment contribute beyond changing the
  instructions themselves?
- Could reflection retained as graph content or supplied through a selected message
  role help steer the next action? How does that compare with reflection in an
  ordinary assistant response?
- How can broad model control coexist with explicit **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)** overrides and a
  dependable budget boundary?

## Recursive self-prompting

In the earlier native implementation, the `reflect` tool made a model-authored prompt available as a new message under
an **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**-allowed role. Its originating call and matching acknowledgement stay
in context. Preserving that origin matters: the model sees that it selected the
question rather than receiving an unexplained external instruction.

**Hypothesis:** changing the role in which a self-authored prompt is encountered
may help the model steer subsequent work. Possible contributions include role
assignment, repetition, the prompt's content, and recognition of self-authorship.
That implementation retained all of these; it does not establish which
contributes to any observed effect. The editable graph guides when to use the
tool, while the **[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-host)** leaves that choice unenforced.

In the current implementation, reflection is a procedure interpreted from the Process
graph. The model can retain an assessment as resources connected to the result,
evidence, and affected work. Each fresh Process graph is supplied as a user-role
message. The optional Reflect directive also preserves an explicitly model-authored
prompt as a pending resource in that graph, with a receipt identifying its focus.
It does not inject a separate prompt or change message roles. These are distinct
approaches to compare.

### Open questions

- Does a self-authored prompt inserted as a user message change later actions
  compared with the same text returned only as a tool result?
- What changes when the originating call remains visible versus when authorship
  is omitted? This would be a different experimental condition, not the default.
- Does reflection produce useful reconsideration, repeated restatement, or loops
  that consume the call allowance?
- Which effects persist in later cycles through model-authored graph revisions?

## Continuing the inquiry

Practical runs can expose missing mechanisms before more formal comparisons are
worthwhile. Recording the starting payload, model settings, revisions, actions,
and outcomes makes those runs easier to interpret. Software verification,
individual observations, and claims about general capability answer different
questions and should be reported separately.
