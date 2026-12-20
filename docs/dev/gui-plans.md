# GUI plans

Staged GUI work, agreed decisions, and open questions.
Use [GUI terminology](gui-terminology.md) when discussing interface areas.

## Roadmap

1. **Activity table — complete:** resizing, roomier spacing, and browser preferences.
2. **Instance footer:** move Start/Pause to an anchored footer, keeping instance
   identity and status near the top. Implement as a separate reviewable stage.
3. **Human communication tools:** resolve the behavior questions below, then
   rename `ask_human` and add deliberate outgoing messages.

## Instance footer

Status: planned, not implemented. Anchor Start fresh cycle and Pause at the
bottom of the Instance sidebar, balancing the Conversation composer. Keep the
selected instance and status near the top. The buttons remain visible while
instance controls scroll.

## Human communication tools

Agreed names:

- **`request_message`** replaces `ask_human`: request human input and wait for a
  response, subject to the configured timeout and availability behavior.
- **`send_message`** delivers a message without waiting or ending the cycle. It
  can answer human input or communicate an unsolicited update or observation.

These names and the new sending tool are planned, not implemented.

### Questions to discuss

- Should `send_message` optionally identify the human message it answers?
- What should its acknowledgement mean: accepted by the Host, displayed in the
  interface, or read by a human?
- How should sent messages appear in the terminal and execution records?
- How should ordinary assistant text and explicit sent messages be distinguished
  in the Conversation sidebar?
- How should tool definitions, System graph instructions, starting Process graph,
  and existing instances handle the rename?

Communication does not automatically add content to the Process graph. The model
continues to choose what to retain across fresh cycles.

## Plan: Resizable Activity Table

Status: implemented and verified.

### Outcome

Activity columns have comfortable default spacing and can be resized without
changing event collection or the surrounding application layout. Keep Show live.

### Steps

1. **Set readable defaults.** Start Time at 120 px, Cycle at 70 px, and Event at
   180 px. Details fills the remaining space, with a usable minimum width. Keep
   headers on one line and increase cell padding.
2. **Add column resizing.** Add visible drag handles to header edges, including
   the Details column. Support pointer capture and keyboard resizing. Enforce
   minimum widths so labels and controls remain usable.
3. **Contain overflow.** Let the table grow wider than its available space and
   scroll horizontally inside Activity. Keep the header sticky and the outer
   app free of scrollbars. Preserve expanded event details while resizing.
4. **Remember preferences.** Store chosen widths in browser storage, separate
   from instance configuration and model context. Preserve widths as live rows
   arrive, when switching views, and after reloading. Fall back safely if storage
   is unavailable or saved values are invalid.
5. **Verify behavior.** Check mouse and keyboard resizing, minimum widths,
   narrow workspaces, expanded multiline details, live updates, saved events,
   and browser reloads. Confirm event collection and Show live still work.
   Run the relevant regression tests and package checks.
6. **Document and commit.** Update GUI terminology and reference guidance as
   needed. Keep verification observations in MAINTENANCE.md. Commit reviewed
   changes and push; retain the unpublished 0.3.0 version for this refinement.
