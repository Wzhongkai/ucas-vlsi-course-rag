"""使用真实本地向量库与 HTTP 请求，替换所有计费调用和可选本机推理。"""
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch
import urllib.request
import urllib.error
import http.cookiejar

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import cli_bridge as cli
from providers import ModelUnavailable
from server import Handler, ThreadingHTTPServer
from search import Library

Q = '为什么保持时间违例不能用降低工作频率解决？'
IMAGE = ('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
API = dict(provider='deepseek', model='deepseek-flash', thinking='off')
LOCAL = dict(provider='ollama', model='local-test')
LOCAL_RESULT = {'message': {'content': '本机已有答案'}, 'done': True}
ONLINE_RESULT = {'choices': [{'message': {'content': '在线备用答案'}, 'finish_reason': 'stop'}]}


class CliRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.srv.lib = Library()
        cls.url = 'http://127.0.0.1:%d/api/' % cls.srv.server_port
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.thread.join()

    def setUp(self):
        self.client = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                         urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.turn = self.enterContext(patch('cli_bridge._turn', return_value='来自 CLI 的结论'))
        self.send = self.enterContext(patch('providers._send', return_value=ONLINE_RESULT))
        self.enterContext(patch('cli_bridge._status', side_effect=AssertionError('禁止真实 CLI')))
        self.enterContext(patch('planner4b.available',return_value=False))
        self.enterContext(patch('portable.available',return_value=False))
        self.enterContext(patch('keystore.lookup',return_value='test-only'))
        self.enterContext(patch.dict('os.environ',{'DEEPSEEK_API_KEY':'test-only'}))
        self.enterContext(patch('keystore.saved',return_value=[]))
        self.enterContext(patch('server.read_mux',return_value=None))
        self.read = self.enterContext(patch('server.transcribe_image',return_value=Q))

    def call(self, endpoint='answer', **payload):
        data = json.dumps(payload, ensure_ascii=False).encode()
        req = urllib.request.Request(self.url + endpoint, data, {'Content-Type':'application/json'})
        with self.client.open(req, timeout=15) as result:
            return json.load(result)

    def ask(self, **options):
        data = dict(q=Q, provider='codex', allow_cloud=True, use_4b=False)
        data.update(options)
        return self.call(**data)

    def photo(self, **options):
        data = dict(q='', has_image=True, images=[IMAGE], allow_cloud_image=True, fallback=LOCAL)
        data.update(options)
        return self.ask(**data)

    def test_no_cloud_permission_no_execution(self):
        for data in [dict(allow_cloud=False), dict(allow_cloud=1), dict(images=[IMAGE]),
                     dict(images=['oops'],allow_cloud_image=True), dict(api_key='test'), dict(model='--help'),
                     dict(api_fallback=dict(API,api_key='test')), dict(api_fallback=LOCAL),
                     dict(fallback=API), dict(api_fallback=dict(API,endpoint='http://example.com/'))]:
            with self.subTest(data=data), self.assertRaises(urllib.error.HTTPError) as e:
                self.ask(**data)
            self.assertEqual(e.exception.code, 400)
            e.exception.close()
        self.turn.assert_not_called()
        self.send.assert_not_called()
        self.read.assert_not_called()

    def test_fixed_prompt_control(self):
        for name in ('codex','agy','antigravity'):
            self.turn.return_value = 'OK'
            self.assertTrue(self.call(name+'/test',allow_cloud=True)['ok'])
            self.assertEqual(self.turn.call_args.args[1],cli.TEST_PROMPT)
        self.turn.reset_mock()
        for data in [dict(),dict(allow_cloud=True,q='custom'),dict(allow_cloud=True,path='raw')]:
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.call('cli/test',provider='codex',**data)
            e.exception.close()
        self.turn.assert_not_called()

    def test_settings_and_unconsumed_backup_key(self):
        marker = 'unit-test-temporary'
        choice = self.call('settings',**API, api_key=marker,
                           cli={'provider':'agy','profiles':{'codex':{'model':'manual-id'}}})
        self.assertEqual(choice['cli']['provider'],'antigravity')
        self.assertNotIn(marker,json.dumps(choice))
        first = self.ask(api_fallback=dict(API,use_temporary=True))
        self.assertTrue(first['generated'])
        self.assertTrue(first['references'])
        self.assertEqual(first['provider'],'codex')
        self.assertTrue(self.srv.keys)
        self.assertIn(Q,self.turn.call_args.args[1])
        self.assertIn('课程资料与计算依据',self.turn.call_args.args[1])
        self.assertNotIn(marker,str(self.turn.call_args))
        self.send.assert_not_called()
        self.turn.side_effect = cli.Unavailable('未登录')
        second = self.ask(api_fallback=dict(API,use_temporary=True))
        self.assertEqual(second['provider'],'deepseek')
        self.assertEqual(second['fallback_from'],'codex')
        self.assertIn(marker,self.send.call_args.args[1]['Authorization'])
        self.assertFalse(self.srv.keys)
        self.assertNotIn(marker,json.dumps(second))

    def test_fallback_order_and_next_question(self):
        self.turn.side_effect = [cli.Unavailable('超时'), '下一题正常']
        self.send.side_effect = [ModelUnavailable('离线'), LOCAL_RESULT]
        doc = self.ask(provider='agy', api_fallback=API, fallback=LOCAL)
        self.assertEqual(doc['provider'],'ollama')
        self.assertEqual(doc['fallback_chain'],['antigravity','deepseek'])
        self.assertEqual(self.send.call_count,2)
        self.assertTrue(self.send.call_args_list[0].args[0].startswith('https://'))
        self.assertTrue(self.send.call_args.args[0].startswith('http://127.0.0.1'))
        self.assertEqual(self.send.call_args.args[1],{})
        next_doc = self.ask(provider='agy', api_fallback=API, fallback=LOCAL)
        self.assertEqual(next_doc['provider'],'antigravity')
        self.assertEqual(self.send.call_count,2)

    def test_local_only_backup_and_no_model(self):
        self.turn.side_effect = cli.Unavailable('缺少 CLI')
        self.send.return_value = LOCAL_RESULT
        doc = self.ask(fallback=LOCAL)
        self.assertEqual(doc['provider'],'ollama')
        self.assertEqual(self.send.call_count,1)
        self.assertTrue(self.send.call_args.args[0].startswith('http://127.0.0.1'))
        doc = self.ask()
        self.assertTrue(doc['from_tools'])
        self.assertEqual(self.send.call_count,1)

    def test_cli_images(self):
        first = self.photo()
        self.assertEqual(first['image_mode'],'original')
        self.assertEqual(self.turn.call_args.args[2],IMAGE)
        self.read.side_effect=['[有图] 读图写逻辑函数。','上面是与非门，下面是反相器，传输门由选择信号控制。']
        second = self.photo(provider='agy')
        self.assertEqual(second['image_mode'],'transcript')
        _,prompt,pic = self.turn.call_args.args
        self.assertIsNone(pic)
        self.assertIn('读图写逻辑函数',prompt)
        self.assertIn('上面是与非门',prompt)
        self.assertNotIn(IMAGE,prompt)
        self.send.assert_not_called()

    def test_no_diagram_no_invented_answer(self):
        self.read.side_effect = ['[有图] 如图所示，写出逻辑函数。','无图']
        self.send.side_effect = [ModelUnavailable('失败')]
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.photo(provider='agy')
        e.exception.close()
        self.assertEqual(self.read.call_count,2)
        self.turn.assert_not_called()

    def test_image_preread_does_not_repeat_failed_cli(self):
        self.turn.side_effect = cli.Unavailable('超时')
        self.call('settings',**API,api_key='temporary-photo-key')
        self.send.side_effect = [{'choices':[dict(message=dict(content=Q),finish_reason='stop')]},ONLINE_RESULT]
        d = self.photo(fallback=None,api_fallback=dict(API,use_temporary=True))
        self.assertEqual(d['provider'],'deepseek')
        self.assertEqual(d['image_text'],Q)
        self.assertEqual(self.turn.call_count,1)
        self.assertEqual(self.send.call_count,2)
        self.assertFalse(self.srv.keys)

    def test_compound_calculation_is_authoritative(self):
        question='等扇出的四级反相器链，Ci=2fF，γ=1，tp0=5ps，总延时=60ps，VDD=2V，α=0.5，f=1GHz，求末端负载的动态功耗。'
        self.turn.return_value='用等扇出关系找出末级负载，再结合活动率计算动态功耗。'
        doc=self.ask(q=question)
        self.assertTrue(doc['explained'])
        self.assertAlmostEqual(doc['pipeline']['outputs']['power']['value'],64)
        self.assertIn('64',doc['answer'])
        self.turn.reset_mock()
        bad=self.ask(q=question.replace('VDD','CL=18fF，VDD'))
        self.assertTrue(bad['pipeline']['blocked'])
        self.turn.assert_not_called()


if __name__ == '__main__':
    unittest.main()
