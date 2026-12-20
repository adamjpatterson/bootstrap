"""Thread-safe human interaction for a running Host; no browser or model API code."""
import copy
import threading
import time
import uuid
from collections import deque


class Interaction:
    def __init__(self):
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
            self.condition.notify_all()

    def report(self, *values, **kwargs):
        # CLI diagnostics remain visible without redirecting process-global streams.
        self.observe({'event': 'host_notice', 'time': time.time(),
                      'text': ' '.join(str(value) for value in values)})

    def emit(self, text):
        with self.condition:
            self.conversation.append({'role': 'model', 'text': text, 'time': time.time()})

    def completed(self, payload):
        with self.condition:
            self.result = copy.deepcopy(payload)

    def enqueue(self, text):
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Enter a message first')
        if len(text.encode('utf-8')) > 64000:
            raise ValueError('Message exceeds 64 KB')
        with self.condition:
            if len(self.inbox) >= 100:
                raise ValueError('The inbox is full; wait for messages to be delivered')
            message = {'id': uuid.uuid4().hex, 'role': 'human', 'text': text,
                       'status': 'queued', 'time': time.time()}
            self.inbox.append(message)
            self.conversation.append(message)
            return copy.deepcopy(message)

    def drain(self):
        with self.condition:
            messages = list(self.inbox)
            self.inbox.clear()
            return copy.deepcopy(messages)

    def ask(self, question, timeout):
        with self.condition:
            prompt = {'id': uuid.uuid4().hex, 'question': question, 'typing': False}
            self.pending = prompt
            deadline = time.monotonic() + timeout if timeout else None
            self.conversation.append({'role': 'model', 'text': question,
                                      'time': time.time(), 'question_id': prompt['id']})
            try:
                while 'answer' not in prompt:
                    if self.stopping.is_set():
                        return {'status': 'unavailable', 'answer': None}
                    remaining = deadline - time.monotonic() if deadline else None
                    if remaining is not None and remaining <= 0 and not prompt['typing']:
                        return {'status': 'timeout', 'answer': None}
                    self.condition.wait(None if prompt['typing'] else remaining)
                return {'status': 'answered', 'answer': prompt['answer']}
            finally:
                self.pending = None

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
                self.conversation.append({'role': 'human', 'text': text,
                                          'time': time.time(), 'status': 'answered'})
            self.condition.notify_all()

    def stop(self):
        with self.condition:
            self.stopping.set()
            self.condition.notify_all()

    def snapshot(self, after=0):
        with self.condition:
            return copy.deepcopy({'events': [e for e in self.events if e['sequence'] > after],
                                  'sequence': self.sequence, 'conversation': list(self.conversation),
                                  'pending': self.pending, 'result': self.result,
                                  'queued': len(self.inbox), 'stopping': self.stopping.is_set()})
