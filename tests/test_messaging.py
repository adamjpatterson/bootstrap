"""Messaging continuation, identity, durable acceptance, and output-mode contracts."""
from contextlib import closing
import copy
import io
import json
import os
import shutil
import sqlite3
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from bootstrap_graph.cli import main
from bootstrap_graph.endpoints import DEFAULT_BASE_URL
from bootstrap_graph.interaction import Interaction
from bootstrap_graph.messaging import human_content, message_id
from bootstrap_graph.runtime import Journal, Limits, Runtime, load_resume
from bootstrap_graph.tools import TOOLS
from test_runtime import MemoryExecutor, ScriptedModel, finish, response, tool
from test_web import wait_for


def send(text='Update', reply_to=None, identifier='send'):
    return tool('send_message',{'message':text,'reply_to':reply_to},identifier)


class MessagingTests(unittest.TestCase):
    def run_model(self, model, channel=None, limits=None, human=None, instance_home=None):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        channel=channel or Interaction()
        journal=Journal(Path(directory.name)/'records',observer=channel.observe)
        executor=MemoryExecutor();executor.worker_user=None
        runtime=Runtime(model,executor,'fixed',journal,limits or Limits(min_call_interval=0),
                        emit=channel.emit,send=lambda _:None,request=channel.request if human is None else human,
                        inbox=channel.drain,should_stop=channel.stopping.is_set,instance_home=instance_home)
        return runtime,journal,executor,channel

    def test_new_tools_are_advertised_without_old_alias(self):
        names={item['name'] for item in TOOLS}
        self.assertIn('request_message',names);self.assertIn('send_message',names)
        self.assertNotIn('ask_human',names)

    def test_send_retains_native_acknowledgement_and_continues_work(self):
        model=ScriptedModel([response(send()),response(tool('shell',{'command':'next'},'shell')),response(finish(False))])
        runtime,journal,executor,channel=self.run_model(model)
        result=runtime.run()
        self.assertEqual(result['calls'],3);self.assertEqual(executor.shell_calls,1)
        ack=json.loads(model.requests[1][-1]['output'])['result']
        self.assertEqual(ack['status'],'accepted')
        self.assertEqual(channel.snapshot()['conversation'][0]['id'],ack['message_id'])
        self.assertEqual(channel.snapshot()['conversation'][0]['kind'],'message')
        events=[json.loads(line)['event'] for line in journal.path.read_text().splitlines()]
        self.assertLess(events.index('message_sent'),events.index('tool_result'))
        self.assertEqual(executor.state['graph'],'initial graph')

    def test_reply_requires_delivered_human_id_visible_in_model_input(self):
        channel=Interaction();incoming=channel.enqueue('Please explain')
        model=ScriptedModel([response(send('Explanation',incoming['id'])),response(finish(False))])
        runtime,_,_,_=self.run_model(model,channel)
        runtime.run()
        self.assertEqual(json.loads(model.requests[0][-1]['content']),{'type':'human_message','message_id':incoming['id'],'message':'Please explain'})
        self.assertEqual(channel.snapshot()['conversation'][-1]['reply_to'],incoming['id'])

    def test_unknown_reference_fails_without_displaying_message(self):
        model=ScriptedModel([response(send('No',message_id())),response(finish(False))])
        runtime,_,_,channel=self.run_model(model);runtime.run()
        self.assertFalse(json.loads(model.requests[1][-1]['output'])['ok'])
        self.assertEqual(channel.snapshot()['conversation'],[])

    def test_request_answer_is_available_to_the_next_action(self):
        answer_id=message_id()
        model=ScriptedModel([response(tool('request_message',{'message':'Choose a fixture'},'request')),
                             response(send('I will use it',answer_id)),response(finish(False))])
        runtime,_,_,channel=self.run_model(model,human=lambda text,timeout,identifier:{'status':'answered','answer':'A','message_id':answer_id})
        runtime.run()
        result=json.loads(model.requests[1][-1]['output'])['result']
        self.assertEqual(result['answer'],'A');self.assertEqual(result['message_id'],answer_id)
        self.assertEqual(len(result['request_id']),32)
        self.assertEqual(channel.snapshot()['conversation'][-1]['reply_to'],answer_id)

    def test_timeout_has_no_human_reply_id(self):
        model=ScriptedModel([response(tool('request_message',{'message':'Question'},'request')),response(finish(False))])
        runtime,_,_,_=self.run_model(model,human=lambda *args:{'status':'timeout','answer':None})
        runtime.run();result=json.loads(model.requests[1][-1]['output'])['result']
        self.assertEqual(result['status'],'timeout');self.assertIsNone(result['message_id'])

    def test_pause_and_resume_preserve_ack_and_reply_scope_without_resending(self):
        channel=Interaction();incoming=channel.enqueue('A question')
        runtime,journal,executor,_=self.run_model(ScriptedModel([response(send('First',incoming['id']))]),channel,
                                                Limits(max_calls_per_cycle=1,min_call_interval=0))
        journal.event('configuration',model='test',base_url=DEFAULT_BASE_URL,local=True,worker_user=None)
        self.assertEqual(runtime.run()['status'],'paused')
        saved=load_resume(journal.directory,executor,'test',True,base_url=DEFAULT_BASE_URL)
        later=ScriptedModel([response(send('Follow-up',incoming['id'])),response(finish(False))])
        follow,_,_,_=self.run_model(later,channel)
        # Resume verifies the actual same saved executor, not a replacement.
        follow.executor=executor
        follow.run(saved)
        messages=[item['text'] for item in channel.snapshot()['conversation'] if item.get('kind')=='message']
        self.assertEqual(messages,['First','Follow-up'])
        self.assertEqual(json.loads(later.requests[0][-1]['output'])['result']['status'],'accepted')

    def test_fresh_cycle_drops_transcript_but_preserves_reply_reference(self):
        channel=Interaction();incoming=channel.enqueue('Question')
        model=ScriptedModel([response(send('Update',incoming['id'])),response(finish(True)),
                             response(send('Old reference',incoming['id'])),response(finish(False))])
        runtime,_,_,_=self.run_model(model,channel,Limits(max_cycles=2,min_call_interval=0));runtime.run()
        self.assertEqual(model.requests[2],[{'role':'user','content':'initial graph'}])
        self.assertTrue(json.loads(model.requests[3][-1]['output'])['ok'])

    def test_requested_answer_can_be_referenced_after_a_fresh_cycle(self):
        identifier=message_id()
        model=ScriptedModel([response(tool('request_message',{'message':'Choose a topic'})),
            response(finish(True)),response(send('Continuing your answer',identifier)),response(finish(False))])
        runtime,_,_,channel=self.run_model(model,limits=Limits(max_cycles=2,min_call_interval=0),
            human=lambda *args:{'status':'answered','answer':'A','message_id':identifier})
        runtime.run()
        self.assertEqual(model.requests[2],[{'role':'user','content':'initial graph'}])
        self.assertEqual(channel.snapshot()['conversation'][-1]['reply_to'],identifier)
        self.assertTrue(json.loads(model.requests[3][-1]['output'])['ok'])

    def test_later_invocation_uses_saved_id_without_replaying_human_text(self):
        with tempfile.TemporaryDirectory() as home:
            channel=Interaction();incoming=channel.enqueue('ORIGINAL_HUMAN_TEXT')
            saved_graph='Retained reply reference: '+incoming['id']
            first=ScriptedModel([response(tool('update_state',{'graph_turtle':saved_graph})),response(finish(False))])
            runtime,_,executor,_=self.run_model(first,channel,instance_home=home)
            runtime.run()
            # A new Runtime and channel represent restarting the Host, not resume.
            later=ScriptedModel([response(send('Follow-up',incoming['id'])),response(finish(False))])
            follow,_,_,new_channel=self.run_model(later,instance_home=home)
            follow.executor=executor
            follow.run()
            self.assertEqual(later.requests[0],[{'role':'user','content':saved_graph}])
            self.assertNotIn('ORIGINAL_HUMAN_TEXT',json.dumps(later.requests))
            self.assertTrue(json.loads(later.requests[1][-1]['output'])['ok'])
            self.assertEqual(new_channel.snapshot()['conversation'][-1]['reply_to'],incoming['id'])
            database=Path(home)/'human-message-ids.sqlite3'
            self.assertEqual(database.stat().st_mode & 0o777,0o600)
            with closing(sqlite3.connect(database)) as connection:
                self.assertEqual(connection.execute('SELECT * FROM human_messages').fetchall(),[(incoming['id'],)])
                self.assertEqual([row[1] for row in connection.execute('PRAGMA table_info(human_messages)')],['id'])

    def test_reply_index_survives_moving_home_and_deleting_execution_records(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)/'old';home.mkdir()
            channel=Interaction();incoming=channel.enqueue('A question')
            runtime,journal,_,_=self.run_model(ScriptedModel([response(finish(False))]),channel,instance_home=home)
            runtime.run();shutil.rmtree(journal.directory)
            moved=Path(directory)/'moved #instance';shutil.move(home,moved)
            model=ScriptedModel([response(send('Answer',incoming['id'])),response(finish(False))])
            follow,_,_,_=self.run_model(model,instance_home=moved);follow.run()
            self.assertTrue(json.loads(model.requests[1][-1]['output'])['ok'])

    def test_other_instance_and_model_message_ids_are_rejected(self):
        with tempfile.TemporaryDirectory() as first_home,tempfile.TemporaryDirectory() as other_home:
            channel=Interaction();incoming=channel.enqueue('A question')
            first=ScriptedModel([response(send('Independent model message')),response(finish(False))])
            runtime,_,_,_=self.run_model(first,channel,instance_home=first_home);runtime.run()
            model_id=next(m['id'] for m in channel.snapshot()['conversation'] if m.get('kind')=='message')
            for home,identifier in ((other_home,incoming['id']),(first_home,model_id),(first_home,message_id())):
                with self.subTest(home=home,identifier=identifier):
                    model=ScriptedModel([response(send('Must not send',identifier)),response(finish(False))])
                    follow,_,_,fresh_channel=self.run_model(model,instance_home=home);follow.run()
                    self.assertFalse(json.loads(model.requests[1][-1]['output'])['ok'])
                    self.assertEqual(fresh_channel.snapshot()['conversation'],[])
            self.assertFalse((Path(other_home)/'human-message-ids.sqlite3').exists())

    def test_broken_reference_index_does_not_accept_unverified_replies_or_send_new_input(self):
        with tempfile.TemporaryDirectory() as home:
            (Path(home)/'human-message-ids.sqlite3').write_bytes(b'Not a SQLite database')
            model=ScriptedModel([response(send('Must not send',message_id())),response(finish(False))])
            runtime,journal,_,channel=self.run_model(model,instance_home=home);runtime.run()
            self.assertIn('Cannot validate human message reference',model.requests[1][-1]['output'])
            self.assertEqual(channel.snapshot()['conversation'],[])
            self.assertNotIn('message_sent',journal.path.read_text())
            channel=Interaction();channel.enqueue('New input')
            model=ScriptedModel([response(finish(False))])
            runtime,_,_,_=self.run_model(model,channel,instance_home=home)
            with self.assertRaisesRegex(RuntimeError,'Cannot record human message reference'):
                runtime.run()
            self.assertEqual(model.requests,[])

    def test_saved_graph_supplies_the_next_cycle_after_sending(self):
        model=ScriptedModel([response(send('Continuing after a save')),
            response(tool('update_state',{'expected_revision':'r0','graph_turtle':'saved next action',
                'add_turtle':None,'remove_turtle':None,'reason':'Continue from graph'},'save')),
            response(tool('shell',{'command':'next action'},'next')),response(finish(False))])
        runtime,_,executor,_=self.run_model(model,limits=Limits(max_cycles=2,min_call_interval=0))
        self.assertEqual(runtime.run()['reason'],'model_requested_stop')
        self.assertEqual(model.requests[2][0],{'role':'user','content':'saved next action'})
        self.assertEqual(json.loads(model.requests[2][1]['content'])['type'],'graph_revision')
        self.assertEqual(executor.shell_calls,1)

    def test_invalid_message_payloads_do_not_create_receipts(self):
        for arguments in ({'message':' ','reply_to':None},{'message':'x'},
                          {'message':'x','reply_to':None,'extra':True}):
            with self.subTest(arguments=arguments):
                model=ScriptedModel([response(tool('send_message',arguments,'bad')),response(finish(False))])
                runtime,journal,_,channel=self.run_model(model);runtime.run()
                self.assertFalse(json.loads(model.requests[1][-1]['output'])['ok'])
                self.assertNotIn('message_sent',journal.path.read_text())
                self.assertEqual(channel.snapshot()['conversation'],[])

    def test_display_failure_does_not_change_recorded_acceptance(self):
        model=ScriptedModel([response(send()),response(finish(False))])
        runtime,journal,_,_=self.run_model(model)
        runtime.send=lambda _: (_ for _ in ()).throw(BrokenPipeError())
        runtime.run()
        self.assertTrue(json.loads(model.requests[1][-1]['output'])['ok'])
        self.assertIn('message_output_unavailable',journal.path.read_text())

    def test_uncertain_crash_is_not_automatically_replayed(self):
        runtime,journal,executor,_=self.run_model(ScriptedModel([response(send())]))
        journal.event('configuration',model='test',base_url=DEFAULT_BASE_URL,local=True,worker_user=None)
        runtime.send=lambda _: (_ for _ in ()).throw(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):runtime.run()
        self.assertIn('message_sent',journal.path.read_text())
        with self.assertRaisesRegex(ValueError,'Only a recorded pause'):
            load_resume(journal.directory,executor,'test',True,base_url=DEFAULT_BASE_URL)

    def test_gui_request_uses_same_id_and_returns_human_message_id(self):
        channel=Interaction();identifier=message_id();received=[]
        thread=threading.Thread(target=lambda:received.append(channel.request('Input?',0,identifier)))
        thread.start()
        try:
            wait_for(lambda:channel.pending is not None)
            self.assertEqual(channel.pending['id'],identifier)
            channel.answer(identifier,'Answer')
            thread.join(2)
            self.assertEqual(received[0]['message_id'],channel.snapshot()['conversation'][-1]['id'])
            self.assertEqual(received[0]['answer'],'Answer')
        finally:channel.stop();thread.join(2)

    def test_stale_answer_keeps_a_late_reply_possible(self):
        channel=Interaction();request_id=message_id()
        self.assertEqual(channel.request('Question',.001,request_id)['status'],'timeout')
        with self.assertRaises(ValueError):channel.answer(request_id,'Late')
        queued=channel.enqueue('Late',reply_to=request_id)
        self.assertEqual(json.loads(human_content(queued['id'],queued['text'],queued['reply_to']))['reply_to'],request_id)

    def test_receipt_is_synced_before_the_display_observer(self):
        order=[]
        with tempfile.TemporaryDirectory() as temp,patch('bootstrap_graph.runtime.os.fsync',side_effect=lambda fd:order.append('sync')):
            journal=Journal(Path(temp)/'records',observer=lambda _:order.append('display'))
            journal.event('message_sent',durable=True,message='Hello')
        self.assertEqual(order,['sync','display'])


