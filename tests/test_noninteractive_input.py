"""Direct CLI human-input policy, independent of terminal capabilities."""
import unittest
from bootstrap_graph.human import ask_human


class NoninteractiveInputTests(unittest.TestCase):
    def test_does_not_touch_streams_or_wait(self):
        class UnusableStream:
            def __getattr__(self, name):
                raise AssertionError("Terminal access is forbidden")
        for timeout in (0, 10):
            self.assertEqual(ask_human("Question", timeout, stdin=UnusableStream(), stdout=UnusableStream()),
                             {"status": "unavailable", "answer": None})
