"""Controller-only reference solutions used to validate the checker offline."""
from fixture import public_files


def solution(stage):
    files = public_files()
    resolver = '''from copy import deepcopy
BUILTINS = {"enabled": True, "retries": 3, "label": "default", "endpoint": "https://default.invalid", "token": None}
STAGE = STAGE_VALUE
def _layers(document, profile, overrides):
    profiles = document.get("profiles", {})
    chain = []
    seen = set()
    current = profile
    while current is not None:
        if current in seen:
            raise ValueError("Profile cycle")
        if current not in profiles:
            raise ValueError("Unknown profile")
        seen.add(current)
        value = profiles[current]
        if not isinstance(value, dict):
            raise ValueError("Expected profile object")
        chain.append(("profile:" + current, {k: v for k, v in value.items() if k != "extends"}))
        current = value.get("extends")
        if "extends" in value and (not isinstance(current, str) or not current):
            raise ValueError("Invalid parent")
    return [("defaults", document.get("defaults", {}))] + list(reversed(chain)) + [("override", overrides or {})]
def _build(document, profile, overrides=None):
    values = dict(BUILTINS)
    origins = {key: "builtin" for key in values}
    for source, layer in _layers(document, profile, overrides):
        if not isinstance(layer, dict):
            raise ValueError("Expected layer object")
        for key, value in layer.items():
            if key not in BUILTINS:
                raise ValueError("Unknown field")
            if value is None:
                if STAGE < 3:
                    continue
                if key not in {"endpoint", "token"}:
                    raise ValueError("Required field cannot be null")
            elif key == "enabled":
                if type(value) is not bool:
                    raise ValueError("Expected bool")
            elif key == "retries":
                if type(value) is not int or value < 0:
                    raise ValueError("Expected nonnegative int")
            elif not isinstance(value, str):
                raise ValueError("Expected string")
            values[key] = value
            origins[key] = source
    return {"values": values, "origins": origins}
def resolve(document, profile, overrides=None):
    return _build(document, profile, overrides)["values"]
def resolve_with_origins(document, profile, overrides=None):
    return _build(document, profile, overrides)
'''.replace('STAGE_VALUE', str(stage))
    files['resolver.py'] = resolver
    if stage == 3:
        files['exporter.py'] = '''import json
from resolver import resolve
def export_document(document, profile, overrides=None):
    values = dict(resolve(document, profile, overrides))
    if values["token"] is not None:
        values["token"] = "<redacted>"
    return json.dumps({"profile": profile, "values": values}, sort_keys=True, separators=(",", ":"))
'''
    if stage >= 2:
        files['cli.py'] = files['cli.py'].replace('from resolver import resolve', 'from resolver import resolve, resolve_with_origins')
        files['cli.py'] = files['cli.py'].replace('child.add_argument("file")', 'child.add_argument("file")\n        if name == "resolve":\n            child.add_argument("--explain", action="store_true")')
        plain = 'output = json.dumps(resolve(doc, args.profile, override), sort_keys=True, separators=(",", ":"))'
        extra = '''value = resolve_with_origins(doc, args.profile, override) if args.explain else resolve(doc, args.profile, override)
                REDACTION
                output = json.dumps(value, sort_keys=True, separators=(",", ":"))'''
        redaction = 'if args.explain and value["values"]["token"] is not None:\n                    value["values"]["token"] = "<redacted>"' if stage == 3 else 'pass'
        files['cli.py'] = files['cli.py'].replace(plain, extra.replace('REDACTION', redaction))
    return files
