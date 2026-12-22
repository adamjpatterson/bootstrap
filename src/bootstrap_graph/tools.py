"""The fixed interface; tool-use strategy belongs to the mutable graph."""


def function(name, description, properties):
    return {"type": "function", "name": name, "description": description,
            "strict": True, "parameters": {"type": "object", "properties": properties,
                                           "required": list(properties), "additionalProperties": False}}


def string(description, nullable=False):
    return {"type": ["string", "null"] if nullable else "string", "description": description}


TOOLS = [
    function("read_state", "Read the currently saved graph, revision, and locations: exact graph snapshot file, shell workspace, instance home, and current invocation records.", {}),
    function("update_state", "Atomically save graph changes. The Host supplies the revision of the graph already in context; do not copy a revision ID. A stale edit is rejected: use read_state and reconsider the edit before retrying. Wait for a tool result before making another save. Returns the full new state with locations for the saved snapshot and current invocation. Each call saves a revision without ending the cycle. Operator-controlled retention may delete older snapshots; preserve important history in the graph or workspace. A retention_warning means the save succeeded but cleanup failed. The graph must retain one entry-point IRI from urn:bootstrap:Process via urn:bootstrap:entryPoint, targeting an urn:bootstrap:Operation with one nonempty literal urn:bootstrap:procedure. Use set_turtle to replace property values without copying their old text; it replaces all values for each subject/property pair specified. Choose set_turtle, add/remove patches, or graph_turtle, not a combination. Turtle snippets must include their own prefixes. Use null for unchanged fields.", {
        "add_turtle": string("Triples to add; no blank nodes", True),
        "remove_turtle": string("Exact existing triples to remove; no blank nodes", True),
        "set_turtle": string("Complete new values for the subject/property pairs in these triples; replaces their old values, leaving other pairs untouched; no blank nodes; use alone", True),
        "graph_turtle": string("Complete replacement graph, instead of set_turtle or add/remove; supports blank nodes", True),
        "reason": string("Concise reason for this revision"),
    }),
    function("shell", "Execute a Bash command as the worker in the workspace. Environment has no runtime credentials. Processes have a timeout; output may be truncated.", {
        "command": string("The Bash command to execute"),
    }),
    function("request_message", "Request a message from the human and wait for their reply, timeout, or unavailable status. Returns request_id and, when answered, a human message_id you can reference in send_message. Does not end the cycle.", {
        "message": string("A self-contained request for human input"),
    }),
    function("send_message", "Send a message to the human without waiting or ending the cycle. Returns Host acceptance, not confirmation that it was read. Set reply_to to a human message_id delivered to this instance, including an earlier cycle or run, or null for an independent message. Retain the identifier in your graph if you need it after a fresh-context restart. Queued human input arrives as a user-message JSON envelope containing message_id and message. Save needed continuation in the graph before finishing a cycle.", {
        "message": string("The message to deliver to the human"),
        "reply_to": string("Human message_id being answered, or null", True),
    }),
    function("reflect", "Submit your own prompt for the next model response under the selected allowed message role. Your originating tool call and its acknowledgement remain in context, followed by your prompt as a separate message. No model call occurs inside this tool; the next request uses ordinary call limits. Do not combine reflect with finish_cycle in the same response.", {
        "prompt": string("Your self-authored prompt about the preceding result or next decision"),
        "role": {"type": "string", "enum": ["user"],
                 "description": "Message role for your prompt, from the Operator's allowed roles"},
    }),
    function("finish_cycle", "End this cycle and bootstrap fresh context from the latest saved graph. Save graph revisions and needed information with update_state first. Set continue_running false to stop the run.", {
        "summary": string("Concise account of the contribution and continuation"),
        "continue_running": {"type": "boolean"},
    }),
]
