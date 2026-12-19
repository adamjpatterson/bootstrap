# Bootstrap

Represent process and state as a mutable graph in an LLM’s context window.

## Introduction

Bootstrap represents both **instructions** and **data** as a connected graph structure in the context window. The application provides the LLM with tools that it can use to mutate this structure. The LLM may mutate both the _process_ and the state stored in the graph on each cycle.

### Application Components

- **Graph:** A mutable [RDF](https://www.w3.org/RDF/) graph in [Turtle format](https://www.w3.org/TR/turtle/) containing instructions and state.
- **LLM:** Interprets the graph’s instructions and calls tools.
- **Host:** Supplies context, executes tool calls, manages cycles, and enforces limits.

### Concepts

An **entity** consists of one graph, its bootstrap command, saved revisions, and the files and execution records associated with it. Each entity has its own directory.

A **cycle** starts when the Host supplies fresh context containing the system instructions, tool definitions, bootstrap command, and graph. It ends when the model calls `finish_cycle` and can include several API requests and tool calls.

## How it works

The Graph contains nodes that dictate operations and nodes that store state. The initial set-up instructs the LLM to enter the graph at `q:Bootstrap`, where it follows the graph’s procedures and relationships. The initial graph contains a tool-use loop (`q:Act` ↔ `q:Preserve`) where the LLM may call tools and use the results to update state and mutate operations in the graph.

Changes to the graph allow the LLM to shape its next cycle. The Host starts each new cycle with fresh context containing the saved [graph](graph.ttl) and bootstrap [command](bootstrap.md), alongside fixed system [instructions](instructions.md) and tool [definitions](docs/tools.md). The preceding conversation and tool results are omitted.

### The initial graph workflow

<img src="docs/diagrams/workflow-360x420.svg" alt="Initial graph workflow" align="right" width="360" height="420">

The diagram shows the initial workflow before the LLM modifies it.

At the beginning of each cycle, the Host supplies the [system instructions](instructions.md), tool definitions, saved [bootstrap command](bootstrap.md), and the [graph](graph.ttl). The initial bootstrap command instructs the LLM to enter the graph at `q:Bootstrap`; the model can revise that command and its entry point.

`q:Orient` chooses work using the state in `q:Continuation` and `q:Purpose`.
In the **`q:Act`–`q:Preserve` loop**, the model uses tools to investigate, act,
inspect results, and save graph or bootstrap command revisions. This loop can
involve several tool calls and API requests within one cycle. The graph's
relationships and procedures are editable by the model.

When ready, it proceeds to `q:Finish` and calls `finish_cycle`. The dashed arrow
shows the Host starting another cycle when continuation is requested and limits
permit; it is not a relationship in the graph.

### What the model can change

| Part                                             | Who controls it? | Purpose                                                         |
| ------------------------------------------------ | ---------------- | --------------------------------------------------------------- |
| [Graph](graph.ttl)                               | Model            | Procedures, relationships, retained knowledge, and pending work |
| Bootstrap [command](bootstrap.md)                | Model            | Entry instruction, initially `Enter at q:Bootstrap.`            |
| System [instructions](instructions.md) and tools | Operator         | Explain the execution framework and available actions           |
| [Configuration](runtime.example.toml)            | Operator         | Model selection, execution identity, and call limits            |

The fixed instructions ask the model to develop its graph each cycle. It chooses
what to add, revise, connect, consolidate, or remove, including changes to its own
procedures. The Host does not require a particular edit or execution path.

Only the bootstrap command and the saved graph are automatically carried into the next cycle,
alongside the fixed system instructions and tools. Work files and logs remain on disk,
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
Host credentials and call controls.

## Where everything lives

The default entity home is `.bootstrap/`. Choose another with `--home`.

```text
.bootstrap/
├── instructions.md          Fixed instructions for this entity
├── runtime.toml             Your model and execution settings
├── state/
│   ├── current/             Link to the active revision
│   │   ├── graph.ttl        Current graph
│   │   ├── bootstrap.md     Current seed
│   │   └── metadata.json    Revision ID, parent, and reason
│   └── revisions/           Saved graph-and-seed pairs
├── work/                    Default shell workspace
└── records/                 Logs and checkpoints for each invocation
```

The root `graph.ttl`, `bootstrap.md`, and `instructions.md` are **starting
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
- [Separate-user deployment](docs/deployment.md): Host and worker ownership.
- [Development](MAINTENANCE.md): environment, tests, builds, and implementation guidance.

## License

[MIT](LICENSE).
