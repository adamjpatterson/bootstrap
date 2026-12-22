"""Bounded provider-error details without transport headers or SDK exception text."""
import os
import re
from urllib.parse import quote, quote_plus


_CREDENTIAL_NAME = re.compile(r'key|token|password|secret|credential', re.I)
_BEARER = re.compile(r'\bBearer\s+[^\s\"\'<>]+', re.I)
_KEY = re.compile(r'\bsk-[A-Za-z0-9_-]{6,}')
_ASSIGNMENT = re.compile(
    r'(?i)(\b(?:api[_-]?key|access[_-]?token|refresh[_-]?token|password|'
    r'client[_-]?secret|secret|token|authorization)\b[\"\']?\s*[:=]\s*)'
    r'(?:\"[^\"]*\"|\'[^\']*\'|[^\s,;&<>]+)')
_URL_USER = re.compile(r'(https?://)[^\s/@]+(?::[^\s/@]*)?@', re.I)


def api_error_details(error, api_key=None):
    """Return allowlisted JSON error fields; omit unknown/non-JSON error bodies."""
    from openai import APIStatusError
    if not isinstance(error, APIStatusError):
        return {}
    body = error.body if isinstance(error.body, dict) else {}
    if isinstance(body.get('error'), dict):
        body = body['error']
    secrets = {value for name, value in os.environ.items()
               if _CREDENTIAL_NAME.search(name) and len(value) >= 8}
    if isinstance(api_key, str) and api_key:
        secrets.add(api_key)
    secrets = {variant for value in secrets
               for variant in (value, quote(value, safe=''), quote_plus(value))}

    def clean(value, limit):
        if not isinstance(value, str) or not value:
            return None
        # Redact before truncating: never leave a sliced credential prefix behind.
        for secret in sorted(secrets, key=len, reverse=True):
            value = value.replace(secret, '[REDACTED]')
        value = _URL_USER.sub(r'\1[REDACTED]@', value)
        value = _BEARER.sub('Bearer [REDACTED]', value)
        value = _KEY.sub('[REDACTED]', value)
        value = _ASSIGNMENT.sub(r'\1[REDACTED]', value)
        value = ''.join(c if c.isprintable() else ' ' for c in value)
        return value[:limit]

    fields = {
        'request_id': (getattr(error, 'request_id', None), 256),
        'error_code': (getattr(error, 'code', None) or body.get('code'), 256),
        'error_param': (getattr(error, 'param', None) or body.get('param'), 256),
        'error_message': (body.get('message'), 2048),
    }
    return {name: text for name, (value, limit) in fields.items()
            if (text := clean(value, limit)) is not None}
