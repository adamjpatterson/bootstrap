"""Resolve and normalize the Operator-selected Responses API base URL."""
import os
from urllib.parse import urlsplit

import httpx

DEFAULT_BASE_URL = "https://api.openai.com/v1"


def normalize_base_url(value):
    message = "base_url must be an absolute HTTP(S) URL without credentials, a query, or a fragment"
    if not isinstance(value, str) or not value or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value) or '\\' in value:
        raise ValueError(message)
    try:
        parts = urlsplit(value)
        if (parts.scheme.lower() not in ("http", "https") or not parts.hostname
                or parts.username is not None or parts.password is not None
                or '?' in value or '#' in value):
            raise ValueError(message)
        port = parts.port
        if port is not None and not 1 <= port <= 65535:
            raise ValueError(message)
        # Use the SDK's HTTP transport parser for IDNA and path encoding too.
        url = httpx.URL(value)
        if (url.scheme, port) in (("https", 443), ("http", 80)):
            url = url.copy_with(port=None)
        return str(url).rstrip('/')
    except (httpx.InvalidURL, ValueError, UnicodeError):
        # URL credentials or query strings must not appear in diagnostics.
        raise ValueError(message) from None


def resolve_base_url(value=None):
    if value is None:
        value = os.environ.get("OPENAI_BASE_URL", DEFAULT_BASE_URL)
    return normalize_base_url(value)
