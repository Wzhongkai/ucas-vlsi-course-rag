"""从仓库内的 gzip 分卷还原固定的四个数据库，只依赖 Python 标准库。"""
from contextlib import closing
import gzip
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import zlib

FILES = ('vlsi.sqlite3', 'course_rag.sqlite3', 'solutions.sqlite3', 'textbooks.sqlite3')
PART_BYTES = 32 * 1024 * 1024
BUFFER = 1024 * 1024

# 只允许替换已发布的原始库。用户改过的答案或尚未合并的 SQLite 事务必须保留。
PREVIOUS_RELEASES = {
    'solutions.sqlite3': (
        {'size': 2846720, 'sha256': '3ef1b7d1d28d17e20d762ef0163a27dab2f9ae4f6b0f4b6c4ef64364a944588b'},
    ),
}


def digest(path):
    with path.open('rb') as fp:
        return hashlib.file_digest(fp, 'sha256').hexdigest()


def valid_record(info):
    return (isinstance(info, dict) and type(info.get('size')) is int and info['size'] > 0
            and isinstance(info.get('sha256'), str)
            and re.fullmatch(r'[0-9a-f]{64}', info['sha256']) is not None)


def manifest(folder):
    path = folder / 'manifest.json'
    if not path.is_file():
        raise ValueError('缺少 database/manifest.json，请完整下载仓库，或用 --prepare --notes-only 建立笔记库。')
    spec = json.loads(path.read_text(encoding='utf8'))
    if not isinstance(spec, dict) or spec.get('version') != 1 or not isinstance(spec.get('files'), dict):
        raise ValueError('无法识别数据库清单。')
    files = spec['files']
    if set(files) != set(FILES):
        raise ValueError('清单中的数据库名称不符合要求。')
    for name, info in files.items():
        if not valid_record(info):
            raise ValueError('数据库校验信息不完整。')
        parts = info.get('parts')
        count = (info['size'] + PART_BYTES - 1) // PART_BYTES
        if not isinstance(parts, list) or len(parts) != count:
            raise ValueError(name + ' 的分卷数量与文件大小不符。')
        for i, part in enumerate(parts, 1):
            expected = name + (f'.part{i:03d}' if count > 1 else '') + '.gz'
            if not valid_record(part) or part.get('name') != expected:
                raise ValueError('分卷描述不符，预期文件为 ' + expected)
    return files


def matches(path, record):
    return path.is_file() and path.stat().st_size == record['size'] and digest(path) == record['sha256']


def published_copy(path):
    return (not path.is_symlink()
            and not any(path.with_name(path.name + suffix).exists() for suffix in ('-wal', '-shm', '-journal'))
            and any(matches(path, record) for record in PREVIOUS_RELEASES.get(path.name, ())))


def unpack(folder, record, dest):
    """每卷独立解压，限制解压长度，流式校验最终的 SQLite 文件。"""
    total = hashlib.sha256()
    written = 0
    with dest.open('xb') as output:
        for part in record['parts']:
            path = folder / part['name']
            if not matches(path, part):
                raise ValueError('分卷缺失或损坏，请重新下载 database/' + path.name)
            remaining = min(PART_BYTES, record['size'] - written)
            try:
                with gzip.open(path, 'rb') as src:
                    while block := src.read(min(BUFFER, remaining + 1)):
                        if len(block) > remaining:
                            raise ValueError('分卷解压后超出声明长度。')
                        output.write(block)
                        total.update(block)
                        remaining -= len(block)
                        written += len(block)
            except (EOFError, gzip.BadGzipFile, zlib.error) as exc:
                raise ValueError('无法解压分卷 ' + path.name) from exc
            if remaining:
                raise ValueError('分卷解压不完整 ' + path.name)
    if written != record['size'] or total.hexdigest() != record['sha256']:
        raise ValueError(dest.name + ' 整库校验失败。')


def _study_db(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        if path.name == 'vlsi.sqlite3':
            return dict(db.execute('SELECT key,value FROM meta')).get('edition') == 'study'
        if path.name == 'course_rag.sqlite3':
            # 旧版第二个笔记索引没有 edition 字段，课件和作业均为空。
            return not db.execute('SELECT 1 FROM pages LIMIT 1').fetchone() and not db.execute(
                'SELECT 1 FROM parts LIMIT 1').fetchone()
    return False


def stage(folder: Path, data: Path, temporary: Path, metadata):
    """更新旧笔记版和未修改的已知发行版，保留自建教材库。"""
    files = manifest(folder)
    changed = {}
    kept_books = False
    for name in FILES:
        dest = data / name
        if dest.exists():
            if matches(dest, files[name]):
                continue
            if name == 'textbooks.sqlite3':
                if metadata(dest).get('schema') != 'textbooks-1':
                    raise ValueError('已有教材库版本不兼容，请先备份并使用独立目录。')
                kept_books = True
                continue
            if not published_copy(dest) and ((data / 'solutions.sqlite3').exists() or not _study_db(dest)):
                raise ValueError('已有不同的课程库，已保留原文件。请在新的项目目录准备完整库。')
        tmp = temporary / name
        unpack(folder, files[name], tmp)
        meta = metadata(tmp)
        if name == 'textbooks.sqlite3' and meta.get('schema') != 'textbooks-1':
            raise ValueError('教材库格式无法识别。')
        if meta.get('edition') == 'study':
            raise ValueError('随仓库提供的课程库不完整。')
        changed[name] = tmp
    return changed, kept_books
