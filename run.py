"""课程知识库启动器。只有显式 --prepare 会联网下载固定版本的检索模型。"""
from contextlib import closing
import argparse
import hashlib
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
BASE_URL = 'https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781/'
ENCODER = {
    'model.onnx': ('onnx/model.onnx', 94851877, '69a0b846f4f116b5e6aabf9546ea6754d02264f3211a13a1bd69b31b8040749a'),
    'tokenizer.json': ('tokenizer.json', 439125, '48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26'),
}
INDEXES = {'vlsi.sqlite3':'fingerprint', 'course_rag.sqlite3':'encoder', 'solutions.sqlite3':'encoder'}
FINGERPRINT = ':'.join(v[2] for v in ENCODER.values())


def verify(path, name):
    _, size, digest = ENCODER[name]
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest() == digest


def install_encoder(source=None):
    dest = ROOT / 'model'
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as staging:
        todo = []
        for name, (url, size, _) in ENCODER.items():
            target = dest / name
            if verify(target, name):
                continue
            out = Path(staging) / name
            if source:
                file = source / name
                if not file.exists():
                    file = source / 'model' / name
                shutil.copyfile(file, out)
            else:
                print('下载检索模型', name, flush=True)
                with urllib.request.urlopen(BASE_URL + url, timeout=90) as r, out.open('wb') as f:
                    while chunk := r.read(1024 * 1024):
                        if f.tell() + len(chunk) > size:
                            raise ValueError('模型大小超出预期。')
                        f.write(chunk)
            if not verify(out, name):
                raise ValueError(name + ' 和检索索引要求的版本不符。')
            todo.append((out, target))
        for out, target in todo:
            out.replace(target)


