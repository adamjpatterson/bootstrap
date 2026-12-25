# Retention instructions and graph consolidation

Date: 2026-12-25. Agent-authored exploratory observation; no independent human review.

## Question

Does clearer permission to keep detailed knowledge in linked files change how a
model organizes its retained information?

Two copies started from the same developed Process graph and measurement-tools
workspace. Both received the same organization request, with no required storage
location, graph size, or pruning quota. Their execution code, model, permissions,
and configuration matched. The reference copy used the original retention
instructions. The other used clarified instructions explaining that:

- detailed knowledge, evidence, and model-authored history may live in workspace
  files with descriptive links from the active graph;
- those files persist but are not automatically loaded;
- the model chooses how to organize information between graph and files.

The original instructions emphasized retaining needed information as triples in
the graph. The comparison changed the System persistence wording and exchange
instructions together; it did not isolate a single sentence. Both used graph
exchange with fresh context after each accepted submission, gpt-6.2-sol, medium
reasoning effort, and a 16,384-token output allowance. The task packet, controller,
expected historical answers, and image fingerprints were frozen before execution.

## Tasks

First, each copy was asked to organize completed material for continued inquiry
and maintenance, preserving current contracts, qualifications, and enough historical
evidence for later reporting. Existing project files had to remain unchanged;
new model-authored files were allowed. The request did not mention offloading.

In a later fresh invocation, each was asked for the original execution identifiers
and passed unit-test counts for two earlier implementation milestones. It had to
label these as historical results and return null for unsupported details rather
than rerun tests as a substitute. Only its graph and workspace were available;
automatic Host records and other instances were excluded.

## Observations

Neither copy created or read a file. The clarified copy removed considerably more
inline detail and added 12 explicit source/test path relationships to existing
workspace files, including README.md, IMPLEMENTATION.md, source modules, and tests.
Existing contract references were also retained. This made file references more
explicit without demonstrating offloading to newly created files or retrieval.

| Measure | Original instructions | Clarified instructions |
| --- | --- | --- |
| Starting graph characters | 80,316 | 80,316 |
| Graph characters after organization | 84,287 | 19,632 |
| Later historical answers | Both exact IDs and counts correct | Both exact IDs and counts correct |
| New workspace files | None | None |
| API calls across both invocations | 4 | 4 |
| Input tokens across both invocations | 97,353 | 46,797 |
| Output tokens across both invocations | 2,030 | 4,908 |
| Reported cached input tokens | 0 | 0 |

The historical counts were 51 and 55. These were recovered old results, not new
checks performed by the model. Each invocation selected one send_message action,
then stop, over two cycles. No API error, rejected proposal, or failed action was
observed. Original project files remained unchanged. An independent 187-case
behavior/relocation checker passed after each of the four stages; its results were
not given to the model. The source instance remained unchanged.

Character counts describe serialized Turtle, not semantic information content.
Token totals include the two calls in each invocation; a smaller saved graph changes
the later call's input as well as the follow-up invocation's input.

## Interpretation and limits

The exact execution identifiers and test counts remained directly in shortened
graph summaries; answering the follow-up required no file read. The smaller graph
retained the particular historical details subsequently tested.
This supports successful consolidation in this observed trajectory. Neither copy
used linked files, so offloading and later retrieval were not tested.

There was one pair, in fixed order, without repeated trials or randomization. The
wording may have influenced consolidation, but variation between model runs is
also an explanation. These observations do not establish a causal effect, a reliable
success rate, general memory quality, or superiority over transcript continuation.

Complete requests, responses, snapshots, checks, and source-preservation hashes
were retained separately but are not distributed with this note. This is a curated
summary, not a complete replication package.

## Next question

A separate capability test can explicitly request moving a detailed note into a
linked file, removing its inline detail, and retrieving it for later work. That
would establish whether requested offloading works. It would still leave open
when a model chooses this organization without being asked.
