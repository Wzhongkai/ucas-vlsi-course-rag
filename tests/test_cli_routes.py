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
        self.four = self.enterContext(patch('planner4b.available',return_value=False))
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
        for name in ('codex','agy'):
            with self.subTest(name=name):
                doc = self.photo(provider=name,q='改成 R=42 kΩ，请解答。',image_input='edited')
                self.assertEqual(doc['image_mode'],'original')
                _,prompt,pic = self.turn.call_args.args
                self.assertEqual(pic,IMAGE)
                self.assertIn('R=42 kΩ',prompt)
                self.assertIn('手动修订',prompt)
                self.assertNotIn(IMAGE,prompt)
        self.read.assert_not_called()
        self.send.assert_not_called()

    def test_no_diagram_no_invented_answer(self):
        doc=self.photo(provider='agy',fallback=None)
        self.assertEqual(doc['image_mode'],'original')
        self.turn.side_effect=cli.Unavailable('不支持读图')
        doc=self.photo(provider='agy',fallback=None)
        self.assertTrue(doc['pipeline']['blocked'])
        self.assertEqual(doc['provider'],'tools')
        self.assertIn('待核对',doc['answer'])
        self.read.assert_not_called()

    def test_image_preread_does_not_repeat_failed_cli(self):
        self.turn.side_effect = cli.Unavailable('超时')
        self.call('settings',**API,api_key='temporary-photo-key')
        self.send.return_value=ONLINE_RESULT
        d = self.photo(fallback=None,api_fallback=dict(API,use_temporary=True))
        self.assertEqual(d['provider'],'deepseek')
        self.assertEqual(d['image_mode'],'original')
        self.assertIn(IMAGE,json.dumps(self.send.call_args.args[2]))
        self.assertEqual(self.turn.call_count,1)
        self.assertEqual(self.send.call_count,1)
        self.assertFalse(self.srv.keys)

    def test_image_services_receive_one_image_and_current_text(self):
        from providers import IMAGE_MODELS
        responses=dict(deepseek=ONLINE_RESULT,
            openai={'output':[dict(type='message',content=[dict(type='output_text',text='已解答')])]},
            anthropic={'content':[dict(type='text',text='已解答')]})
        for code,models in IMAGE_MODELS.items():
            with self.subTest(code=code),patch('picture_text.inspect_picture',side_effect=AssertionError('不得二次识别')):
                self.send.reset_mock()
                self.send.return_value=responses[code]
                doc=self.photo(provider=code,model=models[0],pipeline=True,fallback=None,image_input='edited',
                               q='改了电容为 C=17pF。求其充放电规律。',api_key='mock-only')
                self.assertEqual(doc['provider'],code)
                payload=json.dumps(self.send.call_args.args[2],ensure_ascii=False)
                self.assertEqual(payload.count(IMAGE),1)
                self.assertIn('C=17pF',payload)
                self.assertEqual(self.send.call_count,1)
        self.read.assert_not_called()
        self.turn.assert_not_called()

    def test_local_ocr_never_enters_model_or_reuses_request(self):
        with patch('picture_text.available',return_value=True),patch('picture_text.inspect_picture',return_value={'editable':'原始题面'}) as read:
            self.assertEqual(self.call('ocr',images=[IMAGE])['editable'],'原始题面')
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.call('ocr',images=[IMAGE],allow_cloud=True)
            e.exception.close()
            read.assert_called_once()
        self.read.assert_not_called()
        self.turn.assert_not_called()
        self.send.assert_not_called()

    def test_current_text_overrides_ocr_even_without_diagram(self):
        import planner4b,providers
        builtin=dict(provider='qwen4b',model=planner4b.NAME)
        self.four.return_value=True
        self.enterContext(patch.dict(providers.PROVIDERS,
                   {'qwen4b':dict(models=[planner4b.NAME],levels={'default':'本机'},name='测试')}))
        self.enterContext(patch('picture_text.inspect_picture',side_effect=AssertionError('不要覆盖编辑')))
        write=self.enterContext(patch('planner4b.answer',return_value='用电阻乘电容求时间常数。'))
        for status,r,c in [('prefilled',6,7),('edited',12,11)]:
            with self.subTest(status=status):
                text=f'一阶 RC，R={r}kΩ，C={c}pF，求时间常数。'
                doc=self.photo(**builtin,q=text,image_input=status,allow_cloud=False,fallback=None)
                self.assertEqual(doc['provider'],'qwen4b')
                self.assertTrue(doc['explained'])
                self.assertEqual(doc['image_mode'],'transcript')
                self.assertIn(text,write.call_args.args[1])
                self.assertNotIn(IMAGE,write.call_args.args[1])
                tau=doc['pipeline']['outputs']['tau']
                self.assertAlmostEqual(tau['value']*{'ps':1e-3,'ns':1,'s':1e9}[tau['unit']],r*c)
        self.turn.assert_not_called()
        self.read.assert_not_called()
        self.send.assert_not_called()
        self.turn.side_effect=cli.Unavailable('不可用')
        self.send.side_effect=ModelUnavailable('离线')
        for extra in (dict(provider='agy',api_fallback=API),dict(**API,pipeline=True)):
            with self.subTest(route=extra['provider']):
                self.send.reset_mock()
                doc=self.photo(q=text,image_input='edited',fallback=builtin,**extra)
                self.assertEqual(doc['provider'],'qwen4b')
                self.assertEqual(doc['image_mode'],'transcript')
                self.assertTrue(doc['fallback_from'])
                self.assertEqual(self.send.call_count,1)
                self.assertNotIn(IMAGE,write.call_args.args[1])
        self.read.assert_not_called()

    def test_transmission_gate_edits_recompute_and_check_polarity(self):
        from circuit_reader import mux_record
        shape=mux_record(dict(upper='U+V',lower='W',en0='S',en1='!S',rhs=''))
        text='写出输出逻辑函数。\n【图中信息】\n'+shape['text']
        doc=self.call('pipeline',q=text,images=[IMAGE],image_input='edited',use_4b=False)
        self.assertFalse(doc['pipeline'].get('image_review'))
        self.assertEqual(doc['pipeline']['outputs']['out']['value'],'(S)&!(U+V)+(!S)&!(W)')
        bad=self.call('answer',pipeline=True,q=text.replace('!S','S'),images=[IMAGE],image_input='edited',use_4b=False)
        self.assertTrue(bad['pipeline']['blocked'])
        self.assertIn('互补',bad['answer'])
        self.turn.assert_not_called()
        self.send.assert_not_called()

    def test_image_to_static_expression_without_any_model(self):
        import base64
        from diagram_factory import static_gate
        raw=base64.b64encode(static_gate((['X','Y'],'Z'))).decode()
        scan=self.call('ocr',images=[raw])
        self.assertEqual(scan['diagram']['kind'],'static')
        result=self.call('answer',pipeline=True,q=scan['editable'],images=[raw],image_input='prefilled',exclude_homework=True)
        self.assertEqual(result['provider'],'tools')
        self.assertEqual(result['pipeline']['outputs']['out']['value'],'!(X&Y+Z)')
        self.assertIn('P_{',result['answer'])
        bad=self.call('answer',pipeline=True,q=scan['editable'].replace('X&Y+Z','X+Y+Z'),images=[raw],image_input='edited')
        self.assertTrue(bad['pipeline']['blocked'])
        self.turn.assert_not_called()
        self.send.assert_not_called()
        self.read.assert_not_called()

    def test_cloud_photo_does_not_load_local_planner(self):
        self.four.return_value=True
        with patch('planner4b.choose',side_effect=AssertionError('不应先加载本地模型')):
            doc=self.photo(q='一阶 RC，R=73kΩ，C=21pF，求时间常数。',use_4b=True,image_input='prefilled')
        self.assertEqual(doc['image_mode'],'original')
        self.assertEqual(doc['answer'],'来自 CLI 的结论')
        self.send.assert_not_called()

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
