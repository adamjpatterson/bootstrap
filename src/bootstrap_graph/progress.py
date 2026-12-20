"""Concise terminal rendering of the events written to the invocation journal."""
import json
import sys


class Progress:
    def __init__(self, stream=None):
        self.stream = stream if stream is not None else sys.stderr
        self.pending = {}
        self.enabled = True

    def line(self, text):
        if not self.enabled:
            return
        try:
            print(text, file=self.stream, flush=True)
        except (BrokenPipeError, OSError, ValueError):
            # A closed progress stream must not interrupt a completed tool call.
            self.enabled = False

    def block(self, label, value, limit=1600):
        text = str(value)
        safe = ''.join(c if c.isprintable() or c in '\n\t' else f'\\x{ord(c):02x}' for c in text)
        lines = safe[:limit].splitlines()
        shortened = len(safe) > limit or len(lines) > 16
        for index, line in enumerate(lines[:16]):
            self.line(f'  {label if index == 0 else " " * len(label)} {line}')
        if shortened:
            self.line('  [display truncated; see events.jsonl for the saved result]')

    def __call__(self, event):
        kind = event['event']
        cycle = event.get('cycle')
        prefix = f'[Cycle {cycle}]' if cycle is not None else '[Host]'
        if kind in ('cycle_started', 'cycle_resumed'):
            action = 'Resumed' if kind == 'cycle_resumed' else 'Started'
            self.line(f'{prefix} {action} · revision {event["revision"]}')
        elif kind == 'api_requested':
            self.line(f'{prefix} API call {event["call"]} requested')
        elif kind == 'api_response':
            response = event['response']
            usage = response.get('usage') or {}
            tokens = usage.get('total_tokens')
            suffix = f' · {tokens} tokens' if tokens is not None else ''
            self.line(f'{prefix} API call {event["call"]} {response.get("status", "returned")}{suffix}')
        elif kind == 'api_error':
            self.line(f'{prefix} API error · {event["error_type"]}')
        elif kind == 'api_retry_scheduled':
            self.line(f'{prefix} API retry {event["retry"]} scheduled · waiting {event["delay_seconds"]:.2f}s')
        elif kind == 'tool_requested':
            tool = event['tool']
            try:
                args = json.loads(tool['arguments'])
                if not isinstance(args, dict):
                    args = {}
            except (ValueError, TypeError):
                args = {}
            self.pending[tool['call_id']] = (tool['name'], args)
            self.line(f'{prefix} Tool: {tool["name"]}')
            if tool['name'] == 'shell':
                self.block('command:', args.get('command', ''), limit=800)
        elif kind == 'tool_result':
            name, args = self.pending.pop(event['call_id'], ('tool', {}))
            payload = event['result']
            duration = event.get('duration_seconds')
            elapsed = f' · {duration:.2f}s' if duration is not None else ''
            if not payload.get('ok'):
                self.line(f'{prefix} {name} failed{elapsed}')
                self.block('error:', payload.get('error', 'Unknown error'))
                return
            result = payload.get('result') or {}
            if result.get('retention_warning'):
                self.block('warning:', result['retention_warning'])
            if name == 'shell':
                timeout = ' · timed out' if result.get('timed_out') else ''
                self.line(f'{prefix} shell completed · exit {result.get("returncode")}{elapsed}{timeout}')
                for field in ('stdout', 'stderr'):
                    if result.get(field):
                        self.block(field + ':', result[field])
                    if result.get(field + '_truncated'):
                        self.line(f'  [{field} truncated by worker]')
            elif name == 'update_state':
                self.line(f'{prefix} Saved revision {result.get("revision", "unknown")}{elapsed}')
                self.block('reason:', args.get('reason', ''), limit=400)
            elif name == 'read_state':
                self.line(f'{prefix} Read revision {result.get("revision", "unknown")}{elapsed}')
            elif name == 'ask_human':
                self.line(f'{prefix} Human input: {result.get("status", "returned")}{elapsed}')
            else:
                self.line(f'{prefix} {name} completed{elapsed}')
        elif kind == 'reflection_queued':
            self.line(f'{prefix} Self-prompt queued · role {event["role"]} · source {event["source_call_id"]}')
            self.block('prompt:', event['prompt'], limit=800)
        elif kind == 'cycle_finished':
            continuation = 'continuation requested' if event.get('continue_running') else 'stop requested'
            self.line(f'{prefix} Finished · {continuation}')
            self.block('summary:', event.get('summary', ''), limit=600)
        elif kind in ('stopped', 'paused'):
            self.line(f'{prefix} {kind.capitalize()} · {event["reason"]} · {event["calls"]} API calls')
        elif kind == 'interrupted':
            self.line(f'{prefix} Interrupted')
