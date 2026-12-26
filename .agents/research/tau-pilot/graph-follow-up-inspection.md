# Inspecting the complaint-only Graph failure and output reduction

Agent-maintained follow-up inspection. No new model calls were made. Original
records remain unchanged. This note separates observed edits from hypotheses
about why the model chose them.

## The failed Graph conversation

The only complaint-only Graph failure was trial 2 (zero-based). Its six actions were:

1. Ask for the account email; the customer supplied it.
2. Find the customer ID by email.
3. Retrieve the account.
4. Retrieve the delivered order.
5. Offer a return, exchange options, or help with something else.
6. Transfer to human support after the customer asked for further pairing advice.

The customer's reply after step 5 was: “Is there anything else I can try to get
them to pair? I’m worried they might be faulty.” Thus the explicit troubleshooting
request appeared later even though it was absent from the opening.

Before transfer, the graph's model-authored pending-work literal accurately retained
that request, the customer's concern, the absence of a confirmed defect, and the
fact that no return/exchange had been requested or confirmed. The observed failure
is not a demonstrated loss of those facts. The original scorer expected a return;
the visible interaction instead reached an out-of-scope support request.

## Exact treatment changes

| Component | First pilot | Controlled follow-up |
| --- | --- | --- |
| Common system instructions | Shared role/policy/actions, plus more unequal condition guidance | One identical role, policy, action, retention and review block; condition adapters appended |
| Prompt ordering | Condition instructions before policy/actions | Common policy/actions before condition adapter |
| Editable starting process | Orient, Act, Reflect, Preserve, Finish | One Orient operation with a general assess/act/retain/reassess workflow |
| Starting graph size, before customer opening | 46 triples | 6 triples |
| Initial graph after Host records opening | 51 triples | 11 triples |
| Connected-state guidance | Explicit requests for connected resources, focus links, evidence and qualified assessments | General instruction to retain useful facts and pending work; no equivalent rich connected-resource prescription |
| Vocabulary scaffold | Operation and State classes, process properties, Purpose and Continuation resources | Operation class, Process entry, Orient and Round only |
| Reflect | Optional special directive plus dedicated process node and handoff guidance | Directive rejected; dedicated node and guidance removed; general reassessment remains |
| Customer opening | Independently generated each episode | Frozen complaint, with or without one appended question |
| Other conditions | Fixed JSON had a concrete authentication example | Example removed; common information-role guidance supplied to every condition |

Model, medium reasoning effort, 4096 output-token allowance, upstream actions,
original scorer, GEP edits, inherited prefixes and fresh result-bearing graph context
were retained. The benchmark adapter and starting graph are research conditions;
the production application/templates were not changed. Subsequent customer replies
remain stochastic and adaptive. These simultaneous changes cannot isolate Reflect's
effect, even though no pilot graph used the explicit Reflect directive.

## Output comparison

The first pilot's graph totals cover 15 episodes over five tasks and 114 responses.
The controlled totals cover 10 earbud episodes and 59 responses. Comparing their
raw totals alone exaggerates the reduction attributable to instruction changes.

On the earbud scenario alone, the first pilot had 3 episodes and 16 graph responses:

| Measure | First pilot: earbud task | Controlled: earbud task |
| --- | ---: | ---: |
| Output tokens per response | 196.6 | 150.4 |
| Input tokens per response | 6,065.1 | 5,257.0 |
| Mentioned non-Round triples per response | 6.06 | 2.34 |
| Mentioned non-Round IRI-object triples, excluding rdf:type | 61 total | 0 total |

The final row counts explicit resource-to-resource statements in model-authored
edits, excluding Round. The first pilot had 66 such IRI-object statements including
rdf:type; the controlled run had zero. All 138 controlled non-Round statements had
literal values: account/order fields, reported issues, pending work and similar
notebook-like state. This does not mean the complete graph had no IRI edges: the
seed and Host supplied them. Counts are statement mentions, not net new triples;
a set can repeat an existing value, and a patch can mention removals.

Parsed every saved graph submission in both cohorts, including the two-part patch,
using the prefix bindings from its actual saved request context. The aggregate
[inspection data](graph-output-inspection.json) retains counts without dialogues.
No responses were omitted from these counts. Token means still mix different action
paths and success outcomes, so they are descriptive, not a Reflect ablation.

The observed lower connection count is consistent with removing the explicit
connected-resource guidance and reducing the seed. Removing Reflect could also
have contributed, but those causes were not varied independently. Changing the
protocol option alone cannot be credited with this result.

## Next experiment shape

One fixed user request followed by many tool/model steps and one final deliverable
would remove customer-simulator variation. It is one user interaction, not one model
response. Use the same starting workspace, permissions and tools for all packages.
Prefer deterministic executable checks and hidden behavioral tests over asking a
simulated customer model to judge its own satisfaction. If a model judge is needed
for a qualitative outcome, freeze its rubric, blind condition labels and report
that extra source of variation separately.

A multi-module code task with interacting requirements and regression tests is one
concrete candidate. Ensure it is long enough to require continuity, without building
in an artificial advantage for graphs. Report correctness, constraints preserved,
actions, protocol errors and token use. The fixed opening and tool backend can be
deterministic even though the assistant is stochastic; repeated trials estimate
that remaining assistant variation.

Keep the editable process visible as a treatment: this controlled graph retained
mostly flat state, so the present results do not test a richly linked continuation's
benefit. A later connected-guidance ablation should vary that guidance independently
from Reflect, with a corresponding instruction change in the other packages.
