import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bootstrap_graph.cli import main
from bootstrap_graph.progress import Progress
from bootstrap_graph.reflection import tools_for_roles, validate_reflection_roles
from bootstrap_graph.endpoints import resolve_base_url
from bootstrap_graph.runtime import Journal, Limits, Runtime, load_resume
from bootstrap_graph.tools import TOOLS
from test_runtime import MemoryExecutor, ScriptedModel, finish, response, tool


def reflect(prompt='Assess the preceding result and choose the next action.', role='user', identifier='reflection-1'):
    return tool('reflect', {'prompt':prompt, 'role':role}, identifier)


class ReflectionTests(unittest.TestCase):
    def run_script(self, responses, **options):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        executor = MemoryExecutor()
        journal = Journal(Path(temp.name)/'records')
        journal.event('configuration', model='test-model', base_url=resolve_base_url(), local=True, worker_user=None)
        model = ScriptedModel(responses)
        options.setdefault('limits', Limits(min_call_interval=0))
        runtime = Runtime(model, executor, 'fixed instructions', journal, emit=lambda text:None, **options)
        result = runtime.run()
        events = [json.loads(line) for line in journal.path.read_text().splitlines()]
        return result, model, events, journal, executor

    def test_authorship_tool_result_and_role_message_are_preserved_in_order(self):
        prompt = 'What does this result establish, and what should I do next?'
        call = reflect(prompt)
        reasoning = {'type':'reasoning', 'encrypted_content':'opaque', 'summary':[]}
        result, model, events, _, _ = self.run_script([
            response(tool('shell', {'command':'inspect'}, 'action-1')),
            response(reasoning, call), response(finish(False)),
        ])
        messages = model.requests[2]
        self.assertIn('TRANSIENT_TOOL_RESULT', json.dumps(messages))
        self.assertIn(reasoning, messages)
        index = messages.index(call)
        ack = messages[index+1]
        self.assertEqual(ack['type'], 'function_call_output')
        self.assertEqual(ack['call_id'], call['call_id'])
        self.assertEqual(json.loads(ack['output'])['result'], {
            'status':'queued', 'role':'user', 'source_call_id':call['call_id'], 'authored_by':'model'})
        self.assertEqual(messages[index+2], {'role':'user', 'content':prompt})
        queued = [event for event in events if event['event']=='reflection_queued']
        self.assertEqual(len(queued), 1)
        self.assertEqual(queued[0]['source_call_id'], call['call_id'])
        self.assertEqual(queued[0]['prompt'], prompt)
        self.assertEqual(result['calls'], 3)

    def test_operator_allowed_roles_control_schema_and_inserted_messages(self):
        for role in ('user', 'assistant', 'developer', 'system'):
            with self.subTest(role=role):
                _, model, _, _, _ = self.run_script([
                    response(reflect(role=role)), response(finish(False))], reflection_roles=[role])
                self.assertEqual(model.requests[1][-1]['role'], role)
                schema = next(spec for spec in tools_for_roles([role]) if spec['name']=='reflect')
                self.assertEqual(schema['parameters']['properties']['role']['enum'], [role])
        original = next(spec for spec in TOOLS if spec['name']=='reflect')
        self.assertEqual(original['parameters']['properties']['role']['enum'], ['user'])

    def test_invalid_requests_return_errors_without_inserting_messages(self):
        cases = [{'prompt':'', 'role':'user'}, {'prompt':'   ', 'role':'user'},
                 {'prompt':42, 'role':'user'}, {'prompt':'question', 'role':'system'},
                 {'prompt':'question', 'role':['user']}, {'role':'user'},
                 {'prompt':'question', 'role':'user', 'extra':True}]
        for args in cases:
            with self.subTest(args=args):
                _, model, events, _, _ = self.run_script([
                    response(tool('reflect', args)), response(finish(False))])
                self.assertFalse(json.loads(model.requests[1][-1]['output'])['ok'])
                self.assertEqual(sum(message.get('role')=='user' for message in model.requests[1]), 1)
                self.assertFalse(any(event['event']=='reflection_queued' for event in events))

    def test_all_tool_results_precede_queued_prompts_in_call_order(self):
        first, second = reflect('First question', identifier='r1'), reflect('Second question', identifier='r2')
        _, model, _, _, executor = self.run_script([
            response(first, tool('shell', {'command':'inspect'}, 's1'), second), response(finish(False))])
        messages = model.requests[1]
        self.assertEqual([item['call_id'] for item in messages if item.get('type')=='function_call_output'],
                         ['r1','s1','r2'])
        self.assertEqual(messages[-2:], [{'role':'user','content':'First question'},
                                        {'role':'user','content':'Second question'}])
        self.assertEqual(executor.shell_calls, 1)

    def test_reflect_and_finish_cannot_be_combined(self):
        for calls in ((reflect(), finish(False)), (finish(False), reflect())):
            with self.subTest(order=[call['name'] for call in calls]):
                result, _, events, _, _ = self.run_script([response(*calls)])
                self.assertEqual(result['reason'], 'model_requested_stop')
                self.assertFalse(any(event['event']=='reflection_queued' for event in events))
                rejected = [event for event in events if event['event']=='tool_result' and not event['result']['ok']]
                self.assertEqual(len(rejected), 1)

    def test_pause_and_resume_keep_prompt_and_origin_without_replaying(self):
        result, _, _, journal, executor = self.run_script([response(reflect('Resume this question'))],
            limits=Limits(max_calls_per_cycle=1, min_call_interval=0))
        self.assertEqual(result['reason'], 'cycle_call_limit')
        resume = load_resume(journal.directory, executor, 'test-model', True)
        self.assertEqual(resume['messages'][-1], {'role':'user','content':'Resume this question'})
        model = ScriptedModel([response(finish(False))])
        continued = Journal(journal.directory.parent/'continued')
        runtime = Runtime(model, executor, 'unused', continued, Limits(min_call_interval=0), emit=lambda text:None)
        runtime.run(resume=resume)
        self.assertEqual(model.requests[0], resume['messages'])
        self.assertEqual(sum(item.get('name')=='reflect' for item in model.requests[0]), 1)
        self.assertNotIn('reflection_queued', continued.path.read_text())

    def test_fresh_cycle_drops_reflection_exchange(self):
        result, model, _, _, _ = self.run_script([
            response(reflect('TRANSIENT_SELF_PROMPT')), response(finish(True)), response(finish(False))],
            limits=Limits(max_cycles=2, min_call_interval=0))
        self.assertEqual(result['cycles'], 2)
        self.assertEqual(model.requests[-1], [{'role':'user','content':'initial graph'}])

    def test_repeated_reflections_obey_call_and_rate_limits(self):
        now = [0.0]
        def sleep(delay):
            now[0] += delay
        result, model, _, journal, _ = self.run_script(
            [response(reflect(f'Question {index}', identifier=f'r{index}')) for index in range(3)],
            limits=Limits(max_calls=3, max_calls_per_cycle=4, min_call_interval=2),
            clock=lambda:now[0], sleep=sleep)
        self.assertEqual(result['reason'], 'run_call_limit')
        self.assertEqual(len(model.requests), 3)
        self.assertEqual(now[0], 4)
        checkpoint = json.loads((journal.directory/'checkpoint.json').read_text())
        self.assertEqual(checkpoint['messages'][-1]['content'], 'Question 2')

    def test_oversized_reflection_is_queued_but_not_sent_past_input_limit(self):
        result, model, _, _, _ = self.run_script([response(reflect('x'*30000))],
            limits=Limits(max_input_bytes=20000, min_call_interval=0))
        self.assertEqual(result['reason'], 'input_size_limit')
        self.assertEqual(len(model.requests), 1)

    def test_incomplete_reflection_response_is_not_executed(self):
        result, _, events, _, _ = self.run_script([response(reflect(), status='incomplete')])
        self.assertEqual(result['reason'], 'incomplete_response')
        self.assertFalse(any(event['event']=='reflection_queued' for event in events))

    def test_model_can_finish_without_using_reflect(self):
        result, _, events, _, _ = self.run_script([response(finish(False))])
        self.assertEqual(result['reason'], 'model_requested_stop')
        self.assertFalse(any(event['event']=='reflection_queued' for event in events))

    def test_role_configuration_rejects_invalid_values(self):
        for value in (None, 'user', [], ['tool'], [1], [['user']], ['user','user']):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_reflection_roles(value)

    def test_progress_identifies_authorship_and_bounds_prompt_display(self):
        output = io.StringIO()
        Progress(output)({'event':'reflection_queued', 'cycle':1, 'role':'user',
                          'source_call_id':'r1', 'prompt':'x'*2000})
        text = output.getvalue()
        self.assertIn('Self-prompt queued', text)
        self.assertIn('source r1', text)
        self.assertIn('display truncated', text)
        self.assertLess(len(text), 1100)

    @unittest.skipIf(os.geteuid()==0, 'Local mode refuses root')
    def test_cli_rejects_invalid_role_policy_before_creating_state(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)
            (home/'runtime.toml').write_text('reflection_roles=["tool"]\n')
            with patch('sys.stderr', io.StringIO()) as output:
                code=main(['init','--local','--home',str(home)])
            self.assertEqual(code, 1)
            self.assertIn('reflection_roles', output.getvalue())
            self.assertFalse((home/'state/current').exists())

