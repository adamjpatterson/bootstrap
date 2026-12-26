# Next study: how the starting process shapes continuation

Agent-maintained study design. The evidence-reconciliation block is complete;
repair and planning blocks remain unexecuted. See the corrected
[findings](process-factorial/findings.md). This follows the
[retail inspection](tau-pilot/graph-follow-up-inspection.md). No production
instructions or templates change under this plan.

## Question

Does the initial representation of a process influence the model's subsequent
organization and decisions, even when the Host does not enforce its path?

The historical comparison changed process scaffolding, connected-resource guidance,
and Reflect together. It also changed common instructions and customer openings.
Do not treat its lower connection count as an isolated effect of any one factor.
The new study holds those other changes fixed and varies the three factors in a
crossed design. Its purpose is behavior and useful continuation, not path compliance.

“Seeing the process” is a working metaphor for organization affecting what becomes
salient. The observations can test representation-sensitive behavior without
establishing a perceptual experience or a shared text/image mechanism.

## First comparison: eight conditions

| Factor | Low condition | High condition |
| --- | --- | --- |
| A: process packaging | One operation containing the workflow clauses | Five operations connected as a workflow, with those same clauses distributed across them |
| B: connected-resource guidance | Retain useful findings and pending work; vocabulary remains open | Same guidance plus a request to use named resources and meaningful links where useful |
| C: Reflect availability | No special self-prompt directive | Optional graph-resident self-prompt directive and its minimal protocol contract |

Cross the factors: 2 x 2 x 2 gives eight conditions. This separates their individual
associations and interactions. Changing only one factor against one baseline could
miss a scaffold that matters only when connected-resource guidance is present.

Factor A is a process-packaging treatment, not a pure edge-topology treatment.
It changes operation count, instruction partitioning, and edges. Use identical
workflow clauses, each appearing once, in both A conditions. Hold the ontology
reference, role definitions, purpose, prefix bindings and initial facts constant.
Do not compare the entire old rich seed with the new minimal seed and call the
difference “topology.” Do not pad shorter packets with irrelevant text.

The five operation names should include a general Review operation, not a node
that prescribes the special Reflect directive. Keep general review guidance in
all eight conditions. Only factor C varies whether the protocol offers self-
prompting. Do not remove a process node when C is disabled. An available but unused
Reflect option can still affect behavior; it does not test the causal effect of
actually choosing Reflect. That choice is made by the model.

Define B's wording before execution. It may encourage meaningful linked state but
must not require a particular vocabulary, minimum edge count or dummy edits.
More links are a behavior measurement, not a success criterion. Similar guidance
must later be offered to non-graph baselines when comparing complete packages.

## Fixed user request, many actions, one final deliverable

Use three independent tasks with deterministic tools/checkers and no customer model:

1. **Evidence reconciliation:** inspect a small document collection and report which
   release claims are supported, contradicted or unresolved, with source identifiers.
   A protected key checks claim accuracy and citation applicability.
2. **Multi-module repair:** fix a concrete behavior while preserving stated interfaces
   and independent functionality. Hidden executable tests check the repair and
   regressions. Do not use the project's own already rehearsed repair.
3. **Constraint planning:** produce a feasible plan from dependency, resource and
   compatibility constraints. An independent checker verifies feasibility and stated
   objective values, including impossible cases that require an explanation.

These are proposed task shapes, not an existing validated benchmark. Freeze each
actual task, starting workspace, answer key and checker before paid runs. Test
checkers with valid solutions, tempting wrong solutions, and boundary cases.
Keep answer keys and hidden tests out of the model-readable workspace. Avoid
artificial file fragmentation or instructions to make graph-shaped artifacts.

Each task has one identical initial request per comparison. The model may use many
actions and fresh contexts before delivering an answer. Deterministic tools mean
the same call against the same state has the same result; different calls may
produce different trajectories. This removes customer-simulator variation without
pretending that the assistant or its observations are identical across conditions.

## Measurements and competing predictions

Before running, freeze these outcomes:

- Deliverable correctness, constraint violations and unsupported claims, checked
  independently of graph size or the model's own account of success.
- Model-authored domain links: distinct additions, deletions, retained edges and
  repeated statement mentions separately. Exclude seed-only edges, Host-written
  request/result links, Round, reflection metadata and ontology/type declarations.
  Report process-to-domain links and actual procedure revisions separately.
- When a later decision visibly uses an earlier finding, record the supporting
  action/result trail. A present link alone does not prove that it caused a decision.
- Actions, API requests, input/output/reported reasoning tokens, cached input,
  edit sizes, errors, self-prompt selections and elapsed request time. Keep failures
  in totals; explain differing amounts of completed work.

Competing predictions:

- If explicit connected-resource guidance dominates, B changes link creation across
  A and C conditions. This is consistent with ordinary instruction following.
- If the represented scaffold contributes beyond that guidance, A changes behavior
  with B fixed, especially when B is low. Text partitioning remains an explanation.
- If the scaffold helps only with connected guidance, the A-by-B interaction matters.
- If Reflect availability contributes, C changes outcomes or organization with A/B
  fixed. Record whether it was used; do not attribute an availability effect to
  actual self-prompt execution when no run selected it.
- Extra connections can increase cost without helping correctness, or harm it.
  Unchanged, flat, pruned and unfavorable trajectories are valid results.

## Execution order and audit gates

1. Construct the eight packets and their semantic inventory. Confirm identical common
   system instructions, workflow clauses, initial evidence, model parameters, action
   permissions and checker. Account for every varying sentence and seed triple.
2. Freeze the packets and outcome definitions. Run scripted parser/checker tests and
   an eight-condition mechanics pass. Preserve any failures and changes before
   starting the behavioral cohort; do not silently blend pilot variants.
3. Start with three fresh repetitions of each of the eight conditions on each of
   three tasks: 72 behavioral runs. Balance condition order within task/repetition.
   This is exploratory and clustered within three tasks, not a powered broad ranking.
   Stop for broken mechanics or unexpected resource growth, not an arbitrary dollar
   threshold. Report missing coverage and every unsuccessful run.
4. Inspect a full balanced block before expanding. Increase repetitions or difficulty
   when observations justify it; avoid tuning prompts after seeing which cell wins.
5. Run in isolated VPN-connected containers with private raw records and protected
   credentials/checkers. Keep production instances unchanged. Retain exact executed
   packets, controller sources, tool results and final graphs. Publish reviewed
   aggregate evidence and a concise account of negative observations.

## Follow-up needed for a stronger structural claim

If A matters, compare two process graphs with the same five named operations,
identical procedure literals, identical type/property definitions and serialized
node order. Vary only the declared process edges: for example a chain versus an
orientation hub, each with four edges. Audit that both are valid starting offers;
never deliberately make one graph unusable or enforce traversal in the Host.
The edges express different relations, so this tests the contribution of those
relations, not an information-free visual rearrangement.

If behavior tracks edge arrangement while words and node counts remain fixed, that
is stronger evidence for the represented process contributing. It still does not
establish that an arbitrary graph arrangement is superior or that internal model
processing has become a graph interpreter.

Only after this mechanism study should a transcript/JSON/graph task comparison
resume. Carry the useful guidance across packages, preserve their necessary format
differences, and evaluate on fresh task variants. Do not declare the graph superior
because it created the most graph structure.
