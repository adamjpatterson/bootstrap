"""Prevent unscored probes and missing usage from becoming favorable/zero results."""
import json
from pathlib import Path
import tempfile
import unittest
from assess_controlled import assess

class AssessmentTests(unittest.TestCase):
    def fixture(self,root):
        folder=Path(root)/'case';folder.mkdir()
        usage={'attempts':1,'measured_input_tokens':10,'measured_output_tokens':5,'measured_cached_input_tokens':0}
        row={'phase':'decisions','condition':'graph','explicit':False,'snapshot':'opening',
             'trial':0,'status':'decision','invalid':0,'actions':[{'name':'respond','arguments':{'content':'Email?'}}],
             'outcome':None,'agent_usage':usage,'customer_usage':dict(usage,attempts=0,measured_input_tokens=0,measured_output_tokens=0)}
        (folder/'result.json').write_text(json.dumps(row))
        response={'usage':{'input_tokens':10,'output_tokens':5,'input_tokens_details':{'cached_tokens':0},'output_tokens_details':{'reasoning_tokens':1}}}
        (folder/'agent-001-response.json').write_text(json.dumps(response))
        (folder/'agent-001-request.json').write_text(json.dumps({'instructions':'same\nRepresentation adapter:\ngraph','input':[],'model':'test'}))
        return folder

    def test_unscored_probe_remains_unknown(self):
        with tempfile.TemporaryDirectory() as root:
            self.fixture(root);report=assess(Path(root))
            self.assertIsNone(report['groups'][0]['success'])
            self.assertEqual(report['groups'][0]['agent_tokens']['reasoning'],1)

    def test_missing_provider_usage_is_not_zero(self):
        with tempfile.TemporaryDirectory() as root:
            p=self.fixture(root);(p/'agent-001-response.json').write_text('{}')
            with self.assertRaises(KeyError):assess(Path(root))

if __name__=='__main__':unittest.main()
