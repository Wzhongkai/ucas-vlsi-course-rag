"""显式运行时才安装 4B。可从任意本地路径导入，或下载有完整性校验的权重。"""
import argparse,hashlib,shutil,sys,urllib.request
from pathlib import Path
import planner4b as model

TARGET=model.WEIGHTS
SIZE=2497281120
URL='https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/main/'+TARGET.name

def valid(p):
    if not p.is_file() or p.stat().st_size!=SIZE:return False
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()==model.SHA

def install(source=None):
    model.check_server()
    if valid(TARGET):print('本机 4B 已通过校验。');return
    if TARGET.exists():raise ValueError('同名文件校验未通过，请核对并另行保存后重试。')
    if source is not None:
        source=source.expanduser().resolve()
        if not valid(source):raise ValueError('所选文件与要求的 4B 版本或校验值不一致，未下载其他文件。')
    TARGET.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(TARGET.parent).free<SIZE:raise ValueError('可用磁盘空间不足 2.5 GB。')
    tmp=TARGET.with_suffix('.gguf.part')
    local=[model.ROOT.parent/TARGET.name,model.ROOT.parent.parent/model.ROOT.name/TARGET.name]
    src=source or next((p for p in local if valid(p)),None)
    if src:
        print('发现本机相同 4B 文件，直接复用。');shutil.copyfile(src,tmp)
    elif not valid(tmp):
        print('从 Hugging Face 下载 Qwen3 4B Instruct GGUF，约 2.50 GB。')
        offset=tmp.stat().st_size if tmp.exists() and tmp.stat().st_size<SIZE else 0
        req=urllib.request.Request(URL,headers={'Range':f'bytes={offset}-'} if offset else {})
        with urllib.request.urlopen(req,timeout=120) as res:
            if res.status!=206:offset=0
            if res.status==206 and not res.headers.get('Content-Range','').startswith(f'bytes {offset}-'):raise ValueError('下载范围错误。')
            with tmp.open('ab' if offset else 'wb') as f:
                while chunk:=res.read(2**20):
                    if f.tell()+len(chunk)>SIZE:raise ValueError('文件长度异常。')
                    f.write(chunk);print(f'\r{f.tell()/SIZE:.1%}',end='',flush=True)
        print()
    if not valid(tmp):raise ValueError('下载文件未通过完整性校验。再次运行可重试。')
    tmp.rename(TARGET)
    print('4B 安装完成，重新启动知识库后可自动使用。')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-file',type=Path,help='本机 '+TARGET.name+' 所在路径，仅从此处导入')
    try:install(parser.parse_args().from_file)
    except (ValueError,OSError,KeyboardInterrupt) as exc:
        print('未完成。',str(exc) or '已暂停。');sys.exit(1)
