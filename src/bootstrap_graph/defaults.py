"""Locate operator overrides or defaults bundled by the wheel build."""
from pathlib import Path


def template_path(name):
    local = Path.cwd() / name
    if local.exists() or local.is_symlink():
        return local.absolute()
    bundled = Path(__file__).with_name('templates') / name
    if bundled.is_file():
        return bundled
    # Editable development uses the authoritative root files. Wheel builds copy
    # those same files into templates/ through Hatchling's force-include mapping.
    source = Path(__file__).resolve().parents[2]
    if (source / 'src/bootstrap_graph/defaults.py').resolve() == Path(__file__).resolve():
        candidate = source / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f'No local or bundled default for {name}')
