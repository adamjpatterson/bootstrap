import copy
import json
import tempfile
import unittest
from pathlib import Path

from bootstrap_graph.runtime import Journal, Limits, OpenAIModel, Runtime
from bootstrap_graph.tools import TOOLS


class RequestModel:
    model = "test-model"
    reasoning_effort = None
    prepare_request = OpenAIModel.prepare_request

    def respond_request(self, request):
        return self.respond(request["instructions"], request["input"], request["tools"],
                            request["max_output_tokens"])


class ScriptedModel(RequestModel):
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []
    def respond(self, instructions, messages, tools, max_output_tokens):
        self.requests.append(copy.deepcopy(messages))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


class MemoryExecutor:
    def __init__(self):
        self.state = {"revision": "r0", "graph": "initial graph"}
        self.shell_calls = 0
    def call(self, name, args=None):
        if name == "update_state":
            self.state = {"revision": "r1", "graph": args["graph_turtle"]}
        if name == "shell":
            self.shell_calls += 1
            return {"stdout": "TRANSIENT_TOOL_RESULT"}
        return copy.deepcopy(self.state)


def tool(name, args, identifier='t1'):
    return {"type": "function_call", "name": name, "arguments": json.dumps(args), "call_id": identifier}


def response(*output, status='completed'):
    return {"status": status, "output": list(output), "usage": {"total_tokens": 17}}


def finish(continue_running=True):
    return tool('finish_cycle', {"summary": "done", "continue_running": continue_running})


class RuntimeTests(unittest.TestCase):
    def run_script(self, responses, executor=None, **kwargs):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        journal = Journal(Path(temp.name) / 'run')
        model = ScriptedModel(responses)
        runtime = Runtime(model, executor or MemoryExecutor(), 'fixed instructions', journal,
                          emit=lambda text: None, **kwargs)
        result = runtime.run()
        events = [json.loads(line) for line in journal.path.read_text().splitlines()]
        return result, model, events, journal

    def test_fresh_cycle_uses_revised_graph_and_drops_transient_history(self):
        update = tool('update_state', {"graph_turtle": "new graph"})
        reasoning = {"type": "reasoning", "id": "rs_1", "encrypted_content": "opaque", "summary": []}
        message = {"type": "message", "role": "assistant", "phase": "commentary",
                   "content": [{"type": "output_text", "text": "temporary account"}]}
        result, model, events, _ = self.run_script([
            response(reasoning, message, tool('shell', {"command": "inspect"})),
            response(update), response(finish(False)),
        ], limits=Limits(max_cycles=2, min_call_interval=0))
        self.assertEqual(result['cycles'], 2)
        self.assertIn(reasoning, model.requests[1])
        self.assertIn(message, model.requests[1])
        self.assertIn('TRANSIENT_TOOL_RESULT', json.dumps(model.requests[1]))
        self.assertEqual(model.requests[-1][0], {'role': 'user', 'content': 'new graph'})
        self.assertEqual(json.loads(model.requests[-1][1]['content'])['type'], 'graph_revision')
        self.assertEqual(len(model.requests[-1]), 2)
        self.assertEqual(result['reason'], 'model_requested_stop')

    def test_multiple_tools_do_not_restart_until_finish(self):
        result, model, _, _ = self.run_script([
            response(tool('shell', {"command": "one"})),
            response(tool('shell', {"command": "two"})), response(finish()),
        ], limits=Limits(min_call_interval=0))
        self.assertEqual(len(model.requests), 3)
        self.assertEqual(result['cycles'], 1)

    def test_limits_pause_and_retain_transcript(self):
        result, model, _, journal = self.run_script(
            [response(tool('shell', {"command": "one"}))],
            limits=Limits(max_calls_per_cycle=1, min_call_interval=0))
        self.assertEqual(result['reason'], 'cycle_call_limit')
        self.assertIn('TRANSIENT_TOOL_RESULT', (journal.directory / 'checkpoint.json').read_text())
        self.assertEqual(len(model.requests), 1)

    def test_run_call_limit_spans_cycles(self):
        result, model, _, _ = self.run_script([response(finish())],
            limits=Limits(max_cycles=2, max_calls=1, min_call_interval=0))
        self.assertEqual(result['reason'], 'run_call_limit')
        self.assertEqual(len(model.requests), 1)

    def test_interval_applies_to_every_model_call(self):
        now = [0.0]
        def sleep(delay):
            now[0] += delay
        result, model, _, _ = self.run_script([
            response(tool('shell', {"command": "one"})), response(finish()), response(finish(False)),
        ], limits=Limits(max_cycles=2, min_call_interval=3), clock=lambda: now[0], sleep=sleep)
        self.assertEqual(now[0], 6)
        self.assertEqual(result['calls'], 3)

    def test_plain_answer_pauses_instead_of_silently_restarting(self):
        result, _, _, _ = self.run_script([response()])
        self.assertEqual(result['reason'], 'response_without_finish_cycle')

    def test_incomplete_response_does_not_execute_partial_tools(self):
        executor = MemoryExecutor()
        result, _, _, _ = self.run_script([response(tool('shell', {"command": "one"}), status='incomplete')], executor)
        self.assertEqual(result['reason'], 'incomplete_response')
        self.assertEqual(executor.shell_calls, 0)

    def test_api_failure_is_not_retried_or_logged_verbatim(self):
        result, model, events, _ = self.run_script([RuntimeError('secret credential')])
        self.assertEqual(result['reason'], 'api_error')
        self.assertEqual(len(model.requests), 1)
        self.assertNotIn('secret credential', json.dumps(events))

    def test_human_timeout_is_returned_without_automatic_retention(self):
        result, model, _, _ = self.run_script([
            response(tool('ask_human', {"question": "Which task?"})), response(finish(False)),
        ], human=lambda q,t: {"status": "timeout", "answer": None}, limits=Limits(min_call_interval=0))
        self.assertIn('timeout', json.dumps(model.requests[1]))

    def test_malformed_tool_arguments_are_returned_as_errors(self):
        malformed = tool('shell', {})
        malformed['arguments'] = 'not JSON'
        result, model, _, _ = self.run_script([response(malformed), response(finish(False))], limits=Limits(min_call_interval=0))
        self.assertFalse(json.loads(model.requests[1][-1]['output'])['ok'])

    def test_input_size_limit_prevents_request(self):
        result, model, _, _ = self.run_script([], limits=Limits(max_input_bytes=1))
        self.assertEqual(result['reason'], 'input_size_limit')
        self.assertEqual(len(model.requests), 0)

    def test_invalid_limits_rejected(self):
        for args in ({'max_calls': 0}, {'max_cycles': -1}, {'max_calls': True}, {'min_call_interval': -1}, {'min_call_interval': float('nan')}, {'human_timeout': float('inf')}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                Limits(**args).validate()

    def test_tools_have_closed_strict_schemas(self):
        for spec in TOOLS:
            self.assertEqual(set(spec['parameters']['required']), set(spec['parameters']['properties']))
            self.assertFalse(spec['parameters']['additionalProperties'])

    def test_tool_schemas_have_no_bootstrap_argument(self):
        for tool in TOOLS:
            self.assertNotIn('seed', tool['parameters']['properties'])
            self.assertNotIn('seed', tool['parameters']['required'])
