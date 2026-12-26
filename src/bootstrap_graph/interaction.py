"""Thread-safe human interaction for a running Host; no browser or model API code."""
import copy
import threading
import time
import uuid
from collections import deque
from .messaging import valid_id


class Interaction:
    def __init__(self, changed=None):
        self.changed = changed or (lambda: None)
        self.condition = threading.Condition(threading.RLock())
        self.stopping = threading.Event()
        self.events = deque(maxlen=1000)
        self.conversation = deque(maxlen=500)
        self.inbox = deque()
        self.pending = None
        self.result = None
        self.sequence = 0

    def observe(self, event):
        with self.condition:
            self.sequence += 1
            self.events.append({"sequence": self.sequence, **copy.deepcopy(event)})
            if event['event'] == 'human_message_delivered':
                for message in self.conversation:
                    if message.get('id') == event['message_id']:
                        message['status'] = 'delivered'
            if event['event'] == 'message_sent':
                self.conversation.append({'role': 'model', 'kind': 'message',
                    'text': event['message'], 'id': event['message_id'],
                    'reply_to': event['reply_to'], 'time': event['time']})
            self.condition.notify_all()
            self.changed()

    def report(self, *values, **kwargs):
        # CLI diagnostics remain visible without redirecting process-global streams.
        self.observe({'event': 'host_notice', 'time': time.time(),
                      'text': ' '.join(str(value) for value in values)})

    def emit(self, text):
        with self.condition:
            self.conversation.append({'role': 'model', 'kind': 'commentary', 'text': text, 'time': time.time()})
            self.changed()

    def completed(self, payload):
        with self.condition:
            self.result = copy.deepcopy(payload)
            self.changed()

    def enqueue(self, text, reply_to=None):
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Enter a message first')
        if len(text.encode('utf-8')) > 64000:
            raise ValueError('Message exceeds 64 KB')
        if reply_to is not None and not valid_id(reply_to):
            raise ValueError('Invalid reply reference')
        with self.condition:
            if len(self.inbox) >= 100:
                raise ValueError('The inbox is full; wait for messages to be delivered')
            message = {'id': uuid.uuid4().hex, 'role': 'human', 'text': text,
                       'status': 'queued', 'time': time.time(), 'reply_to': reply_to}
            self.inbox.append(message)
            self.conversation.append(message)
            self.changed()
            return copy.deepcopy(message)

    def peek(self):
        """Offer a batch without removing it before durable Host acceptance."""
        with self.condition:
            return copy.deepcopy(list(self.inbox))

    def acknowledge(self, identifiers):
        with self.condition:
            accepted = set(identifiers)
            self.inbox = deque(message for message in self.inbox if message['id'] not in accepted)
            self.changed()

    def drain(self):
        with self.condition:
            messages = list(self.inbox)
            self.inbox.clear()
            return copy.deepcopy(messages)

    def request(self, message, timeout, identifier):
        return self.ask(message, timeout, request_id=identifier)

    def ask(self, question, timeout, request_id=None):
        with self.condition:
            prompt = {'id': request_id or uuid.uuid4().hex, 'question': question, 'typing': False}
            self.pending = prompt
            deadline = time.monotonic() + timeout if timeout else None
            self.conversation.append({'role': 'model', 'text': question,
                                      'time': time.time(), 'question_id': prompt['id'], 'id': prompt['id'], 'kind': 'request'})
            self.changed()
            try:
                while 'answer' not in prompt:
                    if self.stopping.is_set():
                        return {'status': 'unavailable', 'answer': None}
                    remaining = deadline - time.monotonic() if deadline else None
                    if remaining is not None and remaining <= 0 and not prompt['typing']:
                        return {'status': 'timeout', 'answer': None}
                    self.condition.wait(None if prompt['typing'] else remaining)
                result = {'status': 'answered', 'answer': prompt['answer']}
                if request_id is not None:
                    result['message_id'] = prompt['answer_id']
                return result
            finally:
                self.pending = None
                self.changed()

    def answer(self, identifier, text=None, typing=False):
        with self.condition:
            if not self.pending or self.pending['id'] != identifier or 'answer' in self.pending:
                raise ValueError('That question is no longer waiting for an answer')
            if typing:
                self.pending['typing'] = True
            else:
                if not isinstance(text, str) or len(text.encode('utf-8')) > 64000:
                    raise ValueError('Answer must be text of at most 64 KB')
                self.pending['answer'] = text
                self.pending['answer_id'] = uuid.uuid4().hex
                self.conversation.append({'role': 'human', 'text': text,
                                          'time': time.time(), 'status': 'answered', 'id': self.pending['answer_id'],
                                          'reply_to': self.pending['id']})
            self.condition.notify_all()
            self.changed()

    def stop(self):
        with self.condition:
            self.stopping.set()
            self.condition.notify_all()
            self.changed()

    def snapshot(self, after=0):
        with self.condition:
            return copy.deepcopy({'events': [e for e in self.events if e['sequence'] > after],
                                  'sequence': self.sequence, 'conversation': list(self.conversation),
                                  'pending': self.pending, 'result': self.result,
                                  'queued': len(self.inbox), 'stopping': self.stopping.is_set()})
