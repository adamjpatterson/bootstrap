"""UTC archive names and conservative Host-owned invocation-record retention."""
import fcntl
import json
import math
import os
import re
import shutil
import stat
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DATED_NAME = re.compile(r'[0-9]{8}-[0-9]{6}-[0-9]{6}-[0-9a-f]{32}\Z')
OLD_REVISION = re.compile(r'[0-9a-f]{32}\Z')
OLD_RECORD = re.compile(r'[0-9]{8}-[0-9]{6}-[0-9a-f]{8}\Z')


def archive_name():
    return datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f-') + uuid.uuid4().hex


def is_revision_name(name):
    return bool(DATED_NAME.fullmatch(name) or OLD_REVISION.fullmatch(name))


def validate_count(value, setting):
    if type(value) is not int or value < 0:
        raise ValueError(f'{setting} must be a nonnegative integer')
    return value


def host_owned(path):
    info = path.lstat()
    return info.st_uid == os.geteuid() and not info.st_mode & 0o022 and not stat.S_ISLNK(info.st_mode)


@contextmanager
def record_lock(directory):
    if not host_owned(directory):
        raise ValueError('Record retention requires a Host-owned directory without group/other write access')
    descriptor = os.open(directory/'.retention.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def prune_records(directory, instance_home, current, max_records, resume_source=None):
    """Prune only identified, closed invocations; preserve current and resume inputs."""
    validate_count(max_records, 'max_records')
    if max_records == 0:
        return
    directory = Path(directory)
    current = Path(current).resolve()
    protected = {current}
    if resume_source is not None:
        protected.add(Path(resume_source).resolve())
    instance_home = str(Path(instance_home).absolute())
    candidates = []
    with record_lock(directory):
        for path in directory.iterdir():
            if not (DATED_NAME.fullmatch(path.name) or OLD_RECORD.fullmatch(path.name)):
                continue
            if not host_owned(path) or not path.is_dir():
                continue
            marker = path/'record.json'
            if not marker.exists() or not host_owned(marker) or not marker.is_file():
                continue
            try:
                metadata = json.loads(marker.read_text(encoding='utf-8'))
            except (ValueError, UnicodeError):
                continue
            if not isinstance(metadata, dict) or metadata.get('invocation_id') != path.name:
                continue
            created = metadata.get('created_at')
            if type(created) not in (int, float) or not math.isfinite(created):
                continue
            if metadata.get('status') == 'running' and isinstance(metadata.get('resume_source'), str):
                protected.add(Path(metadata['resume_source']).resolve())
            if metadata.get('instance_home') == instance_home and metadata.get('status') in ('stopped', 'paused'):
                candidates.append((created, path.name, path.resolve()))
        keep = {path for _, _, path in candidates if path in protected}
        for _, _, path in sorted(candidates, reverse=True):
            if len(keep) >= max_records:
                break
            keep.add(path)
        for _, _, path in candidates:
            if path not in keep:
                if not host_owned(path) or not path.is_dir():
                    raise ValueError('Invocation directory changed before retention cleanup')
                shutil.rmtree(path)
