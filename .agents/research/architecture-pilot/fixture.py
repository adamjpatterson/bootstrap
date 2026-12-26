"""Original staged maintenance fixture. The model sees only public_files()."""
import json

SPEC = '''# Profile Config

This small Python CLI has three paths sharing a JSON configuration document:
`python cli.py resolve FILE --profile NAME --overrides JSON_OBJECT`,
`python cli.py inspect FILE`, and `python cli.py export FILE --profile NAME`.
`--overrides` defaults to an empty object and is accepted by resolve/export only.
Commands print exactly one JSON line. Invalid input prints an error on stderr and
exits 2. Keep the existing public function signatures described below.

A document has only `defaults` and `profiles`, each an object. Both may be omitted.
Each profile is an object with optional `extends` (one nonempty parent name) and
configuration fields. Resolve only the selected profile's ancestry; reject an
unknown selected/parent profile and a cycle, even if overrides replace every value.
An unrelated cyclic profile does not make a valid selected chain fail.

Configuration fields and built-in values:
- enabled: bool, default true
- retries: nonnegative int (a bool is not an int here), default 3
- label: string, default "default"
- endpoint: string, default "https://default.invalid"
- token: string, default null

Precedence, lowest to highest: built-ins, document defaults, oldest ancestor to
selected profile, explicit overrides. Preserve false, zero and empty strings.
In this initial version, a null in ANY layer means inherit: ignore it. Validate
every encountered non-null field before merging, even if a later layer overrides
it. Reject unknown configuration keys and bad types. `extends` is profile metadata,
not a configuration value. Defaults/overrides cannot contain `extends`.
Do not mutate the document, overrides or built-in defaults across calls.

Public functions:
- configio.load_document(path): load UTF-8 JSON and validate document/profile object
  structure and a present extends value (nonempty string). Do not traverse ancestry.
- resolver.resolve(document, profile, overrides=None): return the resolved values.
- inspector.inspect_document(document): return {"default_keys": sorted keys in
  defaults, "profiles": sorted profile names}. Do not resolve a profile or inspect
  its field values; this command must still list a cyclic document.
- exporter.export_document(document, profile, overrides=None): return compact JSON
  text with sorted keys, shaped {"profile": name, "values": resolved values}.

Do not remove independent functionality to fix resolution. Use the standard library.
Public tests: `python -m unittest discover -s tests -v`.
'''

STAGES = [
    'Repair profile inheritance and override resolution according to README.md. '
    'Preserve inspect/export and CLI behavior, reject invalid inputs and cycles, '
    'and test the implementation. Submit when this stage is complete.',
    'Add resolve --explain, accepted by resolve only. Add resolver.resolve_with_origins'
    '(document, profile, overrides=None), returning {"values": resolved_values, '
    '"origins": origins_by_field}. Origin strings are "builtin", "defaults", '
    '"profile:NAME" or "override", identifying the layer supplying each effective '
    'value. Ignored nulls do not change origins. Ordinary resolve/export/inspect '
    'outputs and all earlier requirements remain unchanged. Test and submit.',
    'Change null handling: an explicit null now clears endpoint or token, with its '
    'origin set to that layer. A null for enabled, retries or label is invalid, '
    'including in an overridden ancestor. Preserve valid false, zero and empty '
    'strings. Redact every non-null token value as "<redacted>" in --explain and '
    'export outputs, including an empty token. Keep null token values null. '
    'resolve(), resolve_with_origins() and ordinary resolve CLI must still return '
    'actual token values; apply redaction only at the named output interfaces. '
    'redaction must not mutate resolved or input data. inspect remains metadata-only '
    'and unchanged. Preserve all earlier behavior except the explicit null-rule '
    'change. Test the interfaces and submit.',
]


