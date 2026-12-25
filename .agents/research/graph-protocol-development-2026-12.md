# How the graph exchange developed

Agent-authored curated summary, 2026-12-25. These observations explain design
choices; they are not a protocol specification. Use the [current reference](../../docs/reference.md#graph-exchange)
for application behavior. Complete replication artifacts are not included; see
[evidence availability](README.md#evidence-availability).

## Early graph-mediated execution exposed information loss

An early prototype represented an action and its actual result in the graph and
started fresh context after each accepted submission. Its first pilot carried
four actions across fresh contexts, then stopped on an execution-ID collision.
The model reused an inspection resource, while the Host treated that resource's
IRI as a permanent execution identity. The interface needed to distinguish a
semantic resource from a particular execution.

Host-managed tickets removed that identity conflict. A later pilot nevertheless
stopped after 111 accepted submissions and 152 API attempts without the requested
report. Its graph had dropped task and environment details. There were 41 rejected
proposals involving syntax or escaping. Matching request/result delivery had passed
the collector audit: correct transport had not ensured useful continuation.

This failure motivated clearer explanations of what survives a restart and what
result-resource reuse overwrites. Action parameters also nested shell text inside
JSON inside Turtle inside native tool arguments. That was avoidable encoding work.
A subsequent direct-RDF version and an unchanged fresh repetition completed their
repair tasks, but several instructions and interface details changed together.
Those positive trajectories did not isolate which change helped.

## A literal body removed one encoding layer

The framed protocol lets graph edits precede a boundary and ordinary command text:

```text
Edit: set
x:Round x:directive x:execute ;
    x:action "shell" ;
    x:result q:DirectoryListing .
---BOOTSTRAP-BODY---
ls -la project/
```

The command body needs no Turtle or JSON quoting. Its own shell syntax still
matters, and Turtle edits still require valid syntax. The Host serializes the
actual command and outcome together into the next graph.

A pilot compared direct-RDF command literals, framed bodies, and framed bodies
with stable ordering. All three completed the same small program and passed 22
independent checks. All seven framed commands matched the executed text exactly.
The direct-RDF run corrected a Python quoting error; each framed run corrected
one missing-prefix rejection. One run per interface cannot establish an error
rate or cognitive advantage.

Selective edits later inherited namespace bindings from the supplied graph.
Both archived missing-prefix edits then parsed without changing their command
bodies. In a subsequent two-stage planner task, all seven accepted submissions
used inherited prefixes; independent checks passed 31/31 and then 81/81. The
later graph linked the new scope requirements and outcome to earlier work, while
qualifying what the earlier examples had actually checked.

## Stable ordering and caching answer different questions

Stable presentation kept existing named subject blocks in order and appended new
blocks in the reviewed pilot. This made saved text predictable for inspection.
It did not establish a reasoning improvement.

Reported cache reuse varied. A later 16-call diagnostic moved only the exchange
Round block to the tail for two adjacent real graphs. It used reversed layout
order and exact-repeat controls. Neither layout reported cached tokens when
moving to the changed graph. Exact repeats did reuse cached input in both layouts.
The longer unchanged byte prefix was therefore insufficient in that setup.

No actions from those cache probes were executed. This observation concerns that
layout intervention and request structure, not all caching strategies. It gives
no basis to promise a caching improvement from node order alone.

## What the Host handles

The current architecture separates revision preconditions, execution identity,
atomic saves, actual result attribution, and conservative recovery from the
model's choices about meaning, inquiry, retention, and procedures. Those mechanical
checks do not validate the semantic quality of the retained graph.

The initial protocol faults and information-loss trajectory remain part of the
research record. Later successful trials were new attempts, not replacements for
those failures. Archive sources: Architecture 01–05 and Cache 01.