@unittest.skipIf(os.geteuid()==0,'Local mode refuses root')
class MessagingCLITests(unittest.TestCase):
    def test_json_modes_keep_sent_text_in_events_without_prose_on_stdout(self):
        for flags in (['--json'],['--json','--verbose']):
            with self.subTest(flags=flags),tempfile.TemporaryDirectory() as temp:
                stdout,stderr=io.StringIO(),io.StringIO()
                with patch('sys.stdout',stdout),patch('sys.stderr',stderr),patch.dict(os.environ,{'OPENAI_API_KEY':'dummy'}):
                    self.assertEqual(main(['init','--local','--home',temp]),0)
                    (Path(temp)/'runtime.toml').write_text('model="test"\n[limits]\nmin_call_interval=0\n')
                    stdout.seek(0);stdout.truncate()
                    with patch('bootstrap_graph.cli.OpenAIModel',return_value=ScriptedModel([response(send('Multiline\nmessage')),response(finish(False))])):
                        self.assertEqual(main(['run','--local','--home',temp,*flags]),0)
                rows=[json.loads(line) for line in stdout.getvalue().splitlines()]
                self.assertEqual(rows[-1]['reason'],'model_requested_stop')
                if '--verbose' not in flags:self.assertEqual(len(rows),1)
                else:self.assertTrue(any(row.get('event')=='message_sent' and row['message']=='Multiline\nmessage' for row in rows))
