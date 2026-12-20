"""Optional Node tests for browser-owned column geometry; no Node runtime dependency."""
from pathlib import Path
import shutil
import subprocess
import unittest


class ActivityColumnTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node is optional for browser geometry tests')
    def test_browser_column_geometry(self):
        version = subprocess.run(['node', '--version'], capture_output=True, text=True, check=True).stdout
        if int(version.lstrip('v').split('.')[0]) < 18:
            self.skipTest('Node 18+ is needed for the optional browser geometry tests')
        result = subprocess.run(['node', '--test', *[str(path) for path in sorted(Path(__file__).parent.glob('test_activity*.cjs'))]],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
