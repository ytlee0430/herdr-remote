import argparse
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('core_client', ROOT / 'client.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class CoreBackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'state.json'
        self.path.write_text(json.dumps({'core': 'core-one', 'terminals': {
            't1': {'address': 't1', 'pid': 101, 'created_ms': 1234, 'state': 'live',
                   'cwd': '/project with spaces', 'status': {'app': 'codex', 'state': 'idle'}}}}))
        self.executable = Path(self.tmp.name) / 'hc'
        self.executable.write_text('#!/bin/sh\nexec ' + shlex.join([sys.executable, str(ROOT / 'test/core_fixture.py')]) + ' "$@"\n')
        self.executable.chmod(0o700)
        env = patch.dict(os.environ, {'HC_FIXTURE_STATE': str(self.path)})
        env.start()
        self.addCleanup(env.stop)
        self.backend = module.CoreBackend(argparse.Namespace(hc=str(self.executable), session='test-only'))
        self.addCleanup(self.backend.close)

    def state(self):
        return json.loads(self.path.read_text())

    def pane(self):
        return self.backend.operate('panes', {})['panes'][0]

    def test_basic_operations_and_literal_input(self):
        pane = self.pane()
        target = {'paneId': pane['id']}
        text = "literal $(touch /tmp/NOT_EXECUTED) 'quotes'\n第二行"
        self.backend.operate('prompt', {**target, 'text': text})
        self.assertEqual(self.state()['sends'], [text])
        self.assertIn(text, self.backend.operate('read', target)['text'])
        self.backend.operate('key', {**target, 'key': 'esc'})
        self.assertEqual(self.state()['keys'], ['esc'])
        created = self.backend.operate('create', {**target, 'workspaceId': 'hc-local', 'label': '新 shell'})
        self.assertNotEqual(created['paneId'], pane['id'])
        rows = self.backend.operate('panes', {})['panes']
        new = next(p for p in rows if p['id'] == created['paneId'])
        self.assertEqual(new['title'], '新 shell')
        self.assertEqual(new['cwd'], '/project with spaces')
        self.backend.operate('close', {'paneId': new['id'], 'terminalId': new['terminalId'], 'confirmed': True})
        self.assertEqual(self.state()['terminals']['t2']['state'], 'finished')
        self.assertEqual(self.state()['terminals']['t1']['state'], 'live')

    def test_lost_send_reply_is_never_retried(self):
        target = {'paneId': self.pane()['id']}
        with self.assertRaisesRegex(ValueError, '結果可能不明'):
            self.backend.operate('prompt', {**target, 'text': 'DROP_REPLY'})
        self.assertIn('DROP_REPLY', self.backend.operate('read', target)['text'])
        self.assertEqual(self.state()['sends'], ['DROP_REPLY'])

    def test_api_reconnect_preserves_identity_but_core_replacement_does_not(self):
        target = {'paneId': self.pane()['id'], 'key': 'enter'}
        self.backend.close()
        self.backend.operate('key', target)
        state = self.state()
        state['core'] = 'different-core'
        self.path.write_text(json.dumps(state))
        self.backend.close()
        with self.assertRaisesRegex(ValueError, '身分已改變'):
            self.backend.operate('key', target)
        self.assertEqual(self.state()['keys'], ['enter'])
        self.assertNotEqual(self.pane()['id'], target['paneId'])

    def test_recovered_shell_is_not_the_old_target(self):
        pane = self.pane()
        state = self.state()
        state['terminals']['t1']['pid'] = 999
        self.path.write_text(json.dumps(state))
        with self.assertRaisesRegex(ValueError, '身分已改變'):
            self.backend.operate('close', {'paneId': pane['id'], 'terminalId': pane['terminalId'], 'confirmed': True})
        self.assertEqual(self.state()['terminals']['t1']['state'], 'live')

    def test_unlisted_and_unconfirmed_targets_cannot_be_changed(self):
        with self.assertRaises(ValueError):
            self.backend.operate('prompt', {'paneId': 't1', 'text': 'unsafe'})
        pane = self.pane()
        for extra in ({}, {'confirmed': True, 'terminalId': 'another'}):
            with self.assertRaises(ValueError):
                self.backend.operate('close', {'paneId': pane['id'], **extra})
        self.assertNotIn('sends', self.state())

    def test_unsupported_features_fail_explicitly(self):
        pane = self.pane()
        for operation, params in [('read', {'view': 'conversation'}), ('prompt', {'text': '/clear'}),
                                  ('context', {}), ('key', {'key': 'arbitrary'}),
                                  ('create', {'workspaceId': 'old-tui-workspace', 'label': 'wrong'})]:
            with self.assertRaises(ValueError):
                self.backend.operate(operation, {'paneId': pane['id'], **params})


@unittest.skipUnless(os.environ.get('TEST_HC_BINARY'), 'Set TEST_HC_BINARY for isolated real hc integration')
class RealCoreTests(unittest.TestCase):
    def test_shell_send_read_create_close_and_api_reconnect(self):
        with tempfile.TemporaryDirectory(prefix='hc-remote-') as directory:
            env = {**os.environ, 'HC_SOCKET': directory + '/core.sock', 'HC_SESSION': 'remote-test',
                   'XDG_CONFIG_HOME': directory + '/config', 'XDG_STATE_HOME': directory + '/state',
                   'XDG_RUNTIME_DIR': directory + '/run'}
            Path(env['XDG_RUNTIME_DIR']).mkdir(mode=0o700)
            binary = os.environ['TEST_HC_BINARY']
            with patch.dict(os.environ, env):
                backend = module.CoreBackend(argparse.Namespace(hc=binary, session='remote-test'))
                try:
                    started = subprocess.run([binary, 'run', '--bg', '--name', 'remote-test', '/bin/sh'], env=env, capture_output=True, timeout=30)
                    self.assertEqual(started.returncode, 0, started.stderr.decode())
                    pane = backend.operate('panes', {})['panes'][0]
                    backend.operate('prompt', {'paneId': pane['id'], 'text': 'printf "CORE_REMOTE_OK\\n"'})
                    backend.close()
                    self.assertIn('CORE_REMOTE_OK', backend.operate('read', {'paneId': pane['id']})['text'])
                    created = backend.operate('create', {'paneId': pane['id'], 'label': 'second'})
                    backend.operate('close', {'paneId': created['paneId'], 'terminalId': created['paneId'], 'confirmed': True})
                    self.assertEqual(len(backend.operate('panes', {})['panes']), 1)
                finally:
                    backend.close()
                    subprocess.run([binary, 'server', 'stop'], env=env, capture_output=True, timeout=20)


if __name__ == '__main__':
    unittest.main()
