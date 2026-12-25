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

from bootstrap_graph.runtime import Journal, Limits, OpenAIModel
from test_runtime import MemoryExecutor, finish, response, tool


class APIRequestTests(unittest.TestCase):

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
