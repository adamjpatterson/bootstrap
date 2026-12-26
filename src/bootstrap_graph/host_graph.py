"""Validate operator-owned System graphs and form API instructions without merging state."""
from pathlib import Path

from rdflib import Graph, Literal, Namespace, RDF, URIRef

HOST = Namespace("urn:bootstrap:host:")
PROCESS = URIRef("urn:bootstrap:Process")
BOOTSTRAP_TEMPLATE = Path(__file__).with_name("templates") / "bootstrap.md"


def bootstrap_text(source=None):
    text = (Path(source) if source is not None else BOOTSTRAP_TEMPLATE).read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("Bootstrap instructions must not be empty")
    return text.rstrip() + "\n\n"


def uses_transcript_protocol(text):
    """Select instruction assembly from the declared protocol, not comment wording."""
    try:
        graph = Graph().parse(data=text, format="turtle", publicID="urn:bootstrap:host:")
    except Exception:
        return False  # Compilation reports malformed System graphs.
    return (HOST.Bootstrap, HOST.protocol, Literal("turtle_transcript_v1")) in graph


def compile_host_graph(text, bootstrap=None):
    try:
        graph = Graph().parse(data=text, format="turtle", publicID="urn:bootstrap:host:")
    except Exception as error:
        raise ValueError("System graph must be valid Turtle") from error

    def single(subject, predicate):
        values = list(graph.objects(subject, predicate))
        if len(values) != 1:
            raise ValueError(f"System graph requires exactly one {predicate} on {subject}")
        return values[0]

    def nonempty_text(subject, predicate):
        value = single(subject, predicate)
        if not isinstance(value, Literal) or not str(value).strip():
            raise ValueError(f"System graph requires nonempty literal {predicate} on {subject}")

    if (HOST.Bootstrap, RDF.type, HOST.Operation) not in graph:
        raise ValueError("Host Bootstrap must be declared a Host Operation")
    nonempty_text(HOST.Bootstrap, HOST.procedure)
    if single(HOST.Bootstrap, HOST.process) != PROCESS:
        raise ValueError("Host Bootstrap must connect to urn:bootstrap:Process")
    conditions = single(HOST.Bootstrap, HOST.conditions)
    if not isinstance(conditions, URIRef) or (conditions, RDF.type, HOST.InstructionSet) not in graph:
        raise ValueError("Host conditions must identify a declared InstructionSet")
    members = list(graph.objects(conditions, HOST.hasInstruction))
    if not members:
        raise ValueError("Host operating conditions must contain instructions")
    for member in members:
        if not isinstance(member, URIRef) or (member, RDF.type, HOST.Instruction) not in graph:
            raise ValueError("system instruction members must be declared Instructions")
        nonempty_text(member, HOST.text)
    if bootstrap is None and (HOST.Bootstrap, HOST.protocol, Literal("turtle_transcript_v1")) in graph:
        return text
    boot = bootstrap_text(bootstrap)
    if (HOST.Bootstrap, HOST.protocol, Literal('turtle_transcript_v1')) in graph:
        boot = ''.join('# ' + line + '\n' for line in boot.splitlines()) + '\n'
    return boot + text


def validate_transcript_instructions(text):
    """Require the explicit transcript contract without converting existing inputs."""
    message = ("Turtle transcript execution requires matching System instructions; "
               "select the matching system.ttl explicitly")
    try:
        graph = Graph().parse(data=text, format="turtle", publicID="urn:bootstrap:host:")
    except Exception as error:
        raise ValueError(message) from error
    if list(graph.objects(HOST.Bootstrap, HOST.protocol)) != [Literal("turtle_transcript_v1")]:
        raise ValueError(message)


def validate_execution_instructions(text, protocol):
    """Keep protocol-specific templates distinct; preserve unmarked legacy text."""
    if protocol == "turtle_transcript":
        validate_transcript_instructions(text)
        return
    try:
        graph = Graph().parse(data=text, format="turtle", publicID="urn:bootstrap:host:")
    except Exception:
        return  # Historical graph instructions may contain a Markdown bootstrap.
    if (HOST.Bootstrap, HOST.protocol, Literal("turtle_transcript_v1")) in graph:
        raise ValueError("Graph execution cannot use Turtle transcript System instructions; select matching graph inputs")
