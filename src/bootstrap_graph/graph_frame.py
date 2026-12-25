"""Text submission framing. The body is never stripped, unescaped or reparsed."""
from dataclasses import dataclass
import re
BOUNDARY = '---BOOTSTRAP-BODY---'
ADD_BOUNDARY = '---BOOTSTRAP-ADD---'
EDIT_FIELDS = ('graph_turtle', 'set_turtle', 'add_turtle', 'remove_turtle')

@dataclass(frozen=True)
class Frame:
    edits: dict
    body: str

def split_line(text, marker):
    match = re.search('(?m)^' + re.escape(marker) + '(?:\\r?\\n|\\Z)', text)
    if not match:
        raise ValueError(f'Expected a complete {marker} line')
    return (text[:match.start()], text[match.end():])

def parse_frame(text):
    if not isinstance(text, str):
        raise ValueError('Expected a text frame')
    header, sep, remainder = text.partition('\n')
    header = header.removesuffix('\r')
    if not sep or header not in {'Edit: set', 'Edit: add', 'Edit: remove', 'Edit: patch', 'Edit: replace'}:
        raise ValueError('First line must be Edit: set, add, remove, patch or replace; no Markdown fences')
    turtle, body = split_line(remainder, BOUNDARY)
    edits = dict.fromkeys(EDIT_FIELDS)
    mode = header[6:]
    if mode == 'patch':
        remove, add = split_line(turtle, ADD_BOUNDARY)
        if not remove.strip() and (not add.strip()):
            raise ValueError('Empty patch')
        edits.update(remove_turtle=remove, add_turtle=add)
    else:
        if not turtle.strip():
            raise ValueError('The graph section must not be empty')
        field = {'set': 'set_turtle', 'add': 'add_turtle', 'remove': 'remove_turtle', 'replace': 'graph_turtle'}[mode]
        edits[field] = turtle
    return Frame(edits, body)

def response_text(response):
    """Accept one assistant message. Reasoning items are not submission text."""
    output = response.get('output', [])
    if any((item.get('type') not in {'message', 'reasoning'} for item in output)):
        raise ValueError('Expected one text submission, not a native tool call')
    messages = [item for item in output if item.get('type') == 'message']
    if len(messages) != 1 or messages[0].get('role') != 'assistant':
        raise ValueError('Expected one assistant text message')
    content = messages[0].get('content', [])
    if not content or any((part.get('type') != 'output_text' or not isinstance(part.get('text'), str) for part in content)):
        raise ValueError('Expected text, not a refusal or other content type')
    return ''.join((part['text'] for part in content))
