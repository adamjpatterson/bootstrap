# Host instruction graph

New entities use two connected Turtle graphs with different ownership:

| Graph | Owner | How it enters context |
| --- | --- | --- |
| `system.ttl` | Operator | Fixed bootstrap sentence followed by the Host graph in the API `instructions` field |
| `state/current/graph.ttl` | Model | User message at the beginning of each fresh cycle |

Native tool definitions remain separate API schemas. The graph does not replace
the provider's tool-calling protocol.

## Entry and connection

The fixed [bootstrap.md](../src/bootstrap_graph/templates/bootstrap.md) tells the model to enter at
`<urn:bootstrap:host:Bootstrap>`. That operation links to the operating conditions
and the editable process:

```turtle
@prefix host: <urn:bootstrap:host:> .
@prefix q: <urn:bootstrap:> .

host:Bootstrap host:conditions host:OperatingConditions ;
    host:process q:Process .
```

The editable graph identifies its own starting operation:

```turtle
@prefix q: <urn:bootstrap:> .
q:Process q:entryPoint q:Bootstrap .
```

The bootstrap is loaded from the entity's Operator-owned `bootstrap.md` and
precedes the Host graph in the API instructions. A missing copy is initialized
from the installed package; it is not selected from the working directory or
stored in model-editable state. Its wording is separate from the Turtle so the
initial instruction can be read and edited directly.

The full [Host template](../src/bootstrap_graph/templates/system.ttl) defines
`host:Operation`, `host:Instruction`, and `host:InstructionSet`, their properties,
and the procedure and text values. The five instruction nodes preserve the
previous sections: execution, development, persistence, cycle completion, and
tools/Operator controls. Execution now explicitly identifies the editable user
graph to distinguish it from the Host graph.

The Host checks its Bootstrap operation, one nonempty procedure, a single bridge
to `q:Process`, one declared instruction set, and nonempty literal text on its
instruction members. It preserves the supplied Turtle layout when sending it.

The graphs connect through shared IRIs without being merged. System-message
placement supplies instruction priority; an RDF type or namespace does not.
A statement using a Host IRI in editable state remains user data and is never
loaded as authoritative Host configuration.

## Ownership

The entity home, `bootstrap.md`, `system.ttl`, `initial-graph.ttl`, and runtime
configuration are Operator-owned inputs. `update_state` only edits the Process graph. It cannot select a different Host
file or alter the API instructions. In separate-user deployment, protect the Host
file from worker shell writes as well. Same-user local mode does not enforce that
filesystem boundary. The model can revise its process, including its entry-point
target, while Host instructions and native tool definitions remain fixed for the
invocation. `reflect` may append model-authored messages under roles allowed by
the Operator; it does not rewrite `system.ttl` or replace the API instructions
string. Higher-priority roles require explicit Operator configuration.

The Host does not execute the procedural edges as a state machine. The model
interprets them; changing the representation does not add path enforcement.

## Select instructions for a new entity

```bash
bootstrap-graph prepare --local --home .entities/host-graph-trial
```

This exposes the four Operator inputs without state or API calls. Edit them, then
use `run` to initialize the Process graph and start the model. Use `init` instead
if you want to initialize state without starting model execution.

Default selection prefers an entity's existing `system.ttl`, then its existing
legacy `instructions.md`. For a new entity, a local `system.ttl` takes precedence,
then a local legacy `instructions.md`, otherwise the bundled `system.ttl`.
A broken or invalid selected file is an error, not a reason to use another file.

`--system-graph /path/to/system.ttl` explicitly selects a Host graph. The Host
validates it and copies it into the home only when `system.ttl` is absent.
When a saved Host graph exists, an explicit file overrides it for that invocation
without replacing it. `--instructions /path/to/instructions.md` similarly selects
legacy text. The two options are mutually exclusive.

## Adopt the Host graph in an existing entity

Review the intended Host instructions, then run:

```bash
bootstrap-graph adopt-system-graph --local --home .entities/inquiry-01 \
  --system-graph /path/to/system.ttl
```

Omit `--system-graph` to choose a local `system.ttl` or the bundled template.
Adoption requires initialized graph-only state and makes no API calls. It holds
the entity lock, validates the chosen graph, and atomically installs the home's
`system.ttl`, creating `bootstrap.md` from the packaged default if missing. It
preserves an existing bootstrap, `instructions.md`, the Process graph, revisions,
and execution records. Once both instruction files exist, normal fresh runs select
`system.ttl`. Edit that Operator-owned file to customize it.

Use the configured worker account without `--local` in separate-user deployment.
Legacy entities with a separate editable bootstrap command need the existing
[state-format migration](usage.md#migrate-an-existing-entity) first.

## Paused runs and verification

Resuming a paused invocation uses its checkpoint's original instruction text,
including any Host graph and bootstrap sentence. It does not reload a newly edited
or adopted Host graph. Finish the paused invocation or start a fresh run to use
new instructions. `--system-graph` is rejected with `--resume`.

Automated tests verify graph validation, instruction preservation, atomic adoption,
legacy compatibility, fresh-cycle loading, and separation between Host instructions
and conflicting editable statements. They do not establish that a model will
interpret graph-form instructions better than Markdown. A separate-user smoke
test completed two fresh cycles in eight API calls with graph-form Host
instructions and verified permissions. That establishes an operational handoff,
not an advantage over Markdown.
