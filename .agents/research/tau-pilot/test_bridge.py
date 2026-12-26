"""Offline tests using the real pinned tau-bench environment and scorer.

Set TAU_BENCH_SOURCE to a clean checkout at bridge.TAU_COMMIT. No credentials
or provider requests are needed. The actual customer class is tested with a
scripted completion callable; network connections are prohibited.
"""
import copy
from dataclasses import asdict
import json
import os
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
source = Path(os.environ["TAU_BENCH_SOURCE"]).resolve()
sys.path.insert(0, str(source))
from bridge import (Action, Episode, EpisodeClosed, EnvironmentFailure, InvalidAction,
                    MeteredCompletion, UsageLedger, parse_action, source_manifest)

# Fail closed even if a test accidentally leaves a real client in place.
network_guard = patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden in offline checks"))
network_guard.start()
from tau_bench.envs.base import Env
from tau_bench.envs.retail.env import MockRetailDomainEnv
from tau_bench.envs.user import LLMUserSimulationEnv
from tau_bench.types import Action as TauAction, Task


class Customer:
    def reset(self, instruction):
        self.private_instruction = instruction
        return "Please update my record."

    def step(self, message):
        return "###STOP###"

    def get_total_cost(self):
        return 0


class SetValue:
    @staticmethod
    def get_info():
        return {"function": {"name": "set_value", "description": "Set a record value.",
                              "parameters": {"type": "object", "properties": {"value": {"type": "integer"}},
                                             "required": ["value"]}}}

    @staticmethod
    def invoke(data, value):
        data["value"] = value
        return "Updated."


def tiny_env(*, outputs=None):
    hidden = Task(user_id="HIDDEN_USER", instruction="HIDDEN_CUSTOMER_INSTRUCTION",
                  actions=[TauAction(name="set_value", kwargs={"value": 7})],
                  outputs=["HIDDEN_EXPECTED_OUTPUT"] if outputs is None else outputs)
    with patch("tau_bench.envs.base.load_user", return_value=Customer()):
        return Env(data_load_func=lambda: {"value": 0}, tools=[SetValue], tasks=[hidden],
                   wiki="PUBLIC_POLICY", rules=[], user_strategy="llm", user_model="scripted",
                   task_index=0)


class BridgeChecks(unittest.TestCase):
    def test_source_identity(self):
        manifest = source_manifest(source)
        self.assertGreater(len(manifest["files_sha256"]), 30)
        self.assertEqual(manifest["model_calls"], 0)

    def test_allowlist_excludes_task_and_reward_metadata(self):
        env = tiny_env()
        episode = Episode(env, TauAction)
        opening = episode.start(0)
        # The upstream object really contains the sensitive data we exclude.
        self.assertEqual(env.task.instruction, "HIDDEN_CUSTOMER_INSTRUCTION")
        result = episode.step(Action("set_value", {"value": 7}))
        public = json.dumps([episode.public_context(), asdict(opening), asdict(result)])
        for secret in ("HIDDEN_CUSTOMER_INSTRUCTION", "HIDDEN_USER", "HIDDEN_EXPECTED_OUTPUT", "gt_data_hash", "reward_info"):
            self.assertNotIn(secret, public)
        self.assertEqual(set(asdict(result)), {"observation", "source", "done"})

    def test_defensive_copy_of_public_schemas(self):
        episode = Episode(tiny_env(), TauAction)
        episode.public_context()["actions"][0]["parameters"]["required"].clear()
        episode.start(0)
        with self.assertRaises(InvalidAction):
            episode.step(Action("set_value", {}))
        self.assertEqual(episode.outcome()["environment_actions"], 0)

    def test_exactly_one_shared_action_and_unchanged_official_scoring(self):
        env = tiny_env(outputs=["receipt"])
        episode = Episode(env, TauAction)
        episode.start(0)
        episode.step(parse_action('{"name":"set_value","arguments":{"value":7}}'))
        # Env.step itself invokes its own scorer at customer termination.
        with patch.object(env, "calculate_reward", wraps=env.calculate_reward) as scorer:
            final = episode.step(Action("respond", {"content": "Your receipt."}))
            scorer.assert_called_once_with()
        self.assertTrue(final.done)
        self.assertEqual(episode.outcome(), {"termination": "terminal", "environment_actions": 2,
                                            "official_reward": 1.0, "success": True})
        with self.assertRaises(EpisodeClosed):
            episode.step(Action("set_value", {"value": 8}))

    def test_official_failure_is_not_replaced_by_self_declared_success(self):
        episode = Episode(tiny_env(outputs=[]), TauAction)
        episode.start(0)
        episode.step(Action("respond", {"content": "Successfully finished!"}))
        self.assertEqual(episode.outcome()["official_reward"], 0)
        self.assertFalse(episode.outcome()["success"])

    def test_required_output_is_scored_by_upstream(self):
        episode = Episode(tiny_env(outputs=["receipt"]), TauAction)
        episode.start(0)
        episode.step(Action("set_value", {"value": 7}))
        episode.step(Action("respond", {"content": "Done."}))
        self.assertEqual(episode.outcome()["official_reward"], 0)

    def test_invalid_actions_never_reach_environment(self):
        for action in (Action("shell", {"command": "whoami"}), Action("set_value", {}),
                       Action("set_value", {"value": "7"}), Action("set_value", {"value": True}),
                       Action("set_value", {"value": 7, "task": "leak"})):
            with self.subTest(action=action):
                env = tiny_env()
                episode = Episode(env, TauAction)
                episode.start(0)
                with patch.object(env, "step", wraps=env.step) as step:
                    with self.assertRaises(InvalidAction):
                        episode.step(action)
                    step.assert_not_called()
                self.assertEqual(episode.outcome()["environment_actions"], 0)

    def test_batch_extra_fields_duplicates_and_nonfinite_json_rejected(self):
        for body in ('[]', '[{"name":"respond","arguments":{}}]',
                     '{"name":"respond","arguments":{},"reason":"extra"}',
                     '{"name":"a","name":"b","arguments":{}}',
                     '{"name":"a","arguments":{"x":1,"x":2}}',
                     '{"name":"a","arguments":{"x":NaN}}',
                     '{"name":"a","arguments":{"x":1e999}}',
                     '```json\n{}\n```'):
            with self.subTest(body=body), self.assertRaises(InvalidAction):
                parse_action(body)

    def test_failed_execution_is_not_retryable_and_error_text_is_private(self):
        env = tiny_env()
        episode = Episode(env, TauAction)
        episode.start(0)
        with patch.object(env, "step", side_effect=RuntimeError("HIDDEN_TASK_ON_FAILURE")):
            with self.assertRaises(EnvironmentFailure) as caught:
                episode.step(Action("set_value", {"value": 7}))
        self.assertNotIn("HIDDEN_TASK", str(caught.exception))
        self.assertEqual(episode.outcome()["environment_actions"], 1)
        with self.assertRaises(EpisodeClosed):
            episode.step(Action("set_value", {"value": 7}))

    def test_early_stop_has_no_invented_official_reward(self):
        episode = Episode(tiny_env(), TauAction)
        episode.start(0)
        episode.stop()
        self.assertIsNone(episode.outcome()["official_reward"])
        self.assertFalse(episode.outcome()["success"])

    def test_action_limit_and_no_double_reset(self):
        episode = Episode(tiny_env(), TauAction, max_actions=1)
        episode.start(0)
        with self.assertRaises(EpisodeClosed):
            episode.start(0)
        episode.step(Action("set_value", {"value": 7}))
        with self.assertRaises(EpisodeClosed):
            episode.step(Action("respond", {"content": "receipt"}))
        self.assertEqual(episode.outcome()["termination"], "action_limit")

    def test_real_retail_readonly_action(self):
        with patch("tau_bench.envs.base.load_user", return_value=Customer()):
            env = MockRetailDomainEnv(task_index=0, task_split="dev")
        episode = Episode(env, TauAction)
        before = env.get_data_hash()
        view = episode.start(0)
        result = episode.step(Action("list_all_product_types", {}))
        self.assertEqual(env.get_data_hash(), before)
        self.assertEqual(result.source, "list_all_product_types")
        self.assertFalse(result.done)
        self.assertIn("respond", [tool["name"] for tool in episode.public_context()["actions"]])
        self.assertNotIn(env.task.instruction, json.dumps(asdict(view)))


