"""Stage an allowlisted research build context; never copy credentials or records."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile


def prepare(project, destination):
    destination.mkdir(parents=True, exist_ok=False)
    for name in ('pyproject.toml', 'README.md', 'LICENSE'):
        shutil.copyfile(project / name, destination / name)
    shutil.copytree(project / 'src', destination / 'src', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for folder, target in [('architecture-pilot', 'study'), ('process-factorial', 'factorial'), ('tau-pilot', 'tau')]:
        output = destination / target;output.mkdir()
        for path in (project / '.agents/research' / folder).glob('*.py'):
            shutil.copyfile(path, output / path.name)
    # The original production build recipe supplies the protected interpreter and
    # worker account. A later ENTRYPOINT overrides its GUI launch for research only.
    dockerfile = (project / 'Dockerfile').read_text() + '''
USER root
COPY study/ /opt/study/
COPY factorial/ /opt/factorial/
COPY tau/ /opt/tau-adapter/
RUN /opt/bootstrap-graph/venv/bin/python -m pip install --no-cache-dir jsonschema==4.26.0 \\
    && mkdir -p /opt/probe /evaluation /work \\
    && cp /opt/study/probe.py /opt/probe/probe.py \\
    && chmod 700 /opt/study /opt/factorial /opt/tau-adapter \\
    && chmod 755 /opt/probe /evaluation \\
    && chmod 644 /opt/probe/probe.py
ENV PYTHONPATH=/opt/tau-adapter:/opt/factorial
WORKDIR /opt/study
ENTRYPOINT ["/opt/bootstrap-graph/venv/bin/python", "run.py"]
CMD []
'''
    (destination / 'Dockerfile').write_text(dockerfile)
    (destination / '.dockerignore').write_text('**/__pycache__/\n**/*.pyc\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project', type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument('--tag', default='bootstrap-graph:architecture-reproduction')
    parser.add_argument('--prepare-only', type=Path)
    args = parser.parse_args()
    if args.prepare_only:
        prepare(args.project.resolve(), args.prepare_only.resolve())
        print(args.prepare_only.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix='bootstrap-architecture-build-') as temporary:
            context = Path(temporary) / 'context';prepare(args.project.resolve(), context)
            subprocess.run(['docker', 'build', '-t', args.tag, str(context)], check=True)
