import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import core_backend_test as core_tests


@unittest.skipUnless(os.environ.get('TEST_HC_BINARY'), '需要真實 hc')
class RealCoreContextTests(unittest.TestCase):
    def test_real_core_agent_conversation_usage_clear_handover(self):
        binary=os.environ['TEST_HC_BINARY']
        for agent in ('codex','claude'):
            with self.subTest(agent=agent), tempfile.TemporaryDirectory(prefix='hc-context-') as directory:
                root=Path(directory);(root/'run').mkdir(mode=0o700)
                env={**os.environ,'HC_SOCKET':str(root/'core.sock'),'HC_SESSION':'context-test',
                     'XDG_CONFIG_HOME':str(root/'config'),'XDG_STATE_HOME':str(root/'state'),'XDG_RUNTIME_DIR':str(root/'run')}
                with patch.dict(os.environ,env):
                    backend=core_tests.module.CoreBackend(argparse.Namespace(hc=binary,session='context-test',transcript_map=str(root/'map.json')))
                    try:
                        subprocess.run([binary,'run','--bg','--cwd',directory,'--no-parent',sys.executable,str(Path(__file__).with_name('core_agent_fixture.py')),agent],env=env,capture_output=True,check=True,timeout=30)
                        def wait_idle():
                            deadline=time.monotonic()+10
                            while time.monotonic()<deadline:
                                rows=backend.operate('panes',{})['panes']
                                if rows and rows[0]['status']=='idle' and rows[0]['completionSeq']>=getattr(self,'minimum_turn',0):
                                    try: backend.ready(backend.target(rows[0]['id']));return rows[0]
                                    except ValueError:pass
                                time.sleep(.1)
                            self.fail('等待合成 agent 待命逾時')
                        self.minimum_turn=0;pane=wait_idle();identity=pane['id']
                        def mapping(session):
                            (root/'map.json').write_text(json.dumps({identity:{'agent':agent,'sessionId':session,'path':str(root/'synthetic.jsonl')}}))
                        mapping('synthetic-before')
                        self.assertEqual(backend.operate('read',{'paneId':identity,'view':'conversation'})['conversation']['entries'][0]['text'],'合成對話')
                        self.assertEqual(backend.operate('context',{})['usage'][identity]['used'],10000 if agent=='codex' else 50000)
                        def control(action,ticket=None):
                            return backend.operate('contextControl',{'paneId':identity,'action':action,'confirmed':True,**({'ticket':ticket} if ticket else {})})
                        prepared=control('prepare');self.minimum_turn=pane['completionSeq']+1;pane=wait_idle()
                        self.assertTrue((root/prepared['path']).is_file())
                        control('clear',prepared['ticket']);self.minimum_turn=pane['completionSeq']+1;pane=wait_idle()
                        with self.assertRaises(ValueError):backend.operate('read',{'paneId':identity,'view':'conversation'})
                        self.assertTrue(control('ready',prepared['ticket'])['ready'])
                        control('resume',prepared['ticket']);self.minimum_turn=pane['completionSeq']+1;wait_idle()
                        self.assertEqual((root/'resumed').read_text(),prepared['path'])
                        mapping('synthetic-after')
                        self.assertEqual(backend.operate('read',{'paneId':identity,'view':'conversation'})['conversation']['sessionId'],'synthetic-after')
                        sent=[json.loads(line) for line in (root/'received.jsonl').read_text().splitlines()]
                        self.assertEqual(len(sent),3);self.assertEqual(sent[1],'/new' if agent=='codex' else '/clear')
                    finally:
                        backend.close();subprocess.run([binary,'server','stop'],env=env,capture_output=True,timeout=20)
