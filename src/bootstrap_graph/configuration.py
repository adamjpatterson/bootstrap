"""Configuration form schema and lossless TOML edits; no filesystem mutations."""
import math
from collections.abc import MutableMapping
import tomllib
import tomlkit
from .cli import validate_configuration


def field(key, label, kind, help, default=None, advanced=False):
    return dict(key=key, label=label, kind=kind, help=help, default=default, advanced=advanced)


FIELDS = [
    field('model', 'Model', 'text', 'Provider model name or slug.', 'gpt-6.2-sol'),
    field('api_key_env', 'API key environment variable', 'text', 'Variable name only; keep the key in the Host environment.', 'OPENAI_API_KEY'),
    field('base_url', 'API base URL', 'text', 'Leave blank to use OPENAI_BASE_URL or the OpenAI endpoint.'),
    field('reasoning_effort', 'Reasoning effort', 'text', 'Provider-supported effort, such as medium; blank omits it.'),
    field('limits.max_cycles', 'Cycles per invocation', 'integer', 'Maximum fresh-context cycles per invocation.', 1),
    field('limits.max_calls', 'API calls per invocation', 'integer', 'Maximum API attempts, including retries.', 20),
    field('limits.max_calls_per_cycle', 'API calls per cycle', 'integer', 'Maximum API attempts within one cycle.', 12),
    field('limits.min_call_interval', 'Minimum call interval (seconds)', 'number', 'Minimum spacing between API attempts.', 1),
    field('limits.max_output_tokens', 'Output token limit', 'integer', 'Maximum output tokens per API call.', 4096),
    field('limits.human_timeout', 'Human input timeout (seconds)', 'number', 'Zero waits indefinitely; a positive timeout applies until typing begins.', 0),
    field('worker_user', 'Worker account', 'text', 'Separate-user deployments only; leave blank in local mode.', advanced=True),
    field('workspace', 'Workspace directory', 'text', 'Relative to the instance directory, or an absolute path.', 'work', True),
    field('log_dir', 'Execution records directory', 'text', 'Relative to the instance directory, or an absolute path.', 'records', True),
    field('execution_protocol', 'Execution protocol', 'text', 'graph for framed graph exchange; native for existing tool-call workflows. Use matching System and Process inputs.', 'native', True),
    field('reflection_roles', 'Allowed reflection roles', 'roles', 'Comma-separated roles: user, assistant, developer, system.', ['user'], True),
    field('tool_timeout', 'Shell timeout (seconds)', 'number', 'Positive maximum execution time for a shell command.', 60, True),
    field('output_limit', 'Shell output limit (bytes)', 'integer', 'Maximum captured shell output.', 32000, True),
    field('limits.max_input_bytes', 'API input limit (bytes)', 'integer', 'Maximum serialized input size before pausing.', 1000000, True),
    field('api_retries', 'API retries', 'integer', 'Additional attempts after a temporary API failure.', 2, True),
    field('retry_initial_delay', 'Initial retry delay (seconds)', 'number', 'Positive starting delay for retry backoff.', 1, True),
    field('retry_max_delay', 'Maximum retry delay (seconds)', 'number', 'Backoff cap; server Retry-After can require a longer wait.', 30, True),
    field('max_revisions', 'Retained graph revisions', 'integer', 'Zero keeps all revisions; a positive count includes the active revision.', 0, True),
    field('max_records', 'Retained execution records', 'integer', 'Zero keeps all records; closed runs are pruned conservatively.', 0, True),
]


def preview(text, values=None):
    if not isinstance(text, str):
        raise ValueError('Configuration must be TOML text')
    document = tomlkit.parse(text)
    if values is not None:
        if not isinstance(values, dict) or values.keys() - {f['key'] for f in FIELDS}:
            raise ValueError('Unknown configuration form fields')
        for spec in FIELDS:
            key = spec['key']
            if key not in values:
                continue
            value = values[key]
            table, _, name = key.rpartition('.')
            target = document
            if table:
                if table not in document:
                    if value is None:
                        continue
                    document[table] = tomlkit.table()
                target = document[table]
                if not isinstance(target, MutableMapping):
                    raise ValueError(f'{table} must be a TOML table')
            if value is None:
                target.pop(name, None)
                continue
            kind = spec['kind']
            if kind == 'text' and not isinstance(value, str):
                raise ValueError(f'{key} must be text')
            if kind == 'integer' and type(value) is not int:
                raise ValueError(f'{key} must be an integer')
            if kind == 'number' and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError(f'{key} must be a finite number')
            if kind == 'roles' and not isinstance(value, list):
                raise ValueError(f'{key} must be a list of roles')
            # Do not rewrite unchanged entries, retaining their lexical formatting.
            if name not in target or target[name] != value:
                target[name] = value
        text = tomlkit.dumps(document)
    parsed = tomllib.loads(text)
    validate_configuration(parsed)
    current = {}
    for spec in FIELDS:
        table, _, name = spec['key'].rpartition('.')
        value = (parsed.get(table, {}) if table else parsed).get(name)
        current[spec['key']] = str(value) if type(value) is int and abs(value) > 9007199254740991 else value
    return {'text': text, 'values': current}
