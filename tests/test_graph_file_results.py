"""Read results remain parseable when JSON escaping expands their bytes."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from bootstrap_graph.graph_exchange import Exchange


class ShellWorker:
    output_limit = 1000

    def __init__(self, workspace):
        self.workspace = workspace

    def call(self, action, arguments):
        assert action == 'shell'
        result = subprocess.run(arguments['command'], shell=True, cwd=self.workspace,
                                capture_output=True, text=True, check=False)
        return {'returncode': result.returncode,
                'stdout': result.stdout.encode()[:self.output_limit].decode(),
                'stderr': result.stderr, 'timed_out': False}


class GraphFileResultsTests(unittest.TestCase):
    def test_control_characters_are_bounded_before_serialization(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'source.txt').write_bytes(b'\x01' * 16000)
            exchange = Exchange(Path(directory)/'ledger', ShellWorker(directory), None)
            result = exchange.execute_worker({'action': 'read_file', 'arguments': {'path': 'source.txt'}})
            self.assertNotIn('error', result)
            self.assertTrue(result['truncated'])
            self.assertEqual(result['bytes'], 16000)
            self.assertTrue(result['text'])
            self.assertLess(len(json.dumps(result).encode()), 1000)
