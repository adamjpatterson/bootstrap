"""Validate the inactive reflection_roles setting in older graph configurations."""
MESSAGE_ROLES = ('user', 'assistant', 'developer', 'system')


def validate_reflection_roles(value):
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError('reflection_roles must be a nonempty list of message roles')
    if any(not isinstance(role, str) or role not in MESSAGE_ROLES for role in value):
        raise ValueError('reflection_roles supports user, assistant, developer, and system')
    if len(set(value)) != len(value):
        raise ValueError('reflection_roles must not contain duplicates')
    return tuple(value)
