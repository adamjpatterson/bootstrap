"""API request events describe the exact body sent through the SDK."""
import json
from importlib.resources import files
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

import httpx
from openai import OpenAI

from bootstrap_graph.runtime import Journal, Limits, OpenAIModel, Runtime
from test_runtime import MemoryExecutor, finish, response, tool


class APIRequestTests(unittest.TestCase):
    def test_journal_payload_matches_sdk_body_on_every_request(self):
        sent = []
        outputs = iter([tool('shell', {'command': 'inspect'}), finish(False)])

        def handle(request):
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={
                'id': 'resp_fixture', 'object': 'response', 'created_at': 0,
                'model': 'test-model', **response(next(outputs)),
            })

        credential = 'credential-must-not-enter-the-journal'
        model = OpenAIModel('test-model', credential, reasoning_effort='medium')
        model.client.close()
        model.client = OpenAI(api_key=credential, max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(handle)))
        self.addCleanup(model.client.close)
        with tempfile.TemporaryDirectory() as temp:
            journal = Journal(Path(temp)/'records')
            result = Runtime(model, MemoryExecutor(), 'fixture system instructions', journal,
                Limits(min_call_interval=0, max_output_tokens=1234), emit=lambda _:None).run()
            text = journal.path.read_text()
            events = [json.loads(line) for line in text.splitlines()]
        self.assertEqual(result['reason'], 'model_requested_stop')
        requests = [event for event in events if event['event'] == 'api_request']
        self.assertEqual([event['request'] for event in requests], sent)
        self.assertEqual([event['call'] for event in requests], [1, 2])
        self.assertEqual([event['call'] for event in events if event['event'] == 'api_response'], [1, 2])
        body = sent[0]
        self.assertEqual(body['model'], 'test-model')
        self.assertEqual(body['instructions'], 'fixture system instructions')
        self.assertEqual(body['input'], [{'role':'user', 'content':'initial graph'}])
        self.assertEqual(body['reasoning'], {'effort':'medium'})
        self.assertEqual(body['max_output_tokens'], 1234)
        self.assertFalse(body['store'])
        self.assertFalse(body['parallel_tool_calls'])
        self.assertEqual(body['include'], ['reasoning.encrypted_content'])
        self.assertTrue(body['tools'])
        self.assertNotIn('TRANSIENT_TOOL_RESULT', json.dumps(body))
        self.assertIn('TRANSIENT_TOOL_RESULT', json.dumps(sent[1]['input']))
        self.assertNotIn(credential, text)
        self.assertNotIn('headers', body)
        self.assertNotIn('api_key', body)

    def test_request_preparation_copies_mutable_inputs_and_omits_unset_reasoning(self):
        model = OpenAIModel('test-model', 'unused-key')
        self.addCleanup(model.client.close)
        messages = [{'role':'user', 'content':'graph'}]
        tools = [{'type':'function', 'name':'fixture'}]
        request = model.prepare_request('instructions', messages, tools, 100)
        messages[0]['content'] = 'changed'
        tools[0]['name'] = 'changed'
        self.assertEqual(request['input'][0]['content'], 'graph')
        self.assertEqual(request['tools'][0]['name'], 'fixture')
        self.assertNotIn('reasoning', request)

    @unittest.skipUnless(shutil.which('node'), 'Optional Node runtime for Activity summary')
    def test_activity_summary_does_not_expand_request_contents(self):
        source = files('bootstrap_graph').joinpath('web_assets/app.js').read_text(encoding='utf-8')
        describe = re.search(r'function describe\(event\) \{.*?\n\}', source, re.S).group()
        script = describe + '''
const assert=require('node:assert/strict');
const summary=describe({event:'api_request',call:2,input_bytes:1234,
 request:{model:'test-model',instructions:'PRIVATE_SYSTEM_TEXT',input:[]}});
assert.ok(summary.includes('Call 2'));
assert.ok(summary.includes('test-model'));
assert.ok(summary.includes('input bytes'));
assert.ok(!summary.includes('PRIVATE_SYSTEM_TEXT'));
const failure=describe({event:'api_error',status_code:400,error_type:'BadRequestError',error_code:'invalid_value',error_message:'Invalid role'});
assert.ok(failure.includes('400'));
assert.ok(failure.includes('invalid_value'));
assert.ok(failure.includes('Invalid role'));
assert.equal(describe({event:'api_error',error_type:'APIConnectionError'}),'APIConnectionError');
'''
        result = subprocess.run(['node','-e',script], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