def metadata(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as con:
        if con.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError(path.name + ' 数据损坏。')
        meta = dict(con.execute('SELECT key,value FROM meta'))
    field = 'fingerprint' if path.name == 'textbooks.sqlite3' else INDEXES[path.name]
    if meta.get(field) != FINGERPRINT:
        raise ValueError(path.name + ' 的向量模型不匹配。')
    return meta


def replace_indexes(files, *, from_bundle=False):
    # 只允许本仓库的恢复流程升级已发布库，手工导入没有此权限。
    from bundled_data import published_copy
    data = ROOT / 'data'
    for name in files:
        if (data / name).is_file():
            if from_bundle and published_copy(data / name):
                continue
            if name in ('solutions.sqlite3', 'textbooks.sqlite3') or (data / 'solutions.sqlite3').exists():
                raise ValueError('目录中已有私人库，请用新目录导入。')
    touched = []
    try:
        for name, new in files.items():
            dest = data / name
            backup = new.with_suffix('.old')
            if dest.exists():
                dest.replace(backup)
            touched.append((dest, backup))
            new.replace(dest)
    except BaseException:
        for dest, backup in reversed(touched):
            if backup.exists():
                backup.replace(dest)
            else:
                dest.unlink(missing_ok=True)
        raise


def restore_bundled():
    from bundled_data import stage
    data = ROOT / 'data'
    with tempfile.TemporaryDirectory(dir=data) as staging:
        files, kept_books = stage(ROOT / 'database', data, Path(staging), metadata)
        replace_indexes(files, from_bundle=True)
    if kept_books:
        print('课程库已就绪。保留本机已有教材库。')
    else:
        print('完整课程库已就绪，含课件、作业、解题方法和三本教材。本次还原', len(files), '个数据库。')


def import_local(source):
    if (source / 'VLSI知识库' / 'data').is_dir():
        source = source / 'VLSI知识库'
    data = ROOT / 'data'
    if (source / 'data').resolve() == data.resolve():
        raise ValueError('请选择另一份已解压的 VLSI 知识库。')
    with tempfile.TemporaryDirectory(dir=data) as staging:
        files = {}
        for name in INDEXES:
            out = Path(staging) / name
            shutil.copyfile(source / 'data' / name, out)
            if metadata(out).get('edition') == 'study':
                raise ValueError('来源应为原版知识库。')
            files[name] = out
        with closing(sqlite3.connect(files['course_rag.sqlite3'])) as con:
            if con.execute('SELECT count(*) FROM parts').fetchone()[0] != 36:
                raise ValueError('作业解析不完整。')
        optional = source / 'data' / 'textbooks.sqlite3'
        if optional.is_file():
            out = Path(staging) / optional.name
            shutil.copyfile(optional, out)
            if metadata(out).get('schema') != 'textbooks-1':
                raise ValueError('教材库格式不兼容，请从本机 PDF 重新导入。')
            files[optional.name] = out
        install_encoder(source)
        replace_indexes(files)
    print('已导入本机知识库及检索模型，未复制登录信息。')


def build_notes():
    import build
    import exam_index
    from core import Encoder
    data = ROOT / 'data'
    if (data / 'solutions.sqlite3').exists():
        raise ValueError('当前为私人课程库，无法覆盖为笔记版。请在独立目录构建。')
    enc = Encoder()
    with tempfile.TemporaryDirectory(dir=data) as staging:
        chunks = Path(staging) / 'vlsi.sqlite3'
        tools = Path(staging) / 'course_rag.sqlite3'
        build.write_index([], enc, {}, chunks)
        counts = exam_index.create(tools, enc, study_db=chunks)
        metadata(chunks)
        metadata(tools)
        replace_indexes({chunks.name: chunks, tools.name: tools})
    print('公开笔记索引已就绪', counts)


def main():
    p = argparse.ArgumentParser(description='VLSI 课程知识库与 CLI 接口')
    init = p.add_mutually_exclusive_group()
    init.add_argument('--prepare', action='store_true', help='还原完整知识库，下载并校验检索模型')
    init.add_argument('--encoder-from', type=Path, help='从本机 model 文件夹复制检索模型并离线准备知识库')
    init.add_argument('--restore-only', action='store_true', help='仅还原四个 SQLite 数据库，无需联网或安装依赖')
    init.add_argument('--import-local', type=Path, help='从已解压的私有 VLSI知识库 导入数据库与检索模型')
    p.add_argument('--notes-only', action='store_true', help='与 --prepare 或 --encoder-from 一起使用，只建立自编笔记库')
    p.add_argument('--port', type=int, default=18727)
    p.add_argument('--open', action='store_true', help='启动后打开浏览器')
    args = p.parse_args()
    if not 1 <= args.port <= 65535:
        p.error('端口应在 1 至 65535 之间。')
    if args.notes_only and not (args.prepare or args.encoder_from):
        p.error('--notes-only 需要搭配 --prepare 或 --encoder-from。')
    data = ROOT / 'data'
    data.mkdir(exist_ok=True)
    if args.restore_only:
        restore_bundled()
        return
    if args.import_local:
        import_local(args.import_local)
        return
    if args.prepare or args.encoder_from:
        if not args.notes_only:
            restore_bundled()
        elif (data / 'solutions.sqlite3').is_file():
            p.error('本目录已有完整课程库，请在独立目录准备笔记版。')
        install_encoder(args.encoder_from)
        if args.notes_only:
            build_notes()
        else:
            print('检索模型已校验，可运行 python run.py --open。')
        return
    if not all((data / name).is_file() for name in ('vlsi.sqlite3','course_rag.sqlite3')):
        p.error('首次使用请先运行 python run.py --prepare 或指定 --import-local。')
    if not all((ROOT / 'model' / name).is_file() for name in ENCODER):
        p.error('已找到数据库。请运行 python run.py --prepare 或用 --encoder-from 指定本机检索模型。')
    import server
    sys.argv = ['server.py', '--port', str(args.port)] + (['--open'] if args.open else [])
    server.main()


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, sqlite3.Error, ImportError) as exc:
        sys.exit('启动或准备未完成。' + str(exc))
