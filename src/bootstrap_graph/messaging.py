"""Human-message payloads; these do not become persistent graph state."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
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


class HumanMessageReferences:
    """Host-owned, instance-local identifiers; never a conversation history."""

    def __init__(self, instance_home=None):
        self.path = Path(instance_home).absolute() / "human-message-ids.sqlite3" if instance_home else None

    def remember(self, identifier):
        if not valid_id(identifier):
            raise ValueError("Invalid human message ID")
        if self.path is None:
            return
        # The CLI holds the instance lock. Create the database privately before
        # SQLite opens it; its rollback journal inherits those permissions.
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(descriptor)
        try:
            with closing(sqlite3.connect(self.path)) as connection, connection:
                connection.execute("CREATE TABLE IF NOT EXISTS human_messages (id TEXT PRIMARY KEY)")
                connection.execute("INSERT OR IGNORE INTO human_messages (id) VALUES (?)", (identifier,))
        except sqlite3.Error as error:
            raise RuntimeError(f"Cannot record human message reference: {error}") from error

    def contains(self, identifier):
        if self.path is None or not self.path.exists() or not valid_id(identifier):
            return False
        try:
            with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as connection:
                return connection.execute("SELECT 1 FROM human_messages WHERE id = ?", (identifier,)).fetchone() is not None
        except sqlite3.Error as error:
            raise RuntimeError(f"Cannot validate human message reference: {error}") from error
