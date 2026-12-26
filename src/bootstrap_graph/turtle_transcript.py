"""Append-only Turtle proposals and explicit graph consolidation.

This module parses and prepares source; it never executes commands or writes state.
RDFLib's Turtle parser identifies real comment spans, including those after an IRI
or literal. Only comments in the new model fragment can contain active controls.
"""
from dataclasses import dataclass
import re
import uuid

from rdflib import BNode, URIRef
from rdflib.plugins.parsers.notation3 import RDFSink, SinkParser

from .graph_presentation import OrderedGraph, render

DEFAULT_BASE = 'https://bootstrap.invalid/'
LABEL = r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}'
MARKER = r'[A-Za-z_][A-Za-z0-9_-]{0,95}'
COMMAND = re.compile(rf'# command ({LABEL}) ([a-z_]+) boundary=({MARKER})( final=strip)?(?: reply-to=([a-f0-9]{{32}}))?')
PRUNE = re.compile(rf'# prune boundary=({MARKER})( final=strip)?')
RESERVED = {'command', 'prune', 'consolidate', 'stop', 'wait'}
HOST_ONLY = {'result', 'stdout', 'stderr', 'content', 'text', 'answer', 'metadata', 'receipt', 'rejected', 'bootstrap', 'human', 'commentary'}


@dataclass(frozen=True)
class Comment:
    start: int
    end: int
    text: str


class _CommentParser(SinkParser):
    """Small adapter over RDFLib 7.x; grammar and string handling stay in RDFLib."""

    def __init__(self, graph, base):
        super().__init__(RDFSink(graph), baseURI=base, turtle=True)
        self.comments = {}

    def skipSpace(self, text, index):
        end = super().skipSpace(text, index)
        stop = len(text) if end < 0 else end
        # skipSpace has already established this span is whitespace/comments,
        # rather than string, IRI or escaped prefixed-name content.
        for match in re.finditer(r'#[^\r\n]*(?:\r\n|\r|\n|$)', text[index:stop]):
            start = index + match.start()
            self.comments[start] = Comment(start, index + match.end(), match.group().rstrip('\r\n'))
        return end


@dataclass
class Parsed:
    graph: OrderedGraph
    comments: list[Comment]
    bindings: dict
    base: str

    def preamble(self):
        declarations = f'@base {URIRef(self.base).n3()} .\n'
        return declarations + ''.join(f'@prefix {key}: {URIRef(value).n3()} .\n'
                                      for key, value in self.bindings.items())


def parse_source(text, base=DEFAULT_BASE):
    if not isinstance(text, str) or '\x00' in text:
        raise ValueError('Expected NUL-free Turtle text')
    graph = OrderedGraph()
    parser = _CommentParser(graph, base or DEFAULT_BASE)
    try:
        parser.loadBuf(text)
    except Exception as error:
        raise ValueError(f'Invalid Turtle source: {type(error).__name__}: {error}') from error
    bindings = dict(parser._bindings)
    for prefix, namespace in bindings.items():
        graph.bind(prefix, namespace, replace=True)
    return Parsed(graph, sorted(parser.comments.values(), key=lambda c: c.start),
                  bindings, str(parser._baseURI))


def append_source(source, fragment):
    """Keep every earlier source character, including a final comment without LF."""
    if not isinstance(fragment, str):
        raise ValueError('Expected a Turtle fragment')
    return source + ('\n' if source and not source.endswith('\n') else '') + fragment + (
        '\n' if fragment and not fragment.endswith('\n') else '')


def _payload(text, cursor, marker, strip_final=False):
    chunks = []
    while cursor < len(text):
        end = text.find('\n', cursor)
        end = len(text) if end < 0 else end + 1
        line = text[cursor:end]
        if line.rstrip('\n') == '# ' + marker:
            body = ''.join(chunks)
            if strip_final:
                if not body.endswith('\n'):
                    raise ValueError('final=strip requires a framed final newline')
                body = body[:-1]
            return body, end
        if not line.startswith('# '):
            raise ValueError('Every payload line must start with one # space prefix')
        chunks.append(line[2:])
        cursor = end
    raise ValueError('Missing complete payload boundary')


def comment_block(kind, label, body):
    """Frame Host text without escaping it or interpreting embedded controls.

    The LF profile preserves arbitrary Unicode text except CR and NUL. Encoders
    fail explicitly for unsupported input; callers must not silently alter it.
    """
    if not re.fullmatch('[a-z_]+', kind) or not re.fullmatch(LABEL, label):
        raise ValueError('Invalid comment block identity')
    if not isinstance(body, str) or '\r' in body or '\x00' in body:
        raise ValueError('The transcript prototype supports LF, NUL-free text')
    marker = 'END_' + uuid.uuid4().hex
    while marker in body.split('\n'):
        marker = 'END_' + uuid.uuid4().hex
    strip = bool(body) and not body.endswith('\n')
    framed = body + ('\n' if strip else '')
    payload = ''.join('# ' + line + '\n' for line in framed.split('\n')[:-1])
    return f'# {kind} {label} boundary={marker}' + (' final=strip' if strip else '') + '\n' + payload + f'# {marker}\n'


@dataclass(frozen=True)
class Command:
    label: str
    action: str
    body: str
    reply_to: str | None = None


@dataclass(frozen=True)
class Prepared:
    source: str
    command: Command | None
    directive: str
    added: int
    pruned: int


