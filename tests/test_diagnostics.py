import json
import unittest
from unittest.mock import patch

import httpx
from openai import APIStatusError

from bootstrap_graph.diagnostics import api_error_details
from bootstrap_graph.runtime import Limits
import test_runtime


def failure(body, request_id='req_test'):
    response = httpx.Response(400, request=httpx.Request('POST', 'https://example.test/responses'),
                              headers={'x-request-id': request_id})
    return APIStatusError('UNSAFE_SDK_EXCEPTION', response=response, body=body)


class DiagnosticsTests(unittest.TestCase):
    def test_structured_fields_and_nested_compatible_body(self):
        data = {'message': 'Invalid role at input[2].', 'code': 'invalid_value', 'param': 'input[2].role'}
        expected = {'request_id': 'req_test', 'error_message': data['message'],
                    'error_code': data['code'], 'error_param': data['param']}
        self.assertEqual(api_error_details(failure(data)), expected)
        self.assertEqual(api_error_details(failure({'error': data})), expected)

    def test_redacts_credentials_in_every_field(self):
        secret = 'custom-provider-secret+with/slash'
        body = {'message': f'{secret} password="unknown-pass" Bearer opaque-value sk-otherkey123 '
                           'https://user:pass@example.test/path?api_key=unknown-query',
                'code': secret, 'param': secret}
        with patch.dict('os.environ', {'OTHER_PASSWORD': 'environment-secret'}):
            body['message'] += ' environment-secret'
            details = api_error_details(failure(body, secret), api_key=secret)
        text = json.dumps(details)
        for value in [secret, 'unknown-pass', 'opaque-value', 'sk-otherkey123',
                      'user:pass', 'unknown-query', 'environment-secret', 'UNSAFE_SDK_EXCEPTION']:
            self.assertNotIn(value, text)
        self.assertIn('[REDACTED]', text)

    def test_encoded_secret_bounds_and_control_characters(self):
        secret = 'opaque+secret/value'
        details = api_error_details(failure({'message': 'opaque%2Bsecret%2Fvalue\n\x1b' + 'x'*2100,
                                            'param': 'p'*300}), api_key=secret)
        self.assertNotIn('opaque', details['error_message'])
        self.assertNotIn('\n', details['error_message'])
        self.assertNotIn('\x1b', details['error_message'])
        self.assertEqual(len(details['error_message']), 2048)
        self.assertEqual(len(details['error_param']), 256)
        long_secret = 'z'*100
        details = api_error_details(failure({'message': 'x'*2030 + long_secret}), api_key=long_secret)
        self.assertNotIn('z', details['error_message'])

    def test_unknown_bodies_and_exceptions_do_not_log_raw_text(self):
        self.assertEqual(api_error_details(RuntimeError('SECRET')), {})
        self.assertEqual(api_error_details(failure('SECRET')), {'request_id': 'req_test'})
        self.assertEqual(api_error_details(failure({'message': {'secret': 'SECRET'}})),
                         {'request_id': 'req_test'})


class RuntimeDiagnosticTests(unittest.TestCase):
    run_script = test_runtime.RuntimeTests.run_script

    def test_journal_contains_error_details_and_400_does_not_retry(self):
        result, model, events, _ = self.run_script([
            failure({'message': 'Invalid input role', 'code': 'invalid_value', 'param': 'input[2].role'})
        ], limits=Limits(min_call_interval=0))
        error = next(e for e in events if e['event'] == 'api_error')
        self.assertEqual(error['request_id'], 'req_test')
        self.assertEqual(error['error_code'], 'invalid_value')
        self.assertEqual(error['error_param'], 'input[2].role')
        self.assertEqual(error['error_message'], 'Invalid input role')
        self.assertFalse(error['retryable'])
        self.assertEqual(result['calls'], 1)
        self.assertEqual(result['reason'], 'api_error')
        self.assertNotIn('UNSAFE_SDK_EXCEPTION', json.dumps(events))

    def test_sdk_error_redacts_the_actual_client_key(self):
        import tempfile
        from pathlib import Path
        from openai import OpenAI
        from bootstrap_graph.runtime import OpenAIModel, Journal
        from bootstrap_graph.graph_runtime import GraphRuntime as Runtime
        from test_runtime import MemoryExecutor
        key = 'opaque-client-credential-that-is-not-an-environment-variable'
        def handler(request):
            return httpx.Response(400, headers={'x-request-id': 'req_http'}, json={
                'error': {'message': f'Invalid request using {key}',
                          'code': 'invalid_value', 'param': 'input'}})
        model = OpenAIModel('fixture', key)
        model.client.close()
        model.client = OpenAI(api_key=key, max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)))
        self.addCleanup(model.client.close)
        with tempfile.TemporaryDirectory() as temp:
            journal = Journal(Path(temp)/'records')
            result = Runtime(model, MemoryExecutor(), 'instructions', journal,
                             Limits(min_call_interval=0), emit=lambda _: None,instance_home=Path(temp)).run()
            text = journal.path.read_text()
        self.assertNotIn(key, text)
        event = next(e for e in map(json.loads, text.splitlines()) if e['event']=='api_error')
        self.assertEqual(event['request_id'], 'req_http')
        self.assertEqual(event['error_message'], 'Invalid request using [REDACTED]')
        self.assertEqual(result['calls'], 1)
