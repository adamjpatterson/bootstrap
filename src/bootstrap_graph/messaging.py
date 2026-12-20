"""Human-message payloads; these do not become persistent graph state."""
import json
import re
import uuid

MAX_MESSAGE_BYTES = 64000


def message_id():
    return uuid.uuid4().hex


def valid_id(value):
    return isinstance(value, str) and re.fullmatch(r'[a-f0-9]{32}', value) is not None


def message_text(value, allow_empty=False):
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise ValueError('Message must be nonempty text')
    if len(value.encode('utf-8')) > MAX_MESSAGE_BYTES:
        raise ValueError('Message exceeds 64 KB')
    return value


def human_content(identifier, text, reply_to=None):
    if not valid_id(identifier):
        raise ValueError('Invalid human message ID')
    value = {'type': 'human_message', 'message_id': identifier,
             'message': message_text(text, allow_empty=True)}
    if reply_to is not None:
        if not valid_id(reply_to):
            raise ValueError('Invalid reply reference')
        value['reply_to'] = reply_to
    return json.dumps(value, ensure_ascii=False)