def response_submission(response):
    """Select a public final submission without executing intermediate commentary.

    Public commentary is returned as data for the caller to retain in inert
    blocks. Reasoning items are not inspected, copied into blocks, or reconstructed.
    """
    messages = []
    output = response.get('output')
    if not isinstance(output, list):
        raise ValueError('Expected a public output list')
    for item in output:
        if not isinstance(item, dict):
            raise ValueError('Expected a public output item')
        if item.get('type') == 'reasoning':
            continue
        if item.get('type') != 'message' or item.get('role') != 'assistant':
            raise ValueError('Expected public assistant text, not native tool calls')
        if item.get('status', 'completed') != 'completed':
            raise ValueError('Expected a completed public assistant message')
        content = item.get('content', [])
        if not isinstance(content, list) or not content or any(not isinstance(part, dict) or part.get('type') != 'output_text' or not isinstance(part.get('text'), str)
                              for part in content):
            raise ValueError('Expected text, not refusal or other content')
        messages.append((item.get('phase'), ''.join(part['text'] for part in content)))
    finals = [index for index, (phase, _) in enumerate(messages) if phase == 'final_answer']
    if len(finals) == 1 and all(phase in ('commentary', 'final_answer') for phase, _ in messages):
        chosen = finals[0]
    elif len(messages) == 1 and messages[0][0] is None:
        chosen = 0
    else:
        raise ValueError('Expected one authoritative final submission')
    return messages[chosen][1], [text for index, (_, text) in enumerate(messages) if index != chosen]


def prepare(source, fragment, *, base=DEFAULT_BASE, actions=('shell',), validate=None):
    """Validate one proposal atomically, preserving source until consolidation.

    `validate` is an optional application graph-invariant check. It is called on
    the complete resulting source before a caller may save it or execute an action.
    No Host result or historical comment is dispatched by this function.
    """
    if not isinstance(fragment, str) or not fragment.strip() or '\r' in fragment:
        raise ValueError('Expected a nonempty LF Turtle proposal')
    prior = parse_source(source, base)
    candidate = append_source(source, fragment)
    parsed = parse_source(candidate, base)
    offset = len(source) + (1 if source and not source.endswith('\n') else 0)
    comments = [c for c in parsed.comments if c.start >= offset]
    command = None
    prune_body = None
    prune_scope = None
    directive = 'append'
    consumed = offset
    markers = set()
    for comment in comments:
        if comment.start < consumed:
            continue
        words = comment.text.removeprefix('#').split()
        token = words[0] if words else ''
        if comment.text in {'# ' + marker for marker in markers}:
            raise ValueError('Repeated boundary terminator outside its payload')
        if token in HOST_ONLY:
            raise ValueError('Host result and receipt controls cannot be supplied by the model')
        if token not in RESERVED:
            continue  # Inert comments may accompany triples, not replace them.
        if comment.start != candidate.rfind('\n', 0, comment.start) + 1:
            raise ValueError('Control comments must start at column one')
        match = COMMAND.fullmatch(comment.text)
        prune = PRUNE.fullmatch(comment.text)
        if match:
            if command is not None:
                raise ValueError('At most one command per submission')
            label, action, marker, strip, reply_to = match.groups()
            markers.add(marker)
            if action not in actions:
                raise ValueError('Unsupported command action')
            body, consumed = _payload(candidate, comment.end, marker, bool(strip))
            if not body.strip():
                raise ValueError('Command body must not be empty')
            if reply_to is not None and action != 'send_message':
                raise ValueError('Only send_message accepts reply-to')
            command = Command(label, action, body, reply_to)
        elif prune:
            if prune_body is not None:
                raise ValueError('At most one prune block per submission')
            prune_scope = parse_source(candidate[:comment.start], base)
            marker, strip = prune.groups()
            markers.add(marker)
            prune_body, consumed = _payload(candidate, comment.end, marker, bool(strip))
        elif comment.text in {'# consolidate', '# stop', '# wait'}:
            if directive != 'append':
                raise ValueError('Choose one terminal control')
            directive = comment.text[2:]
        else:
            raise ValueError('Malformed transcript control')
    if command and directive != 'append':
        raise ValueError('A command cannot accompany consolidation, stop or wait')
    if prune_body is not None and directive != 'consolidate':
        raise ValueError('Prune requires consolidation in the same submission')
    additions = parse_source(prior.preamble() + fragment, prior.base).graph
    if not additions and command is None and directive == 'append':
        raise ValueError('Add triples or choose an explicit control')
    removed = []
    if prune_body is not None:
        removal_graph = parse_source(prune_scope.preamble() + prune_body, prune_scope.base).graph
        removed = list(removal_graph)
        if not removed:
            raise ValueError('Prune must specify exact existing triples')
        if any(isinstance(term, BNode) for triple in removed for term in triple):
            raise ValueError('Anonymous-node removal is not supported by this prototype')
        if any(triple not in prior.graph for triple in removed):
            raise ValueError('A removal triple is absent; no changes applied')
        if any(triple in additions for triple in removed):
            raise ValueError('The same triple cannot be added and removed')
        for triple in removed:
            parsed.graph.remove(triple)
    if directive == 'consolidate':
        candidate = f'@base {URIRef(parsed.base).n3()} .\n' + render(parsed.graph, escape_controls=True)
        parse_source(candidate, parsed.base)
    if validate:
        validate(candidate)
    return Prepared(candidate, command, directive, len(additions), len(removed))
