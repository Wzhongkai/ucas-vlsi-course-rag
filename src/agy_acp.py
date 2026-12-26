"""一次性的 agy ACP 读图会话。只发送用户提交的文本和内嵌图片，不给文件系统权限。"""
import json
import queue
import subprocess
import threading
import time


class AcpError(ValueError):
    pass


class ImageUnsupported(AcpError):
    pass


class Client:
    def __init__(self, command, cwd, env, timeout, terminate):
        self.deadline = time.monotonic()+timeout
        self.terminate = terminate
        self.events = queue.Queue(maxsize=512)
        self.index = 0
        self.session = None
        self.chunks = []
        self.closed = threading.Event()
        self.cwd = str(cwd)
        flags = ({'creationflags':subprocess.CREATE_NO_WINDOW} if hasattr(subprocess,'CREATE_NO_WINDOW')
                 else {'start_new_session':True})
        self.proc = subprocess.Popen([*command, 'acp', '--stdio', '--sandbox', '--disable-telemetry',
                                      '--include-default-customizations=false'], cwd=cwd, env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **flags)
        self.reader = threading.Thread(target=self._pump,daemon=True)
        self.reader.start()

    def _pump(self):
        try:
            size = 0
            while not self.closed.is_set():
                line = self.proc.stdout.readline(8*1024*1024)
                size += len(line)
                if not line or size > 24*1024*1024:
                    break
                try:
                    event = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(event,dict):
                    self.events.put(event,timeout=2)
        except (OSError,ValueError,queue.Full):
            pass
        finally:
            try:
                self.events.put(None,timeout=.5)
            except queue.Full:
                pass

    def close(self):
        self.closed.set()
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=2)
        except (OSError,subprocess.TimeoutExpired):
            self.terminate(self.proc)
        self.reader.join(timeout=1)
        self.proc.stdout.close()

    def send(self,**event):
        payload=json.dumps(dict(jsonrpc='2.0',**event),ensure_ascii=False).encode('utf8')+b'\n'
        self.proc.stdin.write(payload)
        self.proc.stdin.flush()

    def call(self,method,**params):
        self.index+=1
        self.send(id=self.index,method=method,params=params)
        while True:
            try:
                event=self.events.get(timeout=max(0,self.deadline-time.monotonic()))
            except queue.Empty:
                raise AcpError('agy 读图超时。') from None
            if event is None:
                raise AcpError('agy 的读图会话已断开。')
            op=event.get('method')
            if op=='session/update':
                args=event.get('params',{})
                change=args.get('update',{})
                if args.get('sessionId')==self.session and change.get('sessionUpdate')=='agent_message_chunk':
                    part=change.get('content',{})
                    if part.get('type')=='text' and isinstance(part.get('text'),str):
                        self.chunks.append(part['text'])
                continue
            if op and 'id' in event:
                if op=='session/request_permission':
                    self.send(id=event['id'],result={'outcome':{'outcome':'cancelled'}})
                else:
                    self.send(id=event['id'],error={'code':-32601,'message':'Method not available'})
                continue
            if event.get('id')!=self.index or op:
                continue
            if event.get('error') or not isinstance(event.get('result'),dict):
                raise AcpError('agy 无法完成读图请求，请检查登录、模型与 ACP 版本。')
            return event['result']

    def start(self,model,effort):
        hello=self.call('initialize',protocolVersion=1,clientCapabilities={},
                        clientInfo={'name':'vlsi-study','version':'1'})
        if hello.get('agentCapabilities',{}).get('promptCapabilities',{}).get('image') is not True:
            raise ImageUnsupported('该版本 agy 未提供原图能力。')
        new=self.call('session/new',cwd=self.cwd,mcpServers=[])
        self.session=new['sessionId']
        if not self.session:
            raise AcpError('agy 未提供会话。')
        modes=new.get('modes') or {}
        if 'plan' not in {x['id'] for x in modes.get('availableModes',[])}:
            raise AcpError('agy 没有可用的只读计划模式。')
        if modes.get('currentModeId')!='plan':
            self.call('session/set_mode',sessionId=self.session,modeId='plan')
        models=new.get('models') or {}
        options={item['id']:item for item in new.get('configOptions',[])}
        if model and model in {x['modelId'] for x in models.get('availableModels',[])}:
            if models.get('currentModelId')!=model:
                self.call('session/set_model',sessionId=self.session,modelId=model)
            model=''
        for key,val in [('model',model),('thought_level',effort)]:
            if val:
                opt=options.get(key,{})
                if val not in [x.get('value') for x in opt.get('options',[])]:
                    raise AcpError('此 agy 读图会话不支持所选模型或思考档位。')
                if val!=opt.get('currentValue'):
                    changed=self.call('session/set_config_option',sessionId=self.session,configId=key,value=val)
                    options.update({item['id']:item for item in changed.get('configOptions',[])})

    def submit(self,prompt,picture,mime):
        blocks=[dict(type='image',data=picture,mimeType=mime),dict(type='text',text=prompt)]
        reply=self.call('session/prompt',sessionId=self.session,prompt=blocks)
        answer=''.join(self.chunks).strip()
        if reply.get('stopReason')!='end_turn' or not answer:
            raise AcpError('agy 未返回完整图文解答。')
        return answer