class ReflectionSDKTests(unittest.TestCase):
    def test_sdk_serializes_original_call_ack_and_role_prompt_together(self):
        import httpx
        from openai import OpenAI
        from bootstrap_graph.runtime import OpenAIModel

        requests = []
        prompt = 'Which next action follows from the current evidence?'
        outputs = iter([reflect(prompt), finish(False)])

        def respond(request):
            requests.append(json.loads(request.content))
            call = next(outputs)
            return httpx.Response(200, json={
                'id':f'resp_{len(requests)}', 'object':'response', 'created_at':0,
                'model':'test-model', 'status':'completed',
                'output':[{**call, 'id':f'fc_{len(requests)}', 'status':'completed'}],
                'usage':{'input_tokens':2,'output_tokens':3,'total_tokens':5},
            })

        model = OpenAIModel('test-model', 'dummy-not-a-key')
        model.client.close()
        model.client = OpenAI(api_key='dummy-not-a-key', max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(respond)))
        self.addCleanup(model.client.close)
        with tempfile.TemporaryDirectory() as temp:
            runtime = Runtime(model, MemoryExecutor(), 'fixed instructions', Journal(Path(temp)/'records'),
                              Limits(min_call_interval=0), emit=lambda text:None)
            self.assertEqual(runtime.run()['reason'], 'model_requested_stop')
        second = requests[1]['input']
        origin, ack, inserted = second[-3:]
        self.assertEqual(origin['name'], 'reflect')
        self.assertEqual(json.loads(origin['arguments'])['prompt'], prompt)
        self.assertEqual(ack['call_id'], origin['call_id'])
        self.assertEqual(json.loads(ack['output'])['result']['authored_by'], 'model')
        self.assertEqual(inserted, {'role':'user','content':prompt})
        self.assertEqual(requests[1]['instructions'], 'fixed instructions')
        self.assertFalse(requests[1]['parallel_tool_calls'])
