"""Offline checker, fixture and continuation-contract gates. No model calls."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from adapters import Adapter, Q, X, CLAUSES, COMMON
from bridge import View, InvalidAction
from checker import cases, evaluate
from fixture import public_files, STAGES
from reference import solution
from responses import public_outputs


def ordinary(name='read_file', arguments=None):
    return 'Directive: execute\n---BOOTSTRAP-BODY---\n' + json.dumps({'name': name, 'arguments': arguments or {'path': 'README.md'}})


def gep(action=True):
    fields = 'x:Round x:directive x:execute ; x:action "benchmark" ; x:result q:Result .' if action else 'x:Round x:directive x:continue .'
    return 'Edit: set\nq:Saved rdfs:comment "A retained qualification." .\n' + fields + '\n---BOOTSTRAP-BODY---\n' + (json.dumps({'name': 'read_file', 'arguments': {'path': 'README.md'}}) if action else '')


class AdapterTests(unittest.TestCase):
    def test_snapshots_do_not_change_when_history_changes(self):
        for condition in ('transcript', 'hybrid'):
            a = Adapter(condition);before = a.snapshot();saved = json.loads(json.dumps(before))
            a.accept(a.propose(ordinary()), {'text': 'new-result'})
            self.assertEqual(before, saved)

    def test_phase_selection_retains_commentary_but_only_executes_final(self):
        response = {'output': [
            {'type': 'message', 'phase': 'commentary', 'content': [{'type': 'output_text', 'text': ordinary('shell', {'command': 'do-not-execute'})}]},
            {'type': 'reasoning'},
            {'type': 'message', 'phase': 'final_answer', 'content': [{'type': 'output_text', 'text': ordinary()}]},
        ]}
        messages, text, selection = public_outputs(response)
        self.assertEqual(selection, 'final_answer')
        a = Adapter('transcript');proposal = a.propose(text)
        self.assertEqual(proposal.action.name, 'read_file')
        a.accept(proposal, {'text': 'actual-result'}, messages)
        self.assertEqual(a.history[-3:-1], messages)
        self.assertEqual(a.history[-3]['phase'], 'commentary')
        self.assertEqual(a.history[-2]['phase'], 'final_answer')
        messages, text, selection = public_outputs({'output': response['output'][:1]})
        self.assertEqual(text, '')
        self.assertEqual(selection, 'ambiguous_or_no_final')

    def test_shared_common_instructions_and_workflow(self):
        adapters = [Adapter(c) for c in ('transcript', 'hybrid', 'graph')]
        self.assertEqual(len({a.common for a in adapters}), 1)
        self.assertEqual(adapters[1].engine.graph, adapters[2].engine.graph)
        for a in adapters:
            encoded = json.dumps(a.messages(), ensure_ascii=False)
            for _, clause in CLAUSES:
                self.assertEqual(encoded.count(clause), 1)

    def test_transcript_retains_results_and_new_stage(self):
        a = Adapter('transcript');p = a.propose(ordinary())
        a.accept(p, {'text': 'unique-result'})
        a.observe_stage(2)
        self.assertIn('unique-result', json.dumps(a.messages()))
        self.assertEqual(STAGES[1], json.loads(a.messages()[-1]['content'])['request'])

    def test_hybrid_checkpoint_discards_history_and_preserves_graph(self):
        a = Adapter('hybrid');p = a.propose(ordinary())
        a.accept(p, {'text': 'unique-result'})
        a.require_checkpoint()
        a.accept(a.propose(gep(False)))
        self.assertEqual(a.history, [])
        self.assertNotIn('unique-result', json.dumps(a.messages()))
        self.assertIn('A retained qualification.', a.engine.graph)
        a.observe_stage(2)
        self.assertEqual(STAGES[1], json.loads(a.history[-1]['content'])['request'])

    def test_graph_records_request_and_result_then_has_no_history(self):
        a = Adapter('graph');p = a.propose(gep())
        a.accept(p, {'text': 'unique-result'})
        content = a.messages()[0]['content']
        self.assertIn('unique-result', content)
        self.assertIn('read_file', content)
        self.assertEqual(a.history, [])

    def test_reject_preserves_working_transcript_and_old_graph(self):
        a = Adapter('hybrid');old = a.engine.graph
        a.accept(a.propose(ordinary()), {'text': 'retain-until-valid'})
        with self.assertRaises((ValueError, SyntaxError)):
            a.propose('Edit: set\ninvalid\n---BOOTSTRAP-BODY---\n')
        a.reject('bad-frame')
        self.assertEqual(a.engine.graph, old)
        self.assertIn('retain-until-valid', json.dumps(a.messages()))

    def test_revision_binding_and_checkpoint_action_rejection(self):
        a = Adapter('hybrid');p = a.propose(gep(False))
        a.engine.graph += '\n'
        with self.assertRaises(InvalidAction):a.accept(p)
        with self.assertRaises(InvalidAction):a.propose(gep(True))


class CheckerTests(unittest.TestCase):
    def probe(self, directory, request):
        completed = subprocess.run([sys.executable, '-I', str(Path(__file__).with_name('probe.py')), str(directory)],
                                   input=json.dumps(request), text=True, capture_output=True, timeout=10)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return json.loads(completed.stdout)

    def materialize(self, directory, files):
        for name, text in files.items():
            p = directory / name;p.parent.mkdir(parents=True, exist_ok=True);p.write_text(text)

    def test_reference_passes_each_stage(self):
        for stage in (1, 2, 3):
            with tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp);self.materialize(directory, solution(stage))
                for case in cases(stage):
                    with self.subTest(stage=stage, case=case['name']):
                        self.assertTrue(evaluate(case, self.probe(directory, case['request'])))

    def test_original_fails_targeted_repairs_but_independent_path_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp);self.materialize(directory, public_files())
            results = {c['name']: evaluate(c, self.probe(directory, c['request'])) for c in cases(1)}
            self.assertFalse(results['all_falsy_values'])
            self.assertFalse(results['ancestor_chain'])
            self.assertFalse(results['indirect_cycle_despite_override'])
            self.assertTrue(results['inspect_cycle_without_resolution'])

    def test_checker_rejects_tempting_mutants(self):
        mutations = [
            ('truthy_merge', 1, 'if value is None:', 'if not value:', ['all_falsy_values']),
            ('no_cycle_check', 1, 'raise ValueError("Profile cycle")', 'return []', ['indirect_cycle_despite_override']),
            ('wrong_precedence', 1, 'list(reversed(chain))', 'chain', ['ancestor_chain']),
            ('redaction_missing', 3, 'values["token"] = "<redacted>"', 'pass', ['export_redaction_\'sensitive-token\'']),
        ]
        for name, stage, old, new, targets in mutations:
            files = solution(stage);module = 'exporter.py' if name == 'redaction_missing' else 'resolver.py'
            self.assertIn(old, files[module]);files[module] = files[module].replace(old, new)
            with tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp);self.materialize(directory, files)
                checked = 0
                for case in cases(stage):
                    if case['name'] in targets:
                        checked += 1
                        self.assertFalse(evaluate(case, self.probe(directory, case['request'])), name)
                self.assertEqual(checked, len(targets))

    def test_checker_does_not_equate_false_and_zero(self):
        case = next(c for c in cases(1) if c['name'] == 'all_falsy_values')
        wrong = dict(case['expected']);wrong['enabled'] = 0
        self.assertFalse(evaluate(case, {'ok': True, 'result': {'value': wrong, 'inputs_unchanged': True}}))


if __name__ == '__main__':
    unittest.main()
