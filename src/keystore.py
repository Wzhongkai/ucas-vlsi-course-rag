"""将云端 API Key 保存在当前 Windows 用户加密保护的本地文件中。"""
import json, os, tempfile, threading
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
FILE = BASE / 'data' / 'cloud_keys.dat'
_LOCK = threading.RLock()

if os.name == 'nt':
    import ctypes as _ct
    from ctypes import wintypes as _wt

    class _Blob(_ct.Structure):
        _fields_ = [('length', _wt.DWORD), ('data', _ct.c_void_p)]

    _crypt = _ct.WinDLL('crypt32', use_last_error=True)
    _kernel = _ct.WinDLL('kernel32', use_last_error=True)
    _kernel.LocalFree.argtypes = [_ct.c_void_p]
    _kernel.LocalFree.restype = _ct.c_void_p
    for _fn in (_crypt.CryptProtectData, _crypt.CryptUnprotectData):
        _fn.argtypes = [_ct.POINTER(_Blob), _ct.c_void_p, _ct.c_void_p, _ct.c_void_p, _ct.c_void_p, _wt.DWORD, _ct.POINTER(_Blob)]
        _fn.restype = _wt.BOOL

    def _protect(value: bytes, encrypt: bool) -> bytes:
        buf = _ct.create_string_buffer(value)
        source = _Blob(len(value), _ct.addressof(buf))
        out = _Blob()
        fn = _crypt.CryptProtectData if encrypt else _crypt.CryptUnprotectData
        if not fn(_ct.byref(source), None, None, None, None, 1, _ct.byref(out)):
            raise ValueError('无法读取或保存本机加密密钥文件，请重新填写密钥。')
        try:
            return _ct.string_at(out.data, out.length)
        finally:
            _kernel.LocalFree(out.data)
else:
    def _protect(value: bytes, encrypt: bool) -> bytes:
        raise ValueError('当前系统不支持本机加密持久化，请改用环境变量或会话密钥。')


def _load() -> dict:
    with _LOCK:
        if not FILE.is_file() or not FILE.stat().st_size:
            return {}
        try:
            data = json.loads(_protect(FILE.read_bytes(), False).decode('utf-8'))
            if isinstance(data, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
                return data
        except (OSError, ValueError, UnicodeDecodeError):
            pass
        return {}


def _write(data: dict) -> None:
    with _LOCK:
        if not data:
            try:
                FILE.unlink(missing_ok=True)
            except OSError:
                raise ValueError('未能清除本地密钥文件，请检查目录权限。') from None
            return
        payload = _protect(json.dumps(data, ensure_ascii=False).encode('utf-8'), True)
        dest = None
        try:
            FILE.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=FILE.parent, delete=False) as f:
                dest = Path(f.name)
                f.write(payload)
            os.replace(dest, FILE)
        except OSError:
            if dest:
                dest.unlink(missing_ok=True)
            raise ValueError('无法写入本地密钥文件，请将知识库放到可写目录。') from None


def lookup(provider: str) -> str:
    if not isinstance(provider, str) or not provider:
        return ''
    return _load().get(provider, '')


def saved() -> list:
    return sorted(_load().keys())


def save(provider: str, key: str) -> None:
    with _LOCK:
        data = _load()
        data[provider] = key
        _write(data)


def remove(provider: str) -> None:
    with _LOCK:
        data = _load()
        if provider in data:
            del data[provider]
            _write(data)
