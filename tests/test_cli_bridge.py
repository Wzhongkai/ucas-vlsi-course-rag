"""离线 CLI 协议测试，使用独立 Python 子进程模拟两套命令行，不消耗账号额度。"""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import cli_bridge as cli


class BridgeTests(unittest.TestCase):
    def test_inputs(self):
        self.assertTrue(cli.is_cli('agy'))
        self.assertEqual(cli.options('agy')['provider'], 'antigravity')
        for model in ['--help', 'a b', 'a|b', 'a\nb', '../bin', 'm' * 97, None, {}]:
            with self.assertRaises(ValueError):
                cli.options('codex', model)
        for prefs in [{'provider': 'unknown'}, {'cmd': 'new'}, {'api_backup': 1},
                      {'profiles': {'codex': {'api_key': 'ignored'}}}, {'profiles': {'agy': {}}}]:
            with self.assertRaises(ValueError):
                cli.preferences(prefs)
        value = cli.preferences({'provider': 'codex', 'profiles': {'codex': {'thinking': 'high'}}})
        self.assertEqual(value['profiles']['codex']['thinking'], 'high')
        self.assertEqual(value['profiles']['antigravity']['thinking'], 'default')
        self.assertEqual(cli.options('codex',thinking='default')['thinking'], '')
        self.assertNotIn('',cli.catalog()['codex']['levels'])

    def test_models_are_filtered(self):
        rows = cli._models('codex', json.dumps({'models': [
            dict(slug='good', visibility='list', supported_reasoning_levels=[dict(effort='low')]),
            dict(slug='hidden', visibility='hide'), dict(slug='bad id')]}))
        self.assertEqual(rows, [dict(id='good', levels=['low'])])
        rows = cli._models('antigravity', '\x1b[31mmodel-test-high\t标签\x1b[0m\nmodel-test-low\t低\n\n')
        self.assertEqual([x['id'] for x in rows], ['model-test-high', 'model-test-low'])
        self.assertEqual(rows[1]['levels'], ['high', 'low'])
        args = cli._agy_args('model-test-low', 'high', 75)
        self.assertIn('model-test-high', args)
        self.assertNotIn('--effort', args)
        self.assertIn('--effort', cli._agy_args('model', 'low', 75))

    def test_codex_uses_stdin_and_cleans_temp(self):
        text = '输出中文\n$V_{DD}$  < > &  20%  ' * 1300
        script = """
import sys,pathlib,json,os
p=pathlib.Path.cwd()
assert 'DEEPSEEK_API_KEY' not in os.environ
assert 'OPENAI_API_KEY' not in os.environ
assert '--image' in sys.argv and 'read-only' in sys.argv
assert sys.argv[-1]=='-' and '输出中文' not in ' '.join(sys.argv)
assert (p/'problem.png').read_bytes()==b'\\x89PNGdemo'
s=sys.stdin.buffer.read().decode('utf-8')
assert s.count('输出中文')==1300
(p/'answer.txt').write_text('最终答案','utf8')
print(json.dumps(dict(type='item.completed',item=dict(type='agent_message',text='interim'))))
"""
        folders = []
        run = cli._run
        def capture(*a):
            folders.append(a[2])
            return run(*a)
        with patch.object(cli,'executable',return_value=[sys.executable,'-c',script]), \
             patch.object(cli,'_codex_help',return_value='--effort --ephemeral'), \
             patch.object(cli,'_run',side_effect=capture), \
             patch.dict(os.environ, {'DEEPSEEK_API_KEY':'fake','OPENAI_API_KEY':'fake'}):
            answer = cli._turn(cli.options('codex', 'test-1', 'low'), text, base64.b64encode(b'\x89PNGdemo').decode())
        self.assertEqual(answer,'最终答案')
        self.assertFalse(folders[0].exists())

    def test_agy_ndjson_and_fixed_prompt(self):
        script = """
import json,sys
body=json.loads(sys.stdin.buffer.read())
assert body=={'event':'user','message':{'content':'只回复 OK'}}
assert '--disable-slash-commands' in sys.argv
print(json.dumps({'event':'step_update','step_update':{'text_delta':'irrelevant'}}))
print(json.dumps({'event':'result','result':{'status':'SUCCESS','response':'OK'}}))
"""
        with patch.object(cli,'executable',return_value=[sys.executable,'-c',script]):
            self.assertTrue(cli.test_connection(cli.options('agy'))['ok'])
        with self.assertRaises(cli.Unavailable):
            cli._turn(cli.options('agy'),'text','unreadable')

    def test_agy_acp_image_and_text_only(self):
        image='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='
        script="""
import json,sys,pathlib
assert 'acp' in sys.argv and '--sandbox' in sys.argv
def send(**args):
    print(json.dumps(dict(jsonrpc='2.0',**args)),flush=True)
def receive():
    return json.loads(sys.stdin.buffer.readline())
def update(kind,text):
    send(method='session/update',params=dict(sessionId='session',update=dict(sessionUpdate=kind,content=dict(type='text',text=text))))
for name in ['initialize','session/new','session/set_mode','session/set_config_option','session/prompt']:
    msg=receive()
    assert msg['method']==name
    data=msg['params']
    if name=='initialize':
        assert not data['clientCapabilities']
        result=dict(agentCapabilities=dict(promptCapabilities=dict(image=True)))
    if name=='session/new':
        assert not data['mcpServers'] and not list(pathlib.Path.cwd().iterdir())
        result=dict(sessionId='session',modes={'availableModes':[{'id':'plan'}]},
            configOptions=[dict(id='thought_level',options=[dict(value='high')])])
    if name=='session/set_mode':
        assert data['modeId']=='plan'
        result={}
    if name=='session/set_config_option':
        assert data['configId']=='thought_level' and data['value']=='high'
        result={}
    if name=='session/prompt':
        assert data['prompt']==[dict(type='image',data=sys.argv[1],mimeType='image/png'),dict(type='text',text='当前题干')]
        send(id=99,method='session/request_permission',params={})
        assert receive()['result']['outcome']['outcome']=='cancelled'
        update('agent_thought_chunk','不应显示')
        update('agent_message_chunk','图文')
        update('agent_message_chunk','解答')
        result=dict(stopReason=sys.argv[2])
    send(id=msg['id'],result=result)
"""
        for stop in ('end_turn','max_tokens'):
            with self.subTest(stop=stop),patch.object(cli,'executable',return_value=[sys.executable,'-c',script,image,stop]):
                opt=cli.options('agy',thinking='high')
                if stop=='end_turn':
                    self.assertEqual(cli._turn(opt,'当前题干',image,timeout=8),'图文解答')
                else:
                    with self.assertRaises(cli.Unavailable):
                        cli._turn(opt,'当前题干',image,timeout=8)

    def test_incomplete_or_failed_cli_never_shows_log(self):
        msg = 'private-diagnostic'
        for args in [('codex', 1, '', msg, 'partial'),
                     ('codex', 0, '{"type":"turn.started"}', msg, 'partial'),
                     ('codex', 0, '{"type":"turn.failed"}', msg, 'partial'),
                     ('antigravity', 0, '{"event":"step_update","step_update":{"text_delta":"wrong"}}', msg),
                     ('antigravity', 0, '{"event":"result","result":{"status":"FAILED","response":"wrong"}}', msg),
                     ('codex', 0, '', msg, '<think>hidden</think>'),
                     ('codex', 0, '', msg, '<tool_call>')]:
            with self.assertRaises(cli.Unavailable) as e:
                cli._final(*args)
            self.assertNotIn(msg,str(e.exception))
        self.assertEqual(cli._final('codex',0,'','', '<think>hidden</think>right'),'right')
        self.assertEqual(cli._final('antigravity',0,'{"status":"SUCCESS","response":"yes"}',''),'yes')

    def test_timeout_and_missing_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(cli,'executable',return_value=[]), self.assertRaises(cli.Unavailable):
                cli._run('codex', [], tmp)
            with patch.object(cli,'executable',return_value=[sys.executable,'-c','import time;time.sleep(10)']), \
                 self.assertRaisesRegex(cli.Unavailable, '超时'):
                cli._run('codex', [], tmp, timeout=.2)

    def test_login_data_not_returned(self):
        with patch.object(cli,'executable',return_value=['fake']), \
             patch.object(cli,'_status',return_value=(0, 'account@private.test', 'raw')):
            status = cli.status('agy')
        self.assertTrue(status['logged_in'])
        self.assertNotIn('private',json.dumps(status))


if __name__ == '__main__':
    unittest.main()
