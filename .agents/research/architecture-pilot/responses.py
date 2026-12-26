"""Public assistant messages and authoritative protocol selection.

Intermediate commentary is retained as public history but never executed.
Reasoning items are neither inspected nor reconstructed by this adapter.
"""


def public_outputs(response):
    messages = []
    for item in response.get('output', []):
        if item.get('type') != 'message':
            continue
        text = ''.join(part.get('text', '') for part in item.get('content', [])
                       if part.get('type') == 'output_text')
        message = {'role': 'assistant', 'content': text}
        if item.get('phase') is not None:
            message['phase'] = item['phase']
        messages.append(message)
    finals = [m for m in messages if m.get('phase') == 'final_answer']
    if len(finals) == 1:
        return messages, finals[0]['content'], 'final_answer'
    if len(messages) == 1 and 'phase' not in messages[0]:
        return messages, messages[0]['content'], 'single_unphased'
    return messages, '', 'ambiguous_or_no_final'
