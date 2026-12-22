"""Default human-input policy for direct, non-interactive Host execution.

The control panel supplies its own callback for browser and HTTP clients.
"""


def ask_human(question, timeout=0, *, stdin=None, stdout=None):
    """Return immediately without reading or writing terminal streams.

    Stream arguments remain accepted for callers using the former reader API.
    """
    return {"status": "unavailable", "answer": None}
