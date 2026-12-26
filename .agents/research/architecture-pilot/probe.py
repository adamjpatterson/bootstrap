"""Unprivileged behavioral probe. Contains no expected answers or hidden cases."""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

request = json.load(sys.stdin)
workspace = Path(sys.argv[1] if len(sys.argv) > 1 else '/work').resolve()
os.chdir(workspace)
sys.path.insert(0, str(workspace))
try:
    operation = request['operation']
    if operation == 'readiness':
        result = {'content': Path('answer.txt').read_text()}
    elif operation == 'cli':
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as stream:
            json.dump(request['document'], stream)
            path = stream.name
        try:
            args = [sys.executable, str(workspace / 'cli.py'), request['command'], path]
            if request['command'] != 'inspect':
                args += ['--profile', request.get('profile', 'default'), '--overrides', json.dumps(request.get('overrides', {}))]
            if request.get('explain'):
                args += ['--explain']
            completed = subprocess.run(args, text=True, capture_output=True, timeout=5)
            result = {'code': completed.returncode, 'stdout': completed.stdout, 'stderr': completed.stderr}
        finally:
            Path(path).unlink(missing_ok=True)
    elif operation == 'load':
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as stream:
            json.dump(request['document'], stream)
            path = stream.name
        try:
            result = {'value': importlib.import_module('configio').load_document(path)}
        finally:
            Path(path).unlink(missing_ok=True)
    else:
        module = importlib.import_module(request.get('module', 'resolver'))
        function = getattr(module, request.get('function', 'resolve'))
        document = request['document']
        overrides = request.get('overrides', {})
        original = json.loads(json.dumps([document, overrides]))
        if operation == 'inspect':
            value = function(document)
        else:
            value = function(document, request.get('profile', 'default'), overrides)
        result = {'value': value, 'inputs_unchanged': [document, overrides] == original}
        if request.get('repeat'):
            other = function({'profiles': {'default': {}}}, 'default', {})
            result['second_value'] = other
    print(json.dumps({'ok': True, 'result': result}, sort_keys=True))
except Exception as error:
    print(json.dumps({'ok': False, 'error': type(error).__name__}))
