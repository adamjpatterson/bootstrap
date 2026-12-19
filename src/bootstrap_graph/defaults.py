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
