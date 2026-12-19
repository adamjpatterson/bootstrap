# Bootstrap

## Introduction

Bootstrap represents both **instructions** and **data** as a connected graph structure in the context window. The application provides the LLM with tools that it can use to mutate this structure. The LLM may mutate both the _process_ and the state stored in the graph on each cycle.

### Application Components

The application consists of 3 primary components:

| Term      | Role                                                                                                                                                       |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Graph** | A mutable [RDF](https://www.w3.org/RDF/) graph serialized in [Turtle format](https://www.w3.org/TR/turtle/) that contains the LLM's instructions and state |
| **LLM**   | The interpreter that traces the instructions in the graph and calls tools processed by the Host                                                            |
| **Host**  | Loads the graph into the LLM, calls the model, manages cycles, runs tool calls, and enforces limits                                                        |

### Concepts

The Bootstrap application defines concepts that help understand how it works:

An **entity** consists of one graph, its bootstrap command, their saved revisions,
and the files and execution records associated with it. Each entity has its own directory.

A **cycle** is a period of work ending when the model calls `finish_cycle`. It can include several API requests and tool calls.

## How it works

The Graph is loaded into the LLM's context window by the Host. The Graph contains both nodes that dictate Operations and nodes that store State. The Graph contains a tool use loop (Act <-> Preserve) where the LLM may call tools and use their results to update state and mutate the graph.

The LLM can use its tools to explore a line of inquiry and mutate both the instructions and state in the graph, which permits the LLM to change its trajectory on the next cycle. When it finishes a cycle, the Host starts fresh context from the saved graph and bootstrap command if the model requests continuation and limits permit. The preceding conversation and tool results are left out of the new context. Otherwise, the run stops.

### The initial graph workflow

<img src="docs/diagrams/workflow-360x420.svg" alt="Initial graph workflow" align="right" width="360" height="420">

The diagram shows the initial workflow before the LLM modifies it.

At the beginning of each cycle, the Host supplies the [system instructions](instructions.md), tool definitions, saved [bootstrap command](bootstrap.md), and the [graph](graph.ttl). The initial bootstrap command instructs the LLM to enter the graph at `q:Bootstrap`; the model can revise that command and its entry point.

`q:Orient` chooses work using the state in `q:Continuation` and `q:Purpose`.
In the **`q:Act`–`q:Preserve` loop**, the model uses tools to investigate, act,
inspect results, and save graph or bootstrap command revisions. This loop can
involve several tool calls and API requests within one cycle. The graph's
relationships and procedures are editable by the model.

When ready, it proceeds to `q:Finish` and calls `finish_cycle`.

<br clear="right">

### The execution cycle

This diagram shows the steps in a typical execution cycle.

![Execution cycle](docs/diagrams/runtime-780x710.svg)

The dashed arrow shows the Host starting a new cycle when continuation is
requested and limits permit. It is not a relationship in the graph.

| Part                                             | Who controls it? | Purpose                                                         |
| ------------------------------------------------ | ---------------- | --------------------------------------------------------------- |
| [Graph](graph.ttl)                               | Model            | Procedures, relationships, retained knowledge, and pending work |
| [Bootstrap command](bootstrap.md)                | Model            | Entry instruction, initially `Enter at q:Bootstrap.`            |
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
- [Separate-user deployment](docs/deployment.md): runtime and worker ownership.
- [Development](MAINTENANCE.md): environment, tests, builds, and implementation guidance.

## License

[MIT](LICENSE).
