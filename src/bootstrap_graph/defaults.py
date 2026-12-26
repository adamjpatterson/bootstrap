"""Locate operator overrides or packaged default templates."""
from pathlib import Path


def template_path(name):
    local = Path.cwd() / name
    if local.exists() or local.is_symlink():
        return local.absolute()
    bundled = Path(__file__).with_name('templates') / name
    if bundled.is_file():
        return bundled
    raise FileNotFoundError(f'No local or bundled default for {name}')


def runtime_text(worker_user=None, source=None):
    """Read starting settings, optionally selecting an explicit worker default."""
    source = Path(source) if source is not None else Path(__file__).with_name('templates') / 'runtime.example.toml'
    text = source.read_text(encoding='utf-8')
    if worker_user is None:
        return text
    if not isinstance(worker_user, str) or not worker_user.strip():
        raise ValueError('Worker account must be nonempty text')
    import tomlkit
    document = tomlkit.parse(text)
    document['worker_user'] = worker_user
    return tomlkit.dumps(document)


def profile_template(name, protocol):
    """Use a local Operator override or the matching packaged protocol input."""
    if protocol == 'turtle_transcript':
        return template_path(name)
    local = Path.cwd() / name
    if local.exists() or local.is_symlink():
        return local.absolute()
    return template_path('graph-exchange-' + name)
