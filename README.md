# Bootstrap

An LLM can revise the process it follows and carry those revisions into a fresh
context. Bootstrap provides a small Python runtime for exploring that idea.

The model receives a graph containing procedures and retained knowledge. It can
use tools to investigate a question, change the graph, and choose what happens
next. When it finishes a cycle, the runtime starts a fresh context from the saved
graph and seed, or stops if the model or operator's limits require it.

In one live run, the model created a task-handoff convention, saved a task for its
next cycle, and used that convention after the conversation had been cleared from
its input. See the [two-cycle example](docs/handoff-example.md).

## How it works

An **entity** is one graph and seed, their saved revisions, and the files and
execution records associated with them. Each entity has its own directory.

A **cycle** is a period of work ending when the model calls `finish_cycle`. It can
include several API requests and tool calls. One terminal command can run several
cycles, subject to your limits.

The runtime repeats this cycle:

```mermaid
flowchart TD
    Load[Load saved seed and graph] --> Model[Model interprets the graph]
    Model --> Tools[Call tools and inspect results]
    Tools --> Model
    Model --> Save[Save graph or seed revisions]
    Save --> Model
    Model --> Finish[finish_cycle]
    Finish -->|Continue: fresh context| Load
    Finish -->|Stop| Stop[End the run]
```

The graph uses [RDF](https://www.w3.org/RDF/) in
[Turtle format](https://www.w3.org/TR/turtle/). Its procedures are instructions the
model interprets; the Python runtime handles API requests and tool execution.

### Starting graph workflow

The initial [graph.ttl](graph.ttl) defines this editable workflow:

```mermaid
%%{init: {"themeVariables": {"fontSize": "20px"}, "flowchart": {"rankSpacing": 45}}}%%
flowchart TD
    Bootstrap["q:Bootstrap"] --> Orient["q:Orient"]
    Orient --> Act
    subgraph Work["Tool use and graph revision"]
        Act["q:Act"] --> Preserve["q:Preserve"]
        Preserve -->|More work| Act
    end
    Preserve -->|Ready to finish| Finish["q:Finish"]
    Finish -.->|New cycle · fresh context| Bootstrap
```

The dashed arrow shows the runtime starting another cycle when continuation is
requested and limits permit. It is not a `q:next` relationship in the graph.

`q:Orient` chooses work. In the **`q:Act`–`q:Preserve` loop**, the model uses
tools to investigate, act, inspect results, and save graph or seed revisions.
This loop can involve several tool calls and API requests within one cycle.

When ready, it proceeds to `q:Finish` and calls `finish_cycle`. The graph's
relationships and procedures are editable by the model.

| Part | Who controls it? | Purpose |
| --- | --- | --- |
| Graph | Model | Procedures, relationships, retained knowledge, and pending work |
| Seed | Model | Entry instruction, initially `Enter at q:Bootstrap.` |
| Fixed instructions and tools | Operator | Explain the execution framework and available actions |
| Runtime configuration | Operator | Model selection, execution identity, and call limits |

The fixed instructions ask the model to develop its graph each cycle. It chooses
what to add, revise, connect, consolidate, or remove, including changes to its own
procedures. The runtime does not require a particular edit or execution path.

Only the saved seed and graph are automatically carried into the next cycle,
alongside the fixed instructions and tools. Work files and logs remain on disk,
but their contents are not automatically included in the next context.

## Try it

Requires Linux, Bash, Python 3.11+, and an OpenAI API key. From this repository:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
mkdir -p .bootstrap
cp runtime.example.toml .bootstrap/runtime.toml
```

Review `.bootstrap/runtime.toml`: choose the model and call limits. Set
`OPENAI_API_KEY` in your terminal environment, then initialize the entity:

```bash
python -m bootstrap init --local
```

Initialization makes no API calls. Start a run when ready:

```bash
python -m bootstrap run --local
```

If the model asks a question, type your answer and press Enter. It may choose to
continue into another cycle or stop. The terminal prints a records directory and
final status so you can inspect what happened.

`--local` executes tools as your current Linux user. Use it for controlled tests;
[separate-user deployment](docs/deployment.md) keeps worker tools apart from
runtime credentials and call controls.

## Where everything lives

The default entity home is `.bootstrap/`. Choose another with `--home`.

```text
.bootstrap/
├── instructions.md          Fixed instructions for this entity
├── runtime.toml             Your model and execution settings
├── state/
│   ├── current/             Link to the active revision
│   │   ├── graph.ttl        Current graph
│   │   ├── bootstrap.txt    Current seed
│   │   └── metadata.json    Revision ID, parent, and reason
│   └── revisions/           Saved graph-and-seed pairs
├── work/                    Default shell workspace
└── records/                 Logs and checkpoints for each invocation
```

The root `graph.ttl`, `bootstrap.txt`, and `instructions.md` are **starting
templates**. Initializing a new home copies their content. Editing a template does
not change an existing entity.

For an existing entity, read `state/current/graph.ttl` to see its current process
and knowledge. The model normally saves changes through `update_state`, which
preserves prior revisions and activates the graph and seed together.

## Read more

- [Using Bootstrap](docs/usage.md): configuration, multiple entities, tools,
  inspecting runs, and resuming a paused cycle.
- [Two-cycle example](docs/handoff-example.md): what the model created and how a
  fresh cycle used it.
- [Research questions](docs/research.md): what continued graph revision might enable.
- [Separate-user deployment](docs/deployment.md): runtime and worker ownership.
- [Development](MAINTENANCE.md): environment, tests, builds, and implementation guidance.

## License

[MIT](LICENSE).
