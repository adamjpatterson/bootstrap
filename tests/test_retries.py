import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
from email.utils import formatdate

import httpx
from openai import APIConnectionError, APITimeoutError, APIStatusError

from bootstrap_graph.retries import RetryPolicy, classify, retry_after
from bootstrap_graph.runtime import Limits
import test_runtime
from graph_script import MemoryExecutor, response, tool, finish


def failure(status=503, header=None, body=None):
    request = httpx.Request("POST", "https://example.test/responses")
    reply = httpx.Response(status, request=request,
                           headers={"Retry-After": header} if header is not None else {})
    return APIStatusError("SECRET_ERROR_TEXT", response=reply, body=body)


class PolicyTests(unittest.TestCase):
    def test_classification(self):
        request = httpx.Request("POST", "https://example.test")
        for error in (APIConnectionError(request=request), APITimeoutError(request=request)):
            self.assertEqual(classify(error), (True, None))
        for status in (408, 409, 429, 500, 503, 599):
            self.assertEqual(classify(failure(status)), (True, status))
        for status in (400, 401, 403, 404, 422, 600):
            self.assertEqual(classify(failure(status)), (False, status))
        self.assertFalse(classify(failure(429, body={"code": "insufficient_quota"}))[0])
        self.assertEqual(classify(RuntimeError("unknown")), (False, None))

    def test_delays_and_headers(self):
        policy = RetryPolicy(retry_initial_delay=2, retry_max_delay=8).validate()
        self.assertEqual([policy.delay(n, 1) for n in (1, 2, 3, 4, 10000)], [2, 4, 8, 8, 8])
        self.assertEqual(policy.delay(1, 0), 1)
        self.assertEqual(policy.delay(1, 0, 40), 40)
        self.assertEqual(retry_after(failure(header="12.5"), 100), 12.5)
        self.assertEqual(retry_after(failure(header=formatdate(120, usegmt=True)), 100), 20)
        self.assertEqual(retry_after(failure(header=formatdate(80, usegmt=True)), 100), 0)
        for header in (None, "bad date", "nan", "inf", "-1"):
            self.assertIsNone(retry_after(failure(header=header), 100))

    def test_validation(self):
        for value in (-1, True, 1.5, "2"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                RetryPolicy(api_retries=value).validate()
        for field in ("retry_initial_delay", "retry_max_delay"):
            for value in (0, -1, True, float("nan"), float("inf"), "1"):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    RetryPolicy(**{field: value}).validate()
        with self.assertRaises(ValueError):
            RetryPolicy(retry_initial_delay=5, retry_max_delay=2).validate()
        self.assertEqual(RetryPolicy(api_retries=0).validate().api_retries, 0)


class RetryRuntimeTests(unittest.TestCase):
    run_script = test_runtime.RuntimeTests.run_script

    def execute(self, responses, **kwargs):
        self.now = 0
        self.waits = []
        def sleep(seconds):
            self.waits.append(seconds)
            self.now += seconds
        return self.run_script(responses, clock=lambda: self.now, sleep=sleep,
                               random_value=lambda: 1, wall_clock=lambda: 100, **kwargs)

    def test_same_request_and_completed_tools_not_replayed(self):
        executor = MemoryExecutor()
        result, model, events, _ = self.execute([
            response(tool("shell", {"command": "check"})), failure(), response(finish(False))],
            executor=executor, limits=Limits(max_cycles=16, min_call_interval=2))
        self.assertEqual(result["calls"], 3)
        self.assertEqual(executor.shell_calls, 1)
        self.assertEqual(model.requests[1], model.requests[2])
        self.assertEqual(self.waits, [2, 2])
        self.assertEqual(sum(e["event"] == "api_retry_scheduled" for e in events), 1)
        self.assertNotIn("SECRET_ERROR_TEXT", json.dumps(events))

    def test_exhaustion_preserves_conversation(self):
        result, model, events, journal = self.execute([failure(), failure(), failure()],
                                                      limits=Limits(max_cycles=16, min_call_interval=0))
        self.assertEqual(result["reason"], "api_error")
        self.assertEqual(result["calls"], 3)
        self.assertEqual(self.waits, [1, 2])
        self.assertTrue(all(request == model.requests[0] for request in model.requests))
        saved = json.loads((journal.directory / "checkpoint.json").read_text())
        self.assertEqual(saved["messages"], model.requests[0])
        self.assertEqual(saved["status"], "paused")

    def test_no_retry_for_permanent_failure_or_disabled_policy(self):
        for error, policy in ((failure(401), RetryPolicy()), (failure(), RetryPolicy(api_retries=0))):
            result, _, events, _ = self.execute([error], retry_policy=policy)
            self.assertEqual(result["calls"], 1)
            self.assertEqual(result["reason"], "api_error")
            self.assertFalse(any(e["event"] == "api_retry_scheduled" for e in events))
            self.assertEqual(self.waits, [])

    def test_attempts_respect_both_call_limits(self):
        for limits, reason in ((Limits(max_calls=1), "run_call_limit"),
                               (Limits(max_calls_per_cycle=1), "cycle_call_limit")):
            result, _, events, _ = self.execute([failure()], limits=limits)
            self.assertEqual(result["reason"], reason)
            self.assertEqual(result["calls"], 1)
            self.assertEqual(self.waits, [])
            self.assertEqual(sum(e['event']=='api_request' for e in events),1)

    def test_retry_after_and_reset_after_success(self):
        result, _, _, _ = self.execute([
            failure(header="40"), response(tool("read_state", {})),
            failure(), response(finish(False))], limits=Limits(max_cycles=16, min_call_interval=0),
            retry_policy=RetryPolicy(api_retries=1))
        self.assertEqual(result["reason"], "model_requested_stop")
        self.assertEqual(self.waits, [40, 1])

    def test_real_sdk_transport_has_no_hidden_retries(self):
        from bootstrap_graph.runtime import OpenAIModel
        from openai import OpenAI
        requests = []
        def handle(request):
            requests.append(json.loads(request.content))
            if len(requests) == 1:
                return httpx.Response(503, json={"error": {"message": "temporary"}})
            return httpx.Response(200, json={"id": "resp_test", "object": "response",
                "created_at": 0, "model": "test-model", "status": "completed",
                "output": [finish(False)], "usage": {"input_tokens": 1,
                "output_tokens": 1, "total_tokens": 2}})
        model = OpenAIModel("test-model", "dummy")
        self.assertEqual(model.client.max_retries, 0)
        model.client.close()
        model.client = OpenAI(api_key="dummy", max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(handle)))
        self.addCleanup(model.client.close)
        # Use the real SDK adapter with a fake HTTP transport; no network or credit.
        with tempfile.TemporaryDirectory() as temp:
            from bootstrap_graph.runtime import Journal
            from bootstrap_graph.graph_runtime import GraphRuntime as Runtime
            journal = Journal(Path(temp)/"records")
            result = Runtime(model, MemoryExecutor(), "fixed", journal,
                             Limits(max_cycles=16,min_call_interval=0), sleep=lambda _: None,
                             emit=lambda _: None,instance_home=Path(temp)).run()
            events = [json.loads(line) for line in journal.path.read_text().splitlines()]
        self.assertEqual(result["calls"], 2)
        self.assertEqual(result["reason"], "model_requested_stop")
        self.assertEqual(requests[0], requests[1])
        self.assertEqual(len([e for e in events if e["event"] == "api_request"]), len(requests))
        self.assertEqual([e["request"] for e in events if e["event"] == "api_request"], requests)

    def test_verbose_retry_progress(self):
        from bootstrap_graph.progress import Progress
        output = io.StringIO()
        progress = Progress(output)
        progress({"event": "api_retry_scheduled", "cycle": 1, "retry": 2, "delay_seconds": 3.5})
        self.assertIn("API retry 2 scheduled", output.getvalue())
        self.assertIn("3.50s", output.getvalue())

    def test_cli_rejects_invalid_retry_settings_before_api(self):
        from bootstrap_graph.cli import main
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)/"runtime.toml"
            for setting in ("api_retries = -1", "retry_initial_delay = 0", "retry_max_delay = false"):
                config.write_text(setting)
                output = io.StringIO()
                with patch("sys.stderr", output), patch("bootstrap_graph.cli.OpenAIModel") as client:
                    code = main(["inspect", "--local", "--home", temp, "--config", str(config)])
                self.assertEqual(code, 1, output.getvalue())
                client.assert_not_called()
                self.assertIn(setting.split(" =")[0], output.getvalue())

    def test_cli_passes_retry_configuration_to_host(self):
        from bootstrap_graph.cli import main
        with tempfile.TemporaryDirectory() as temp:
            config = Path(temp)/"runtime.toml"
            config.write_text('model = "test-model"\nexecution_protocol = "graph"\napi_retries = 0\n'
                              'retry_initial_delay = 3.0\nretry_max_delay = 5.0\n')
            args = ["--local", "--home", temp]
            with patch("sys.stdout", io.StringIO()), patch("sys.stderr", io.StringIO()):
                self.assertEqual(main(["init", *args]), 0)
                model = test_runtime.ScriptedModel([failure()])
                with patch.dict("os.environ", {"OPENAI_API_KEY": "dummy"}), \
                     patch("bootstrap_graph.cli.OpenAIModel", return_value=model):
                    self.assertEqual(main(["run", *args]), 2)
            self.assertEqual(len(model.requests), 1)
            records = list((Path(temp)/"records").glob("*/events.jsonl"))
            events = [json.loads(line) for line in records[0].read_text().splitlines()]
            configured = next(e['config'] for e in events if e['event']=='configuration')
            self.assertEqual({name:configured[name] for name in ('api_retries','retry_initial_delay','retry_max_delay')},
                {'api_retries':0,'retry_initial_delay':3.0,'retry_max_delay':5.0})
