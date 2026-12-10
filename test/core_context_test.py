import json
from pathlib import Path
import unittest
import core_backend_test as core_tests
module = core_tests.module


class CoreContextTests(unittest.TestCase):
    setUp = core_tests.CoreBackendTests.setUp
    state = core_tests.CoreBackendTests.state
    pane = core_tests.CoreBackendTests.pane

    def configure(self, agent='codex', session='session-one'):
        state = self.state()
        terminal = state['terminals']['t1']
        terminal.update(cwd=self.tmp.name, foreground={'pid': 201, 'cwd': self.tmp.name}, status={'app': agent, 'state': 'idle'})
        state['text'] = '› \n' if agent == 'codex' else '❯ \n────────\n'
        self.path.write_text(json.dumps(state))
        identity = self.pane()['id']
        transcript = Path(self.tmp.name) / 'conversation.jsonl'
        if agent == 'codex':
            rows = [{'type':'session_meta','payload':{'id':session}},
                    {'type':'response_item','payload':{'type':'message','role':'assistant','content':[{'type':'output_text','text':'測試對話'}]}},
                    {'type':'event_msg','payload':{'type':'token_count','info':{'last_token_usage':{'total_tokens':10000},'model_context_window':400000}}}]
        else:
            rows = [{'type':'assistant','sessionId':session,'uuid':'a','message':{'model':'claude-opus-5-5','content':[{'type':'text','text':'測試對話'}],'usage':{'input_tokens':50000}}}]
        transcript.write_text(''.join(json.dumps(r)+'\n' for r in rows))
        mapping = Path(self.tmp.name) / 'mapping.json'
        mapping.write_text(json.dumps({identity:{'agent':agent,'sessionId':session,'path':str(transcript),'foregroundPid':201}}))
        self.backend.args.transcript_map = str(mapping)
        return identity

    def control(self, identity, action, ticket=None):
        return self.backend.operate('contextControl',{'paneId':identity,'action':action,'confirmed':True,**({'ticket':ticket} if ticket else {})})

    def idle(self):
        s=self.state();s['text']='› \n';self.path.write_text(json.dumps(s))

    def test_mapped_conversations_context_and_reload(self):
        for agent, percent in [('codex',2.5),('claude',5)]:
            identity=self.configure(agent)
            result=self.backend.operate('read',{'paneId':identity,'view':'conversation'})
            self.assertEqual(result['conversation']['entries'][0]['text'],'測試對話')
            self.assertEqual(result['conversation']['bindingSource'],'manual')
            self.assertEqual(self.backend.operate('context',{})['usage'][identity]['percent'],percent)
        Path(self.backend.args.transcript_map).write_text('{}')
        with self.assertRaises(ValueError): self.backend.operate('read',{'paneId':identity,'view':'conversation'})

    def test_screen_fallback_and_invalid_session(self):
        identity=self.configure()
        mapping=json.loads(Path(self.backend.args.transcript_map).read_text());mapping[identity]['sessionId']='wrong'
        Path(self.backend.args.transcript_map).write_text(json.dumps(mapping))
        with self.assertRaises(ValueError):self.backend.operate('read',{'paneId':identity,'view':'conversation'})
        s=self.state();s['text']='› \n 72% context left';self.path.write_text(json.dumps(s))
        usage=self.backend.operate('context',{})['usage'][identity]
        self.assertEqual((usage['percent'],usage['source']),(28,'screen'))

    def test_migration_verifies_file_then_clears_and_resumes_once(self):
        identity=self.configure();prepared=self.control(identity,'prepare');ticket=prepared['ticket']
        self.idle()
        with self.assertRaises(OSError):self.control(identity,'clear',ticket)
        self.assertEqual(len(self.state()['sends']),1)
        handover=Path(self.tmp.name)/prepared['path'];handover.parent.mkdir();handover.write_text('目標與下一步')
        self.control(identity,'clear',ticket)
        with self.assertRaises(ValueError):self.backend.operate('read',{'paneId':identity,'view':'conversation'})
        self.assertEqual(self.state()['sends'][-1],'/new')
        self.idle();self.assertTrue(self.control(identity,'ready',ticket)['ready'])
        self.control(identity,'resume',ticket)
        self.assertIn(prepared['path'],self.state()['sends'][-1])
        self.idle()
        with self.assertRaises(ValueError):self.control(identity,'resume',ticket)
        self.assertEqual(len(self.state()['sends']),3)
        self.configure(session='session-two')
        self.assertEqual(self.backend.operate('read',{'paneId':identity,'view':'conversation'})['conversation']['sessionId'],'session-two')

    def test_draft_blocked_unknown_and_changed_process_stop_migration(self):
        identity=self.configure()
        for status,text in [('working','› '),('blocked','› '),('unknown','› '),('idle','› existing draft')]:
            s=self.state();s['terminals']['t1']['status']['state']=status;s['text']=text;self.path.write_text(json.dumps(s))
            with self.assertRaises(ValueError):self.control(identity,'prepare')
        self.assertNotIn('sends',self.state())
        self.configure();ticket=self.control(identity,'prepare')['ticket'];self.idle()
        s=self.state();s['terminals']['t1']['foreground']['pid']=202;self.path.write_text(json.dumps(s))
        with self.assertRaises(ValueError):self.control(identity,'clear',ticket)
        with self.assertRaises(ValueError):self.backend.operate('read',{'paneId':identity,'view':'conversation'})

    def test_symlink_handover_and_changed_content_are_rejected(self):
        identity=self.configure();prepared=self.control(identity,'prepare');ticket=prepared['ticket'];self.idle()
        path=Path(self.tmp.name)/prepared['path'];path.parent.mkdir();other=Path(self.tmp.name)/'other';other.write_text('交接')
        path.symlink_to(other)
        with self.assertRaises(OSError):self.control(identity,'clear',ticket)
        path.unlink();path.write_text('交接');self.control(identity,'clear',ticket);self.idle();path.write_text('被修改')
        with self.assertRaises(ValueError):self.control(identity,'resume',ticket)
        self.assertEqual(len(self.state()['sends']),2)

    def test_clear_command_matches_agent_and_requires_confirmation(self):
        identity=self.configure('claude')
        with self.assertRaises(ValueError):self.backend.operate('prompt',{'paneId':identity,'text':'/new'})
        with self.assertRaises(ValueError):self.backend.operate('contextControl',{'paneId':identity,'action':'clear'})
        self.control(identity,'clear');self.assertEqual(self.state()['sends'],['/clear'])

    def test_reconnect_keeps_old_session_invalidated(self):
        identity=self.configure();self.control(identity,'clear')
        successor=module.CoreBackend(self.backend.args)
        self.addCleanup(successor.close)
        successor.operate('panes',{})
        with self.assertRaisesRegex(ValueError,'已清空'):
            successor.operate('read',{'paneId':identity,'view':'conversation'})