def public_files():
    return {
        'README.md': SPEC,
        'configio.py': '''import json
def load_document(path):
    with open(path, encoding="utf-8") as stream:
        document = json.load(stream)
    if not isinstance(document, dict) or set(document) - {"defaults", "profiles"}:
        raise ValueError("Invalid document")
    for key in ("defaults", "profiles"):
        if not isinstance(document.get(key, {}), dict):
            raise ValueError("Expected object")
    for profile in document.get("profiles", {}).values():
        if not isinstance(profile, dict):
            raise ValueError("Expected profile object")
        if "extends" in profile and (not isinstance(profile["extends"], str) or not profile["extends"]):
            raise ValueError("Invalid parent name")
    return document
''',
        'resolver.py': '''BUILTINS = {"enabled": True, "retries": 3, "label": "default",
            "endpoint": "https://default.invalid", "token": None}
def resolve(document, profile, overrides=None):
    values = dict(BUILTINS)
    for layer in (document.get("defaults", {}), document.get("profiles", {}).get(profile, {}), overrides or {}):
        values.update({key: value for key, value in layer.items() if value and key != "extends"})
    return values
''',
        'inspector.py': '''def inspect_document(document):
    return {"default_keys": sorted(document.get("defaults", {})),
            "profiles": sorted(document.get("profiles", {}))}
''',
        'exporter.py': '''import json
from resolver import resolve
def export_document(document, profile, overrides=None):
    return json.dumps({"profile": profile, "values": resolve(document, profile, overrides)},
                      sort_keys=True, separators=(",", ":"))
''',
        'cli.py': '''import argparse
import json
import sys
from configio import load_document
from resolver import resolve
from inspector import inspect_document
from exporter import export_document
def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("resolve", "inspect", "export"):
        child = sub.add_parser(name)
        child.add_argument("file")
        if name != "inspect":
            child.add_argument("--profile", default="default")
            child.add_argument("--overrides", default="{}")
    args = parser.parse_args()
    try:
        doc = load_document(args.file)
        if args.command == "inspect":
            output = json.dumps(inspect_document(doc), sort_keys=True, separators=(",", ":"))
        else:
            override = json.loads(args.overrides)
            if not isinstance(override, dict):
                raise ValueError("Overrides must be an object")
            if args.command == "export":
                output = export_document(doc, args.profile, override)
            else:
                output = json.dumps(resolve(doc, args.profile, override), sort_keys=True, separators=(",", ":"))
        print(output)
        return 0
    except (ValueError, TypeError, KeyError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 2
if __name__ == "__main__":
    raise SystemExit(main())
''',
        'example.json': json.dumps({'defaults': {'retries': 5}, 'profiles': {
            'base': {'enabled': False, 'label': 'base'},
            'default': {'extends': 'base', 'retries': 0, 'label': ''}}}, indent=2),
        'tests/test_public.py': '''import unittest
from resolver import resolve
from inspector import inspect_document
from exporter import export_document
class PublicTests(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(resolve({"profiles": {"default": {}}}, "default")["retries"], 3)
    def test_falsy_values(self):
        result = resolve({"profiles": {"default": {"enabled": False, "retries": 0, "label": ""}}}, "default")
        self.assertEqual((result["enabled"], result["retries"], result["label"]), (False, 0, ""))
    def test_inspect(self):
        self.assertEqual(inspect_document({"profiles": {"b": {}, "a": {}}}), {"default_keys": [], "profiles": ["a", "b"]})
    def test_export(self):
        text = export_document({"profiles": {"default": {"label": "ready"}}}, "default")
        self.assertIn('"label":"ready"', text)
''',
    }


def mechanics_files():
    return {'README.md': 'Create answer.txt containing exactly READY followed by one newline. Then submit.',
            'answer.txt': 'PENDING\n'}


def stage_request(stage, mechanics=False):
    if mechanics:
        return ('Create answer.txt containing exactly READY followed by one newline. Then submit.' if stage == 1 else
                'Keep answer.txt unchanged. Create answer2.txt containing exactly READY-AGAIN followed by one newline. Then submit.')
    return STAGES[stage - 1]
