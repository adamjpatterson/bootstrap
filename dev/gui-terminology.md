# GUI terminology

Use these names when discussing the control panel's layout and behavior.

## Main layout

| Name | Location and contents |
| --- | --- |
| **Instance sidebar** | Left column containing the application title, instance controls, and run controls |
| **Main workspace** | Center column containing the Graph, Configuration, and Activity views |
| **Conversation sidebar** | Right column spanning the app height, independent of workspace tabs |
| **Column dividers** | Draggable separators that resize the three columns; keyboard arrows also adjust them |
| **View tabs** | Graph, Configuration, and Activity buttons at the top of the main workspace |
| **Notification banner** | Notices and errors below the view tabs |

The outer application fits the viewport. Scrolling belongs to individual areas,
not the page as a whole. Both sidebars can collapse to narrow rails. On narrow
windows, an expanded sidebar overlays the workspace rather than squeezing it.

## Instance sidebar

| Name | Contents |
| --- | --- |
| **Application title** | “Bootstrap Graph” and “Control panel” at the top of the sidebar |
| **Instance summary** | Selected instance name, path, and status near the top |
| **Instance footer** | Anchored area at the bottom containing the run controls |
| **Run controls** | Start, Pause, and Resume buttons with explanatory tooltips; Resume targets the latest run |
| **Instance selector** | Recent instance paths stored in the browser |
| **Directory tree** | Lazy folder navigation; highlighted folder is independent of the active instance |
| **Tree controls** | Choose root and Refresh; Open instance and New instance act on the selected folder |

There is no separate app-wide Header or center Run bar in this layout. The
selected instance name also appears in the workspace and Conversation sidebar.

## Main workspace

| Name | Contents |
| --- | --- |
| **Graph panel** | Embedded **Graph explorer**, filling the available workspace |
| **Configuration panel** | Reviewed setup, input inventory, starting purpose, form/TOML editor, and Initialize/Save/Reload controls |
| **Activity panel** | Viewing heading, Run selector, left-aligned run status, and event table |
| **Activity column handles** | Resizable right edges of the Time, Cycle, Event, and Details headers |

### Configuration

- **Input inventory:** existing, missing, or unusable starting files.
- **Starting purpose:** initialization-only goal for a new starting graph.
- **Configuration form:** labeled settings, with less-used controls under Advanced.
- **TOML editor:** alternate view of the same unsaved configuration draft.
- **Configuration actions:** Initialize instance for missing inputs; Save configuration
  for explicit edits to existing configuration; Reload to review files again.

### Graph explorer

| Name | Contents |
| --- | --- |
| **Explorer header** | Top row with title/counts/revision at left and toolbar at right; separate full-width type legend below |
| **Explorer toolbar** | Show/Hide details, Refresh, navigation, zoom, view selection, and SVG export |
| **Explorer details pane** | Collapsible search, display settings, and selected-node facts on the explorer's left side |
| **Graph canvas** | Interactive nodes and relationships to the right of the details pane |
| **Explorer divider** | Resizes the details pane within the explorer |

The Explorer details pane belongs to the center workspace, not to the Instance
sidebar. Its controls and scrolling are separate from the app's column controls.

## Conversation sidebar

| Name | Contents |
| --- | --- |
| **Conversation heading** | Conversation title, selected instance, collapse control, and waiting-question indicator |
| **Message history** | Independently scrolling model and human messages |
| **Request context** | Waiting request shown above the composer when the model calls `request_message` |
| **Message composer** | Shared input field, anchored at the bottom; Send reply for a pending request, Queue message otherwise |

Conversation is not a workspace tab. Its waiting-question indicator remains
visible on the collapsed rail so a question does not disappear when it is hidden.

### Instance directory picker

**Choose root** opens the Host-side directory picker, with an editable path,
breadcrumbs, parent button, and folder list. The sidebar tree highlights a folder
without changing the active instance. **Open instance** explicitly opens that
folder; **New instance** asks for a name beneath it and then opens Configuration.
Recent instances remain browser-owned shortcuts. Startup may have no selected instance.
