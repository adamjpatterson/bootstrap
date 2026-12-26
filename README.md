# Bootstrap Graph

An autonomous agentic architecture that represents both **process** and **state** as a mutable graph in the LLM’s context window.

## Table of contents

- [Introduction](#introduction)
- [How it works](#how-it-works)
- [Try it](#try-it)
- [Experiments to try](#experiments-to-try)
- [Where everything lives](#where-everything-lives)
- [Agent-first interfaces](#agent-first-interfaces)
- [Read more](#read-more)
- [Security](#security)
- [Motivation](#motivation)
- [Related work](#related-work)
- [Development](#development)
- [License](#license)

This document is human-curated and written for human readers. Other documents in this repository may be processed more effectively using an agent. Agent-centric development instructions are maintained separately in [.agents/MAINTENANCE.md](.agents/MAINTENANCE.md).

## Introduction

Bootstrap Graph represents both **instructions** and **data** as a connected graph structure in the context window. The graph is represented as [RDF](https://www.w3.org/RDF/) serialized in [Turtle](https://www.w3.org/TR/turtle) format.

The model can revise both the _process_ (instructions) and the state (data) stored in the graph. It submits graph edits to the application and can request actions such as running a command, reading a file, or asking a human a question. The application records the result in the graph for the model’s next cycle.

### The Control Panel GUI

The Control Panel GUI lets you explore an instance’s graph, follow its activity, and exchange messages with the model.

[![Bootstrap Graph control panel showing the instance tree, a selected graph assessment with connected evidence, and the Conversation sidebar.](https://raw.githubusercontent.com/adamjpatterson/bootstrap-graph/main/docs/images/control-panel-graph-assessment.png)](https://raw.githubusercontent.com/adamjpatterson/bootstrap-graph/main/docs/images/control-panel-graph-assessment.png)

### Concepts

<a id="concept-operator"></a>

**[Operator](https://en.wikipedia.org/wiki/Deus_ex_machina)**: _usually_ the [human](https://en.wikipedia.org/wiki/Human) running the application.

<a id="concept-host"></a>

**[Host](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/graph_runtime.py)**: the executor that loads the graph into the model's context window and carries out its selected actions.

<a id="concept-system-graph"></a>

**[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)**: operating instructions defined by the **Operator**, represented as a graph and supplied as part of the model’s **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)**.

<a id="concept-bootstrap-instructions"></a>

**[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/bootstrap.md)**: the initial prompt directing the model to enter the **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)** at `host:Bootstrap`.

<a id="concept-system-instructions"></a>

**[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#system-and-process-instructions)**: **Operator-controlled** instructions supplied through the API’s `instructions` field, comprising the **Bootstrap instructions**, the fixed [exchange contract](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/exchange.md), and the **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)**.

<a id="concept-process-graph"></a>

**[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**: a model-editable graph containing its procedures, knowledge, goals, and retained state.

<a id="concept-process-instructions"></a>

**[Process instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#process-instructions)**: model-editable procedures encoded in the **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)** that guide its workflow.

**[Instance](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#instance-files)**: one **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**, its saved revisions, **System instructions**, and associated files and execution records. Each instance has its own directory.

**[Cycle](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#host-execution-cycle)**: one period of work starting with the saved **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)** in fresh context. The model submits graph edits and, optionally, one action. The **Host** saves the graph, carries out the action, and records its result before another cycle begins.

## How it works

The graph contains nodes that define operations and nodes that store state. Guided by the **[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-bootstrap-instructions)**, the model enters the **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)** at `host:Bootstrap`, which leads to the **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)’s** entry point, initially `q:Orient`.

### Graph exchange protocol

The **[Graph Exchange Protocol](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#graph-exchange)** is how the model submits graph edits and requests actions from the **Host**. Each submission has a Turtle section and a literal body, separated by `---BOOTSTRAP-BODY---`. The Turtle describes the edits and, when needed, one action and its result destination. The body carries the command or message without additional Turtle or JSON escaping.

Each cycle works like this:

<a href="https://raw.githubusercontent.com/adamjpatterson/bootstrap-graph/main/docs/images/submission-example-640x520.svg"><img src="https://raw.githubusercontent.com/adamjpatterson/bootstrap-graph/main/docs/images/submission-example-640x520.svg" alt="Example submission: graph edits request a shell action, followed by a boundary and the literal command ls -la; the result is saved at q:DirectoryListing" align="right" width="320" height="260"></a>

1. The **Host** supplies the complete saved **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)** as a user-role message, alongside the fixed **System instructions**.
2. The model interprets the graph’s procedures and submits graph edits. The submission can also describe one action and name the resource where its result should be stored.
3. The **Host** saves the edits, carries out the action if one was requested, and records the actual result at that resource.
4. If the model requests continuation and limits permit, the **Host** starts another cycle with the updated graph in fresh context.

The example lists the worker’s current directory and names `q:DirectoryListing` as the result resource. A [copyable version](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#graph-exchange) is in the reference.

The preceding conversation is left out of the new context. Knowledge, procedures, action results, and other information saved in the graph remain available. Each submission can include several related graph edits and at most one action.

### Process instructions

<img src="https://raw.githubusercontent.com/adamjpatterson/bootstrap-graph/main/docs/images/workflow-graph-process-760x900.svg" alt="Initial editable process and the Host’s fresh-context restart" align="right" width="380" height="450">

The model’s **[Process instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-process-instructions)** are encoded in the editable **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**. The initial procedures offer a starting framework for choosing work, assessing results, and retaining what matters. The model can revise those procedures and their relationships as its work develops.

You can set the initial goal using the GUI Configuration panel or the `init --purpose` CLI argument. Either method sets the goal on the `q:Purpose` node in the **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**. The model may revise its goal.

`q:Orient` follows the purpose, pending work, and connected evidence. When a result needs assessment, it directs the model to `q:Reflect` before choosing another action.

`q:Reflect` asks the model what the result supports or contradicts, and whether it should change a decision, pending action, or procedure. The model can record that assessment as nodes and relationships connected to the evidence. The optional `reflect` directive lets the model save an open-ended prompt for its next fresh context. The graph identifies it as model-authored and pending; Activity records the handoff without a native tool call.

`q:Act` describes one action and names its result resource. `q:Preserve` organizes the findings, qualifications, relationships, and next step to carry forward, then submits the edits. A command or human message goes in a separate text body, without Turtle or JSON escaping. The [exchange reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#graph-exchange) describes this format.

After executing an action, the **Host** saves its actual result at the chosen resource and connects it through `x:Round x:latestResult`. The next cycle can assess that result and decide how to continue.

When the work is complete, `q:Finish` submits a stop directive. A wait directive ends the run awaiting later input. To ask a question and wait for an answer during a run, the model can select `request_message`; `send_message` sends without waiting. The dashed arrow represents a **Host** restart, not a relationship in the graph.

**NB** The workflow is a sequence of instructions represented in the graph; these instructions are not enforced by the **Host**. The model's actions will depend on its interpretation of each operation.

### What the model can change

| Part                                                                                                                                 | Who controls it? | Purpose                                                                        |
| ------------------------------------------------------------------------------------------------------------------------------------ | ---------------- | ------------------------------------------------------------------------------ |
| **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**             | Model            | Procedures, relationships, retained knowledge, and pending work                |
| **[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/bootstrap.md)** | **Operator**     | Direct the model to enter the **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)** at `host:Bootstrap`             |
| **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)**             | **Operator**     | Define operating conditions and connect to the **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**’s entry point |
| [Exchange contract](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#graph-exchange)                              | **Operator**     | Specify the submission format and available actions                                  |
| [Configuration](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/runtime.example.toml)      | **Operator**     | Model selection, execution identity, and call limits                           |

**These controls depend on deployment security**. The **Host**’s files, configuration,
and credentials must be protected from changes made through the model’s tools.
Local mode (i.e., the `--local` argument) does not provide that isolation.

### System instructions

<img src="https://raw.githubusercontent.com/adamjpatterson/bootstrap-graph/main/docs/images/system-graph-exchange-560x610.svg" alt="Bootstrap instructions and System graph lead to the editable Process graph’s entry point" align="right" width="280" height="305">

The **[System instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-system-instructions)** comprise the **[Bootstrap instructions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/bootstrap.md)**, the fixed [exchange contract](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/exchange.md), and the **[Operator](https://github.com/adamjpatterson/bootstrap-graph/blob/main/README.md#concept-operator)**-controlled **[System graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/system.ttl)**. They explain how to enter the **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)**, submit edits, request actions, preserve information, and complete cycles. They encourage the model to develop its graph as the inquiry progresses. It chooses what to add, revise, connect, consolidate, or remove, including changes to its own procedures.

<br clear="right">

## Try it

Read the [Security](#security) section and understand the risks of running the application prior to proceeding.

For the container workflow, see [Container deployment](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/deployment.md#containers).

### Requirements

- Linux
- Python 3.11+
- an API key for OpenAI or a service with a compatible Responses API

### Install Bootstrap Graph

You can install Bootstrap Graph into your preferred Python environment, such as conda or venv:

```bash
python -m pip install bootstrap-graph
```

Activate that environment and open a terminal in the directory where you want to
work.

### Set your API key

For OpenAI, enter the following in the terminal where you will start the application,
replacing `your-api-key` with your key:

```bash
export OPENAI_API_KEY="your-api-key"
```

In Bash, `export` makes the variable available to applications started from that
terminal. Set it before launching Bootstrap Graph; if the server is already
running, restart it so it receives the key. This setting lasts for the current
shell session.

The [API endpoint reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#api-endpoint)
explains how to configure another Responses API service, including OpenRouter,
and choose its API-key environment variable.

### Create a directory for storing graph instances

From your working directory, create a folder for your instances:

```bash
mkdir -p .instances
```

### Open the control panel

```bash
bootstrap-graph --serve --open --browse-root .instances
```

The command starts the server, opens your browser, and prints the panel’s address
in the terminal. The `--browse-root` argument starts the directory tree at
`.instances`, where you can create and open instances.

The interface has three columns: instances on the left, the
graph and other views in the center, and Conversation on the right.

### Create an instance

In the left sidebar, expand folders and select the directory where you want to
keep your instance. You can use **Choose root** to browse somewhere else.
Choose **New instance** and enter a directory name. The application creates that
directory and opens **Configuration** for you to review.

Choose your model, check the API-key environment-variable name, and review the
call and cycle limits. The form asks for the variable’s name, not the key itself.
You can enter a **Starting purpose** to give the model an initial question or task.
If you leave it blank, the default purpose asks the model to investigate how its
graph can support continued inquiry.

When you are ready, choose **Initialize instance**. This saves your settings and
creates the starting input files without calling the model.

To open an existing instance, select its folder and choose **Open instance**, or
use the **Recent instances** list. Selecting a folder alone does not switch the
active instance.

### Start and observe

Choose **Start** at the bottom of the **Instance sidebar**. The model begins working
from the instance’s **[Process graph](https://github.com/adamjpatterson/bootstrap-graph/blob/main/src/bootstrap_graph/templates/graph.ttl)** and can save changes to its knowledge and procedures.

- **Graph** lets you explore the current graph and refreshes when a revision is
  saved. You can select nodes, inspect their relationships, and use the legend to
  hide or show node types.
- **Conversation** shows messages and questions from the model. You can answer a
  question or queue information for its next request. You can also queue a message
  before pressing **Start**.
- **Activity** shows model requests, tool calls, and saved revisions as they happen.
  You can expand a row to inspect its details or select an earlier run to review it.

Queued messages and answers enter the graph as input or action results. The model
can connect them to its work, summarize them, or remove them as it develops the graph.

### Pause or continue

**Pause** lets an in-flight API request or action finish and saves its outcome
before pausing. When **Resume** is available, it continues from the saved checkpoint.
**Start** begins fresh from the current graph. Buttons are
disabled when their actions are unavailable.

Call limits and API errors can also pause a run. You can review its status in
**Activity** before deciding whether to resume or start fresh. The
[pause and resume reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#completed-and-paused-cycles)
explains the checks and settings involved.

Closing the browser tab does not stop a run. To shut down the application, return
to its terminal and press Ctrl+C; the **Host** waits for the current request and action
to finish.

The [control panel reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#control-panel)
provides more detail about the interface and server options. If you prefer the
terminal or want to automate runs, the [command reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#commands)
covers initialization, configuration, execution, and resuming through the CLI.

## Experiments to try

Once you are familiar with the control panel, you can try the following prompts
in **Conversation**. Queue a prompt and choose **Start** when the instance is idle.
For easier comparison, use separate instances or copies made while the instance
is stopped. Inspect the graph before and after each experiment, and use
**Activity** to see what the model actually did.

### Reorganize the graph

```text
Review your graph and reorganize it to better support your current inquiry.
Revise relationships or procedures where useful, then explain what changed
and why.
```

Look for changes to the connections and procedures, as well as the model's
explanation of how it expects those changes to help.

### Prune selectively

```text
Review your graph for material that is redundant, obsolete, or no longer useful.
Prune selectively while preserving what you need to continue, then explain what
you retained and discarded.
```

Compare what remains with the earlier graph. Does it still contain the evidence,
qualifications, and pending work needed to continue the inquiry?

### Work across multiple cycles

```text
Choose an inquiry to work on across several cycles. Request continuation while
useful work remains. Continue until you can report a result or explain what
prevents further progress.
```

For example, ask the model to investigate a small codebase: inspect its structure,
identify a behavior to check, run a check, and use the result to decide what to
investigate next. Watch how findings in the graph connect to later actions as the
work moves across cycles. The configured call and cycle limits still apply.

## Where everything lives

Each instance lives in the directory you choose. **Initialize instance** creates
the four input files; the state, workspace, and execution records are created
when the instance runs. For example:

```text
inquiry-01/
├── bootstrap.md             Operator-editable Bootstrap instructions
├── system.ttl               Operator-editable System graph
├── initial-graph.ttl        Starting Process graph; used only to create state
├── runtime.toml             Your model and execution settings
├── state/
│   ├── current/             Link to the active revision
│   │   ├── graph.ttl        Current graph
│   │   └── metadata.json    Revision ID, parent, and reason
│   └── revisions/           Saved graph revisions
├── .graph-exchange/         Host bookkeeping for recovering interrupted actions
├── work/                    Default shell workspace
└── records/                 Logs and checkpoints for each invocation
```

By default, the application keeps all saved graph revisions and execution records.
You can limit how many it keeps through the retention settings in Configuration.
The [retention reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#revision-retention)
explains how those limits work.

## Agent-first interfaces

Bootstrap Graph is designed for agents as well as human users. An agent can
control the application through the same [Host API](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/api.md)
used by the GUI, without opening a browser. The [CLI reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#commands)
covers unattended runs, and the [inspection commands](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md#inspect-invocation-records)
provide structured results for reviewing runs and tracing actions to their outcomes.

## Read more

The following documents are agent-authored and maintained. Their level of preparation for human readers varies.

- [Operator reference](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/reference.md): commands, arguments, configuration, graph actions, and execution behavior.
- [Host API](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/api.md): HTTP control, messages, and live activity for other applications and agents.
- [Research questions](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/research.md): what continued graph revision might enable.
- [Deployment](https://github.com/adamjpatterson/bootstrap-graph/blob/main/docs/deployment.md): container setup, separate-user installation, ownership, and permission checks.

## Security

Bootstrap Graph is an experimental agentic architecture that allows a model to execute
arbitrary shell commands under the configured worker account. These commands are
not sanitized or restricted to an allowlist. It also allows the model to revise the procedures guiding its work.

**It is not a hardened server app.**

Use established deployment tools to provide isolation, authentication, and network protection as needed. Run it in a container without privileged host access or in an isolated virtual machine, exposing only the files and network access needed for the task. Protect the Host configuration from changes through the model’s tools.

## Motivation

The motivation for this work is varied. Multiple lines of inquiry are posed in the agent-maintained [research](docs/research.md) document. Context represented as a graph may address some of the challenges associated with long-horizon agentic tasks. It may also influence the model's reasoning ability.

However, the overall theme of this work is the study of agentic behavior. It turns attention away from the weights and toward the structure of the context window itself. Often when an LLM exhibits interesting behavior, the accompanying context can be difficult to reason about. By organizing instructions and state as a graph, we may be able to study how contextual relationships and self-reference influence that behavior.

## Related work

Bootstrap Graph was inspired in part by Google Research’s [SKILL.state: Scalable Long-Horizon Agent Skills](https://research.google/pubs/skillstate-scalable-long-horizon-agent-skills/).

## Development

This is an agent-managed project. Development instructions in
[.agents/MAINTENANCE.md](https://github.com/adamjpatterson/bootstrap-graph/blob/main/.agents/MAINTENANCE.md) are to be read by agents and are not intended for human consumption.

## License

[MIT](https://github.com/adamjpatterson/bootstrap-graph/blob/main/LICENSE).
