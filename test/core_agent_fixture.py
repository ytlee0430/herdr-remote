"""Synthetic agent for real hc integration; no model calls or user sessions."""
import json
import os
from pathlib import Path
import re
import sys
import time

agent = sys.argv[1] if len(sys.argv) > 1 else 'codex'
session = 'synthetic-before'

def transcript():
    rows = ([{'type':'session_meta','payload':{'id':session}},
             {'type':'response_item','payload':{'type':'message','role':'assistant','content':[{'type':'output_text','text':'合成對話'}]}},
             {'type':'event_msg','payload':{'type':'token_count','info':{'last_token_usage':{'total_tokens':10000},'model_context_window':400000}}}]
            if agent == 'codex' else [{'type':'assistant','sessionId':session,'uuid':session,'message':{'model':'claude-opus-5-5','content':[{'type':'text','text':'合成對話'}],'usage':{'input_tokens':50000}}}])
    Path('synthetic.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))

def status(state):
    print('\x1b]7501;'+'state='+state+':app='+('claude-code' if agent == 'claude' else agent)+'\x07', end='', flush=True)

def ready():
    status('idle')
    print('\x1b[2J\x1b[H'+('› ' if agent == 'codex' else '❯ \n────────'), end='', flush=True)

transcript();ready()
for raw in sys.stdin:
    text=raw.strip()
    status('working')
    with open('received.jsonl','a') as f:f.write(json.dumps(text)+'\n')
    if text.startswith('Write a concise handover'):
        name=re.search(r'\.herdr/handover-[a-f0-9]+\.md',text).group(0)
        Path('.herdr').mkdir(exist_ok=True);Path(name).write_text('目標：驗證交接；下一步：繼續測試。')
    elif text in ('/new','/clear'):
        session='synthetic-after';transcript()
    elif text.startswith('Read .herdr/'):
        name=text.split()[1];assert Path(name).is_file();Path('resumed').write_text(name)
    time.sleep(.15);ready()
