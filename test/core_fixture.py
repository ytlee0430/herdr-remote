#!/usr/bin/env python3
"""Stateful hc protocol fixture; deliberately drops a reply after executing a send."""
import json
import os
from pathlib import Path
import sys


def main():
    path = Path(os.environ['HC_FIXTURE_STATE'])
    for line in sys.stdin.buffer:
        request = json.loads(line)
        state = json.loads(path.read_text())
        method, params = request['method'], request['params']
        state.setdefault('calls', []).append({'method': method, 'params': params})
        result = {}
        error = None
        if method == 'hello':
            result = {'generation': 1, 'core': {'id': state['core']}}
        elif method == 'terminal.list':
            result = {'terminals': list(state['terminals'].values())}
        elif method == 'terminal.run':
            address = 't' + str(len(state['terminals']) + 1)
            result = dict(address=address, pid=100 + len(state['terminals']), created_ms=1234,
                          state='live', cwd=params['cwd'], labels=params.get('labels', {}))
            state['terminals'][address] = result
        else:
            terminal = state['terminals'].get(params.get('terminal'))
            if not terminal:
                error = {'code': -32000, 'message': 'not_found'}
            elif method == 'terminal.get':
                result = terminal
            elif method == 'terminal.read':
                result = {'text': state.get('text', 'fixture output'), 'complete': True, 'how': 'screen'}
            elif method == 'terminal.send':
                state.setdefault('sends', []).append(params['text'])
                state['text'] = 'Received: ' + params['text']
            elif method == 'terminal.keys':
                state.setdefault('keys', []).extend(params['keys'])
            elif method == 'terminal.kill':
                terminal['state'] = 'finished'
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(state))
        temporary.replace(path)
        if method == 'terminal.send' and params['text'] == 'DROP_REPLY':
            os._exit(0)
        print(json.dumps({'jsonrpc': '2.0', 'id': request['id'],
                          **({'error': error} if error else {'result': result})}), flush=True)


if __name__ == '__main__':
    main()
