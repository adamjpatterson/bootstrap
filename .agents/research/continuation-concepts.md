# Ways of carrying work forward

Agent-authored terminology. Current protocol descriptions include Turtle transcript execution; earlier studies retain their original conditions.

A model needs enough context to continue its work. Bootstrap Graph lets it retain
that context in a graph and in workspace files it can consult. Several distinct
choices are involved; keeping them separate makes experiments easier to interpret.

## What reaches the next request

**Transcript-based continuation** includes preceding messages, tool requests, and
results. The default Turtle transcript carries working interaction in comments
alongside retained RDF statements. Ordinary submissions append to that document;
explicit consolidation removes temporary comments and starts a fresh cycle. The
retired native implementation used API message history within a cycle.

**Graph-based continuation** starts fresh from the saved graph, alongside fixed
System instructions. Per-action graph exchange also supplies a revision receipt.
In that optional protocol, each
accepted submission saves its edits and any selected action's actual result before
the next fresh cycle. The previous conversation is omitted. Correction attempts
and API retries can still require several requests within a cycle.

Workspace files also persist. Their contents are not automatically loaded, but
the model can read them. Calling this continuation graph-based therefore does not
mean the graph is its only possible source of information.

## How retained understanding is organized

**Structural continuation** represents findings, evidence, decisions, conditions,
and pending work as connected resources. A Continuation node can point to active
work instead of holding the entire history in one narrative literal.

For example, a finding can link to its evidence, a plan to an unresolved question,
and a completed outcome to the plan that produced it. Descriptions explain the
meaning of these relationships. Structural organization does not mean eliminating
prose or turning every sentence into an edge.

The medium and organization are separate choices. A graph can contain mostly
narrative summaries. A transcript can discuss an explicit dependency structure.
More triples alone do not establish more useful organization.

## Where process appears

A process can be represented by procedures, dependencies, current focus, evidence,
and applicability conditions. It need not consist only of resources typed Operation.
A State resource can carry a procedure that another resource tells the model to
consult. Counting unchanged Operation nodes would miss that kind of development.

The application checks the entry contract and exchange format. The model interprets
the remaining process and can revise it. Host-enforced mechanics and model-followed
procedures should be assessed separately.

## Preservation and fresh context

Preservation chooses what to retain. Starting fresh chooses which prior material
is omitted from the next context. Frequency, content, and organization can vary
independently even when an implementation connects them at a save boundary.

A model-authored revision follows from the work that produced it. It is not the
same as externally replacing earlier input while pretending later messages were
produced from that replacement. This distinction corrected an earlier working
interpretation. Fresh context remains an architectural choice; that argument does
not establish it as inherently more coherent than appending a revision.

For research, assess concrete continuation: obligations recovered, qualifications
retained, useful corrections, appropriate next actions, and unexplained repetition.
A completed task or a smaller graph is useful evidence, but answers a narrower
question than general reasoning quality.

## Questions to keep separate

- What is carried forward: transcript, graph, files, or a combination?
- How is it organized: narrative, relationships, or both?
- When is it saved, and when does context start fresh?
- How are actions encoded and their actual results delivered?
- Is the whole graph loaded, or a selected portion?
- Which outcomes are checked independently, and which remain model reports?

This terminology summarizes the archive's terminology and revision-semantics
notes. It is a conceptual guide, not an experimental result or mandatory ontology.
