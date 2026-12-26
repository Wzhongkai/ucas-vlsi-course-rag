"""可选的本机视觉包。按需运行随包 Ollama，独立端口和模型目录。"""
import atexit
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from http.client import HTTPConnection, HTTPException

ROOT=Path(__file__).resolve().parents[2]/'VLSI离线模型'
EXE=ROOT/'bin'/'ollama.exe'
MODELS=ROOT/'models'
NAME='qwen3-vl:8b-instruct'
MANIFEST=MODELS/'manifests'/'registry.ollama.ai'/'library'/'qwen3-vl'/'8b-instruct'
RELEASE='78b3535503c3a79d6b8cd6eb1ae5819497b31b4ce73eac458a7c0bb1be1130ff'
DIGEST='70e58e37beb15464e19aa903dedb2cba828b89c0fb186f75ff2738c7347b96eb'
_guard=threading.Lock()
_process=_port=_temp=None

def available():
    try:
        if not EXE.is_file():return False
        raw=MANIFEST.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=DIGEST:return False
        manifest=json.loads(raw)
        return all((MODELS/'blobs'/r['digest'].replace(':','-')).stat().st_size==r['size']
                   for r in manifest['layers']+[manifest['config']])
    except OSError:
        return False

def stop():
    global _process,_temp
    if _process is not None and _process.poll() is None:
        _process.terminate()
        try:_process.wait(6)
        except subprocess.TimeoutExpired:_process.kill()
    _process=None
    if _temp:
        _temp.cleanup()
        _temp=None

atexit.register(stop)

def endpoint():
    global _process,_port,_temp
    with _guard:
        if _process is not None and _process.poll() is None:
            return f'http://127.0.0.1:{_port}/api/chat'
        if not available():raise ValueError('未找到完整的配套离线模型目录。')
        with EXE.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=RELEASE:
                raise ValueError('随包运行程序校验失败。请重新解压模型包。')
        stop()
        with socket.socket() as port:
            port.bind(('127.0.0.1',0))
            _port=port.getsockname()[1]
        _temp=tempfile.TemporaryDirectory(prefix='vlsi_local_',ignore_cleanup_errors=True)
        env={k:v for k,v in os.environ.items() if not k.upper().startswith('OLLAMA_') and
             k.upper() not in ('ANTHROPIC_API_KEY','DEEPSEEK_API_KEY','OPENAI_API_KEY')}
        env.update(USERPROFILE=_temp.name,HOME=_temp.name,OLLAMA_NO_CLOUD='1',
                   OLLAMA_HOST=f'127.0.0.1:{_port}',OLLAMA_MODELS=str(MODELS),
                   OLLAMA_KEEP_ALIVE='5m',OLLAMA_CONTEXT_LENGTH='12288',OLLAMA_NUM_PARALLEL='1',
                   OLLAMA_VULKAN='1',OLLAMA_NOHISTORY='1')
        try:
            _process=subprocess.Popen([str(EXE),'serve'],cwd=str(EXE.parent),env=env,
                      creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),stdin=subprocess.DEVNULL,
                      stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except OSError:
            stop()
            raise ValueError('无法启动随包 Ollama。请检查文件和系统运行库。') from None
        for _ in range(150):
            if _process.poll() is not None:break
            conn=HTTPConnection('127.0.0.1',_port,timeout=.6)
            try:
                conn.request('GET','/api/tags')
                info=json.loads(conn.getresponse().read())
                if any(r.get('name')==NAME and r.get('digest')==DIGEST for r in info.get('models',[])):
                    return f'http://127.0.0.1:{_port}/api/chat'
            except (OSError,HTTPException,ValueError):pass
            finally:conn.close()
            time.sleep(.12)
        stop()
        raise ValueError('本机视觉服务未就绪。请检查模型目录及系统资源。')
