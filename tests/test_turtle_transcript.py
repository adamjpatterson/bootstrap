"""Protocol semantics and exact source preservation; no provider or shell calls."""
import unittest

from rdflib import Graph, Literal, Namespace
from rdflib.compare import isomorphic

from bootstrap_graph.turtle_transcript import append_source, comment_block, parse_source, prepare, response_submission, _payload

Q = Namespace('urn:test:')
SEED = '@prefix q: <urn:test:> .\nq:Task q:status "working" .\n'


def command(body='printf hello\n', label='c1', action='shell', marker='END_C1', strip=False):
    return f'# command {label} {action} boundary={marker}' + (' final=strip' if strip else '') + '\n' + ''.join(
        '# ' + line + '\n' for line in body.removesuffix('\n').split('\n')) + f'# {marker}\n'


class TranscriptParsingTests(unittest.TestCase):
    def test_response_selection_keeps_public_commentary_out_of_execution(self):
        def message(text, phase):
            return {'type':'message','role':'assistant','phase':phase,
                    'content':[{'type':'output_text','text':text}]}
        response = {'output':[{'type':'reasoning'},message('intermediate','commentary'),
                              message(command(),'final_answer')]}
        text, commentary = response_submission(response)
        self.assertEqual(text, command())
        self.assertEqual(commentary, ['intermediate'])
        with self.assertRaises(ValueError):
            response_submission({'output':[message(command(),'final_answer'),message(command(),'final_answer')]})

    def test_append_keeps_prefix_byte_for_byte(self):
        source = SEED + '# previous result, no final newline'
        fragment = 'q:Finding q:text "A finding" .\n' + command()
        proposed = prepare(source, fragment)
        self.assertTrue(proposed.source.startswith(source))
        self.assertEqual(proposed.source, append_source(source, fragment))
        self.assertEqual(proposed.command.body, 'printf hello\n')
        self.assertEqual(proposed.directive, 'append')

    def test_two_successive_commands_and_intermediate_graph(self):
        first = prepare(SEED, command('ls project/\n'))
        observed = append_source(first.source, comment_block('stdout', 'c1', 'README.md\nresolver.py\n'))
        second = prepare(observed, 'q:Layout q:file "resolver.py" .\n' + command('cat project/resolver.py\n', label='c2'))
        self.assertTrue(second.source.startswith(observed))
        self.assertEqual(second.command.label, 'c2')
        self.assertIn((Q.Layout, Q.file, Literal('resolver.py')), parse_source(second.source).graph)

    def test_remove_old_status_and_add_new_at_consolidation(self):
        source = SEED + command()
        source = append_source(source, comment_block('stdout', 'c1', 'hello'))
        update = ('# prune boundary=END_PRUNE\n# q:Task q:status "working" .\n# END_PRUNE\n'
                  'q:Task q:status "complete" .\n# consolidate\n')
        result = prepare(source, update)
        graph = parse_source(result.source).graph
        self.assertEqual(set(graph.objects(Q.Task, Q.status)), {Literal('complete')})
        self.assertEqual(result.pruned, 1)
        self.assertNotIn('# command', result.source)
        self.assertNotIn('# stdout', result.source)

    def test_ordinary_addition_does_not_replace_values(self):
        graph = parse_source(prepare(SEED, 'q:Task q:status "complete" .').source).graph
        self.assertEqual(set(graph.objects(Q.Task, Q.status)), {Literal('working'), Literal('complete')})

    def test_private_fields_quotes_backslashes_and_indentation(self):
        body = 'class Example {\n  #value = "a\\b";\n}\nconsole.log(`quoted "text"`);\n'
        result = prepare(SEED, command(body, action='javascript'), actions=('javascript',))
        self.assertEqual(result.command.body, body)

    def test_payload_can_contain_other_controls(self):
        body = '# consolidate\n# result c9\necho "END_OTHER"\n'
        result = prepare(SEED, command(body))
        self.assertEqual(result.directive, 'append')
        self.assertEqual(result.command.body, body)

    def test_long_literals_are_not_controls_for_both_quote_styles(self):
        for quote in ('"""', "'''"):
            fragment = f'q:Note q:text {quote}literal\n# consolidate\n# result c1\n{quote} .\n'
            result = prepare(SEED, fragment)
            self.assertEqual(result.directive, 'append')
            self.assertIsNone(result.command)
            self.assertIn('# consolidate', str(next(parse_source(result.source).graph.objects(Q.Note, Q.text))))

    def test_iri_hash_escaped_local_name_and_escaped_quotes(self):
        fragment = ('q:escaped\\#name q:link <https://example.invalid/#fragment> ;\n'
                    'q:text "escaped \\" # consolidate" .\n')
        parsed = parse_source(SEED + fragment)
        self.assertTrue(isomorphic(parsed.graph, Graph().parse(data=SEED+fragment, format='turtle')))
        self.assertFalse(parsed.comments)

    def test_prefix_rebinding_is_lexically_scoped_and_pruning_uses_current_scope(self):
        source = SEED + '@prefix q: <urn:new:> .\nq:Task q:status "new" .\n'
        fragment = '# prune boundary=END_P\n# q:Task q:status "new" .\n# END_P\n# consolidate\n'
        result = prepare(source, fragment)
        graph = parse_source(result.source).graph
        self.assertIn((Q.Task, Q.status, Literal('working')), graph)
        new = Namespace('urn:new:')
        self.assertNotIn((new.Task, new.status, Literal('new')), graph)

    def test_pruning_uses_scope_at_its_block_not_later_rebinding(self):
        source = SEED+'@prefix z: <urn:other:> .\nz:Task q:status "working" .\n'
        fragment = ('# prune boundary=END_P\n# q:Task q:status "working" .\n# END_P\n'
                    '@prefix q: <urn:other:> .\nq:Task q:status "done" .\n# consolidate\n')
        graph = parse_source(prepare(source, fragment).source).graph
        self.assertNotIn((Q.Task, Q.status, Literal('working')), graph)
        self.assertIn((Namespace('urn:other:').Task, Q.status, Literal('working')), graph)

    def test_reserved_controls_with_tabs_are_rejected_before_action(self):
        for control in ('# command\tc2 shell boundary=END2', '# result\tc2 status=completed'):
            with self.subTest(control=control), self.assertRaises(ValueError):
                prepare(SEED, command()+control+'\n')

    def test_relative_base_and_prefixes_survive_consolidation(self):
        source = '@base <https://example.invalid/a/> .\n@prefix q: <../vocab/> .\n<item> q:p "x" .\n'
        result = prepare(source, '<next> q:p "y" .\n# consolidate\n')
        expected = Graph().parse(data=source+'<next> q:p "y" .\n', format='turtle')
        self.assertTrue(isomorphic(parse_source(result.source).graph, expected))
        appended = prepare(result.source, '<later> q:p "z" .\n')
        expected.parse(data=source+'<next> q:p "y" .\n<later> q:p "z" .\n', format='turtle')
        self.assertTrue(isomorphic(parse_source(appended.source).graph, expected))

    def test_malformed_datatype_is_a_correctable_parse_error(self):
        with self.assertRaises(ValueError):
            prepare(SEED, 'q:s q:p "abc"^^ "def" .\n')

    def test_incomplete_or_malformed_public_messages_never_dispatch(self):
        message = {'type':'message','role':'assistant','phase':'final_answer',
                   'content':[{'type':'output_text','text':command()}]}
        for change in ({'status':'incomplete'}, {'content':None}, {'content':[None]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                response_submission({'output':[{**message, **change}]})
        for output in (None, [None], {}):
            with self.subTest(output=output), self.assertRaises(ValueError):
                response_submission({'output':output})

    def test_consolidation_preserves_multiline_literal_with_hash_lines(self):
        fragment = 'q:Note q:text """keep\n# consolidate\nthis""" .\n# consolidate\n'
        result = prepare(SEED, fragment)
        self.assertEqual(str(next(parse_source(result.source).graph.objects(Q.Note, Q.text))), 'keep\n# consolidate\nthis')

    def test_anonymous_nodes_can_survive_consolidation_without_selective_pruning(self):
        source = SEED + 'q:Task q:detail [q:value "retained"] .\n'
        result = prepare(source, '# consolidate\n')
        self.assertTrue(isomorphic(parse_source(source).graph, parse_source(result.source).graph))

    def test_host_block_roundtrips_missing_newline_and_unicode_line_separator(self):
        for body in ('', 'one', 'one\n', '\n', 'a\n\n', 'a\u2028b\n', '# command c1\n', '""" \\ #value'):
            with self.subTest(body=body):
                block = comment_block('stdout', 'c1', body)
                header, _, _ = block.partition('\n')
                marker = header.split('boundary=', 1)[1].split()[0]
                actual, end = _payload(block, len(header)+1, marker, ' final=strip' in header)
                self.assertEqual(actual, body)
                self.assertEqual(end, len(block))
                Graph().parse(data=block, format='turtle')

    def test_model_can_explicitly_omit_framing_newline(self):
        self.assertEqual(prepare(SEED, command('printf hello', strip=True)).command.body, 'printf hello')

    def test_historical_controls_are_not_executed(self):
        source = SEED + command() + '# consolidate\n# stop\n'
        result = prepare(source, 'q:Task q:next "new work" .\n')
        self.assertIsNone(result.command)
        self.assertEqual(result.directive, 'append')

    def test_graph_invariant_failure_rejects_before_any_effect(self):
        def invariant(text):
            if not list(parse_source(text).graph.objects(Q.Task, Q.status)):
                raise ValueError('Required task status missing')
        fragment = '# prune boundary=END_P\n# q:Task q:status "working" .\n# END_P\n# consolidate\n'
        with self.assertRaisesRegex(ValueError, 'Required task status'):
            prepare(SEED, fragment, validate=invariant)
        self.assertIn('"working"', SEED)

    def test_reject_invalid_or_ambiguous_submissions(self):
        invalid = {
            'invalid_turtle_after_command': command() + 'q:broken',
            'missing_boundary': '# command c1 shell boundary=END_C1\n# echo hello\n',
            'unprefixed_payload': '# command c1 shell boundary=END_C1\necho hello\n# END_C1\n',
            'multiple_commands': command() + command(label='c2'),
            'command_plus_consolidate': command() + '# consolidate\n',
            'command_plus_stop': command() + '# stop\n',
            'multiple_terminals': '# stop\n# wait\n',
            'forged_result': '# result c1 status=completed\n',
            'indented_control': '  # consolidate\n',
            'inline_control': 'q:Task q:text "x" . # consolidate\n',
            'unknown_action': command(action='magic'),
            'missing_marker_field': '# command c1 shell\n',
            'prune_without_consolidate': '# prune boundary=END_P\n# q:Task q:status "working" .\n# END_P\n',
            'absent_removal': '# prune boundary=END_P\n# q:Task q:status "absent" .\n# END_P\n# consolidate\n',
            'same_add_remove': '# prune boundary=END_P\n# q:Task q:status "working" .\n# END_P\nq:Task q:status "working" .\n# consolidate\n',
            'anonymous_removal': '# prune boundary=END_P\n# q:Task q:detail [q:p "x"] .\n# END_P\n# consolidate\n',
            'empty_command': '# command c1 shell boundary=END_C1\n# END_C1\n',
            'empty_prune': '# prune boundary=END_P\n# END_P\n# consolidate\n',
            'comment_notebook_only': '# Here is my plan without triples.\n',
            'boundary_collision': command('echo before\nEND_C1\necho after\n'),
            'CRLF_not_yet_supported': command().replace('\n','\r\n'),
            'nul': command('echo \x00\n'),
        }
        for name, fragment in invalid.items():
            with self.subTest(name=name), self.assertRaises((ValueError, SyntaxError)):
                prepare(SEED, fragment)


if __name__ == '__main__':
    unittest.main()
