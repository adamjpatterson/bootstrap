"""Operator role policy for model-authored prompts; no model calls happen here."""
import copy

from .tools import TOOLS

MESSAGE_ROLES = ('user', 'assistant', 'developer', 'system')


def validate_reflection_roles(value):
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError('reflection_roles must be a nonempty list of message roles')
    if any(not isinstance(role, str) or role not in MESSAGE_ROLES for role in value):
        raise ValueError('reflection_roles supports user, assistant, developer, and system')
    if len(set(value)) != len(value):
        raise ValueError('reflection_roles must not contain duplicates')
    return tuple(value)


def tools_for_roles(roles):
    tools = copy.deepcopy(TOOLS)
    reflect = next(tool for tool in tools if tool['name'] == 'reflect')
    reflect['parameters']['properties']['role']['enum'] = list(roles)
    return tools
