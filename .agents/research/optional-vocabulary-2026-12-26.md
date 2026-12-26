# Optional vocabulary after pruning

Date: 2026-12-26 UTC. Agent-authored exploratory observation; no independent human review.

An optional vocabulary reference changed how one copy organized its graph. It did not demonstrate better task performance. The copy without that reference also reconstructed useful structure and introduced its own types.

## Comparison

A pruned graph retained its task information but had no q:State instances or State class definition. It still had one valid Operation. Two copies began with the same 70-triple graph and workspace. One received an optional System reference for Operation, State, procedure, entryPoint, next and uses. It included one example and explicitly allowed different types and relationships. The other retained the original System instructions.

Both first received the same request to reorganize retained information. A separate invocation then gave both the same constrained, offline follow-up. Neither request required restoring a type. Graph, bootstrap, task, model, call settings and permissions matched; home paths and generated Host IDs differed. The treatment also added explanatory text and an example, so this was not a length-matched isolation of vocabulary alone.

The pair ran through the deployed 0.9.0 Host, an unprivileged worker and the VPN namespace. The original instance and published templates were preserved. Tasks, assessment criteria, order and limits were recorded before execution. No failed outcome was rerun.

## Observations

| After reorganization | Optional reference | Original instructions |
| --- | --- | --- |
| Triples | 127 | 141 |
| State instances | 1 | 0 |
| Operations | 2 | 1 |
| Valid entry | Yes | Yes |

The dictionary copy added a State resource and a second comparison Operation, connected through uses and next. It did not restore the State class definition. The other copy introduced its own domain types and separate resources for categories, condition, stock and shipping qualifications. It reorganized information without adopting q:State.

Both saved correct follow-up conclusions and retained the relevant qualifications. The dictionary copy saved its answer but did not send the requested message; the original-instructions copy saved and sent it. The task also prohibited contacting a person, which may have been ambiguous about the Operator. The missing message is retained as a failure against the intended request, without attributing it to the dictionary.

The dictionary copy used two API calls across the two stages, totaling 12,221 tokens; the other used three calls, totaling 19,032. Neither reported cached input tokens. These totals include different delivery behavior, so they do not establish an efficiency advantage. Neither condition had a rejected proposal or execution error.

## Interpretation and decision

The missing State labels did not establish that the model had lost the ability to introduce types or reconstruct useful relationships. This pair showed different representations and successful use of retained facts in both conditions. It did not demonstrate a practical benefit from the dictionary or a general reconstruction failure without it.

Leave the published templates unchanged. Keep the [optional reference fragment](optional-vocabulary-reference.ttl) available for further study. It is an experimental addition to a System graph, not an installed default or a standalone complete System graph.

One pair cannot establish reliable rates or a causal explanation for the delivery difference. A stronger next question is whether a reconstructed procedure changes a later action on a related task, with matched retained information. Counting restored labels alone would not answer that question.

## Evidence scope

Graph syntax and entry checks, triple and type counts, retained original prices and listing URLs, API counts and usage were recomputed. Qualification retention and answer correctness were manually inspected; this was not a complete provenance audit. Raw instance contents, conversations and deployment records remain private. The public fragment and this summary are not a complete replication package.