class UsageChecks(unittest.TestCase):
    def test_accumulates_agent_and_customer_including_customer_constructor(self):
        ledger = UsageLedger()
        def completion(**kwargs):
            message = SimpleNamespace(content="A customer message", model_dump=lambda: {"role": "assistant", "content": "A customer message"})
            return SimpleNamespace(choices=[SimpleNamespace(message=message)],
                                   usage={"prompt_tokens": 100, "completion_tokens": 20,
                                          "prompt_tokens_details": {"cached_tokens": 40}},
                                   _hidden_params={"response_cost": 0.01})
        metered = MeteredCompletion(completion, ledger, "customer")
        with patch("tau_bench.envs.user.completion", metered):
            user = LLMUserSimulationEnv("scripted", "openai")  # setup call
            user.reset("hidden instruction")
            user.step("Hello")
        self.assertEqual(user.get_total_cost(), 0.01)  # Demonstrates upstream last-call behavior.
        total = ledger.totals("customer")
        self.assertEqual(total["attempts"], 3)
        self.assertEqual(total["measured_input_tokens"], 300)
        self.assertEqual(total["measured_output_tokens"], 60)
        self.assertEqual(total["measured_cached_input_tokens"], 120)
        self.assertEqual(total["reported_cost_usd"], "0.03")
        agent = MeteredCompletion(lambda: {"usage": {"input_tokens": 30, "output_tokens": 5,
                                                    "input_tokens_details": {"cached_tokens": 10}}}, ledger, "agent")
        agent()
        self.assertEqual(ledger.totals("agent")["measured_input_tokens"], 30)
        self.assertIsNone(ledger.totals("agent")["reported_cost_usd"])

    def test_unknown_cache_and_failed_usage_are_not_known_zero(self):
        ledger = UsageLedger()
        MeteredCompletion(lambda: {"usage": {"input_tokens": 10, "output_tokens": 2}}, ledger, "agent")()
        bad = MeteredCompletion(lambda: (_ for _ in ()).throw(RuntimeError("Provider error")), ledger, "customer")
        with self.assertRaises(RuntimeError):
            bad()
        self.assertEqual(ledger.totals("agent")["unknown_cache_attempts"], 1)
        self.assertEqual(ledger.totals("customer")["unmeasured_attempts"], 1)
        self.assertIsNone(ledger.totals("customer")["reported_cost_usd"])

    def test_accounting_rejects_duplicates_negative_and_double_completion(self):
        ledger = UsageLedger()
        row = ledger.begin("agent", "1")
        with self.assertRaises(ValueError):
            ledger.begin("agent", "1")
        for usage in ({"input_tokens": -1, "output_tokens": 2},
                      {"input_tokens": True, "output_tokens": 2},
                      {"input_tokens": 1, "output_tokens": 2, "input_tokens_details": {"cached_tokens": 3}}):
            with self.assertRaises(ValueError):
                ledger.complete(row, {"usage": usage})
        ledger.complete(row, {"usage": {"input_tokens": 10, "output_tokens": 2}})
        with self.assertRaises(ValueError):
            ledger.complete(row, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
