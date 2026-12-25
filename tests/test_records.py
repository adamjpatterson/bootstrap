"""Read-only CLI inspection, exact event filtering, and instance boundaries."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bootstrap_graph.cli import main
from bootstrap_graph.records import events, list_records, select_record, summarize


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / 'instance'
        self.folder = self.home / 'records' / '20261221-a'
        self.folder.mkdir(parents=True)
        self.rows = [
            {'event': 'cycle_started', 'cycle': 1, 'revision': 'r1'},
            {'event': 'api_request', 'cycle': 1, 'request': {'input': ['original']}},
            {'event': 'tool_requested', 'cycle': 1, 'tool': {'name': 'shell', 'call_id': 'same'}},
            {'event': 'tool_result', 'cycle': 1, 'call_id': 'same', 'result': {'ok': False, 'error': 'no'}},
            {'event': 'tool_requested', 'cycle': 2, 'tool': {'name': 'reflect', 'call_id': 'same'}},
            {'event': 'reflection_queued', 'cycle': 2, 'source_call_id': 'same'},
            {'event': 'tool_result', 'cycle': 2, 'call_id': 'same', 'result': {'ok': True}},
            {'event': 'stopped', 'reason': 'model_requested_stop', 'calls': 1},
        ]
        (self.folder / 'events.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in self.rows))
        (self.folder / 'record.json').write_text(json.dumps({'instance_home': str(self.home), 'status': 'stopped'}))

    def cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), \
                patch('bootstrap_graph.cli.Executor', side_effect=AssertionError('Worker must not launch')), \
                patch('bootstrap_graph.cli.OpenAIModel', side_effect=AssertionError('Model must not launch')):
            code = main([*args, '--home', str(self.home), '--json'])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_readers_do_not_require_prepared_inputs(self):
        before = sorted(str(path) for path in self.home.rglob('*'))
        code, output, _ = self.cli('runs')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)[0]['name'], self.folder.name)
        code, output, _ = self.cli('summary')
        value = json.loads(output)
        self.assertEqual(value['api_attempts'], 1)
        self.assertEqual(value['failed_tools'], 1)
        self.assertEqual(value['cycles'], [1, 2])
        self.assertEqual(value['last_outcome']['reason'], 'model_requested_stop')
        self.assertEqual(sorted(str(path) for path in self.home.rglob('*')), before)

    def test_tool_filters_correlate_results_with_cycle_and_call(self):
        code, output, _ = self.cli('events', '--tool', 'reflect')
        self.assertEqual(code, 0)
        self.assertEqual([json.loads(line) for line in output.splitlines()], self.rows[4:7])
        code, output, _ = self.cli('events', '--cycle', '1', '--event', 'tool_result', '--limit', '1')
        self.assertEqual(json.loads(output), self.rows[3])

    def test_full_payload_is_preserved_and_last_matching_limit_is_chronological(self):
        self.assertEqual(list(events(self.folder, kinds=['api_request'])), [self.rows[1]])
        self.assertEqual(list(events(self.folder, limit=2)), self.rows[-2:])

    def test_partial_final_line_is_ignored_but_corrupt_complete_line_is_reported(self):
        path = self.folder / 'events.jsonl'
        with path.open('a') as stream:
            stream.write('{"event":')
        self.assertEqual(list(events(self.folder)), self.rows)
        with path.open('a') as stream:
            stream.write('\n')
        code, output, _ = self.cli('summary')
        self.assertEqual(code, 1)
        self.assertIn('line 9', json.loads(output)['error']['message'])

    def test_foreign_records_are_excluded_from_shared_directory(self):
        shared = Path(self.temp.name) / 'shared'
        shared.mkdir()
        self.folder.rename(shared / self.folder.name)
        foreign = shared / 'z-foreign'
        foreign.mkdir()
        (foreign / 'events.jsonl').write_text('')
        (foreign / 'record.json').write_text(json.dumps({'instance_home': '/other'}))
        unknown = shared / 'z-unknown'
        unknown.mkdir()
        (unknown / 'events.jsonl').write_text('')
        records = list_records(shared, self.home)
        self.assertEqual(len(records), 1)
        with self.assertRaises(ValueError):
            select_record(records, str(foreign))
        self.assertEqual(self.cli('runs', '--log-dir', str(shared))[0], 0)

    def test_explicit_log_directory_bypasses_broken_configuration(self):
        (self.home / 'runtime.toml').write_text('invalid = [')
        self.assertEqual(self.cli('runs', '--log-dir', str(self.home / 'records'))[0], 0)
        self.assertEqual(self.cli('runs')[0], 1)

    def test_json_errors_for_arguments_and_operational_failures(self):
        code, output, stderr = self.cli('summary', '--record', 'missing')
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output)['status'], 'error')
        self.assertEqual(stderr, '')
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as error:
            main(['events', '--cycle', 'not-an-int', '--json'])
        self.assertEqual(error.exception.code, 2)
        self.assertEqual(json.loads(output.getvalue())['status'], 'error')

    def test_help_is_specific_to_each_command(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as error:
            main(['events', '--help'])
        self.assertEqual(error.exception.code, 0)
        self.assertIn('--tool', output.getvalue())
        self.assertNotIn('--purpose', output.getvalue())
        self.assertNotIn('--serve', output.getvalue())

    def test_rejects_unrelated_options(self):
        self.assertEqual(self.cli('runs', '--record', 'anything')[0], 1)
        self.assertEqual(self.cli('summary', '--tool', 'shell')[0], 1)
        self.assertEqual(self.cli('events', '--limit', '-1')[0], 1)
        self.assertEqual(self.cli('events', '--cycle', '0')[0], 1)

    def test_missing_records_are_not_created(self):
        missing = Path(self.temp.name) / 'missing'
        self.assertEqual(list_records(missing, self.home), [])
        self.assertFalse(missing.exists())

    def test_resume_flag_is_only_a_candidate_not_validation(self):
        (self.folder / 'checkpoint.json').write_text(json.dumps({'status':'paused','state_format':2,
            'execution_policy':'graph_exchange_v1','reason':'api_error'}))
        record = list_records(self.home / 'records', self.home)[0]
        self.assertTrue(record['resumable'])
        self.assertEqual(summarize(record)['record']['status'], 'stopped')

    def test_relocated_private_records_remain_readable(self):
        (self.folder / 'record.json').write_text(json.dumps({'instance_home': '/old/location', 'status': 'stopped'}))
        self.assertEqual(len(list_records(self.home / 'records', self.home)), 1)

    def test_options_before_the_command_and_cross_position_exclusion(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(main(['--home', str(self.home), '--json', 'summary']), 0)
        self.assertEqual(json.loads(stdout.getvalue())['api_attempts'], 1)
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as error:
            main(['--instructions', 'a.md', 'init', '--system-graph', 'b.ttl', '--json'])
        self.assertEqual(error.exception.code, 2)

    def test_closed_inspection_output_does_not_raise_or_scan_further(self):
        class ClosedPipe:
            def write(self, value):
                raise BrokenPipeError("Client left")
            def flush(self):
                pass
        with contextlib.redirect_stdout(ClosedPipe()):
            self.assertEqual(main(['events', '--home', str(self.home)]), 0)

    def test_alternate_config_without_log_dir_uses_home_records(self):
        config = Path(self.temp.name) / 'separate-config' / 'runtime.toml'
        config.parent.mkdir()
        config.write_text('model="not-used-for-inspection"\n')
        code, output, _ = self.cli('runs', '--config', str(config))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)[0]['path'], str(self.folder))
        config.write_text('log_dir="custom"\n')
        shared = config.parent / 'custom'
        shared.mkdir()
        self.folder.rename(shared / self.folder.name)
        code, output, _ = self.cli('runs', '--config', str(config))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)[0]['path'], str(shared / self.folder.name))

    def test_repeated_filters_accumulate_before_and_after_command(self):
        from bootstrap_graph.cli import parser
        argument_parser = parser()
        result = argument_parser.parse_args(['--tool', 'shell', '--event', 'tool_requested',
                                             'events', '--tool', 'reflect', '--event', 'tool_result'])
        self.assertEqual(result.tool, ['shell', 'reflect'])
        self.assertEqual(result.event, ['tool_requested', 'tool_result'])
        result = argument_parser.parse_args(['events', '--tool', 'read_state'])
        self.assertEqual(result.tool, ['read_state'])
        self.assertEqual(result.event, [])

    def test_unusable_or_unreadable_log_directory_is_an_error(self):
        not_directory = Path(self.temp.name) / 'file'
        not_directory.write_text('not records')
        code, output, _ = self.cli('runs', '--log-dir', str(not_directory))
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(output)['error']['type'], 'NotADirectoryError')
        with patch('bootstrap_graph.records.Path.stat', side_effect=PermissionError('Access denied')):
            with self.assertRaises(PermissionError):
                list_records(self.home / 'records', self.home)

    def test_human_reply_and_failed_delivery_follow_their_tool_filters(self):
        rows = [
            {'event': 'tool_requested', 'cycle': 1, 'tool': {'name': 'request_message', 'call_id': 'ask'}},
            {'event': 'human_request', 'cycle': 1, 'source_call_id': 'ask', 'request_id': 'question'},
            {'event': 'human_reply_received', 'cycle': 1, 'request_id': 'question', 'answer': 'hello'},
            {'event': 'tool_requested', 'cycle': 1, 'tool': {'name': 'send_message', 'call_id': 'send'}},
            {'event': 'message_sent', 'cycle': 1, 'source_call_id': 'send', 'message_id': 'reply'},
            {'event': 'message_output_unavailable', 'message_id': 'reply'},
        ]
        (self.folder / 'events.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows))
        self.assertEqual(list(events(self.folder, tools=['request_message'])), rows[:3])
        self.assertEqual(list(events(self.folder, tools=['send_message'])), rows[3:])
