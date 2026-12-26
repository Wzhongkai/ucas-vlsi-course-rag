"""把本机 PDF 制成独立教材库。源文件、OCR 缓存、嵌入和数据库仅保存在本地。"""
import argparse
from contextlib import closing
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'src'))
import book_pages as pages
from book_text import keywords, page_headings, printed_offset, readable, segments
from core import Encoder, NAMES, sha

TARGET=ROOT/'data'/'textbooks.sqlite3'
MODES=('auto','native','force','zh','eng')
SCHEMA="""
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE books(chapter INTEGER PRIMARY KEY,title TEXT NOT NULL,author TEXT,aliases TEXT,
  pages INTEGER,offset INTEGER,digest TEXT UNIQUE,pdf BLOB NOT NULL);
CREATE TABLE pages(id TEXT PRIMARY KEY,chapter INTEGER REFERENCES books(chapter),p1 INTEGER,
  heading TEXT,body TEXT,method TEXT,UNIQUE(chapter,p1));
CREATE TABLE chunks(id INTEGER PRIMARY KEY,page_id TEXT REFERENCES pages(id),text TEXT,vec BLOB NOT NULL);
CREATE INDEX chunks_by_page ON chunks(page_id);
CREATE VIRTUAL TABLE terms USING fts5(heading,body,content='',tokenize='unicode61');
"""


def sources(files,manifest,mode):
    specs=[]
    for name in files:
        if name.is_dir():
            specs.extend({'path':p} for p in sorted(name.iterdir()) if p.is_file() and p.suffix.lower()=='.pdf')
        else:specs.append({'path':name})
    if manifest:
        entries=json.loads(manifest.read_text(encoding='utf-8-sig'))
        if not isinstance(entries,list):raise ValueError('清单必须为 JSON 数组。')
        for item in entries:
            if not isinstance(item,dict) or not isinstance(item.get('path'),str):
                raise ValueError('每本教材需要一个 path。')
            specs.append(dict(item,path=manifest.parent/Path(item['path']).expanduser()))
    if not 1<=len(specs)<=100-len(NAMES):raise ValueError('请提供至少 1 本、至多 89 本教材。')
    books=[]
    for spec in specs:
        book=pages.inspect(spec['path'])
        if any(b['digest']==book['digest'] for b in books):
            raise ValueError('清单中存在内容重复的 PDF。')
        for key in ('author','title'):
            if key in spec and not isinstance(spec[key],str):raise ValueError(key+' 必须为文字。')
        title=pages.clean(spec.get('title') or Path(book['path']).stem)
        author=pages.clean(spec.get('author',''))
        aliases=spec.get('aliases',[])
        style=spec.get('mode',mode)
        if not title or len(title)>240 or len(author)>150:raise ValueError('请检查书名与作者长度。')
        if style not in MODES:raise ValueError('无效的文字提取模式。')
        if not isinstance(aliases,list) or not all(isinstance(v,str) and 2<=len(v.strip())<=100 for v in aliases):
            raise ValueError('aliases 中每一项应为 2 至 100 字符的书名或作者别名。')
        if 'offset' in spec:
            if not isinstance(spec['offset'],int):raise ValueError('offset 应为整数。')
            book['offset']=spec['offset']
        if 'outline' in spec:
            outline=spec['outline']
            if not isinstance(outline,list) or not all(isinstance(t,list) and len(t)==3 and
                    isinstance(t[0],int) and 1<=t[0]<=12 and isinstance(t[1],str) and
                    isinstance(t[2],int) and 1<=t[2]<=book['pages'] for t in outline):
                raise ValueError('outline 格式为 [[层级, 标题, PDF 页码], ...]。')
            book['outline']=outline
        books.append(dict(book,chapter=len(NAMES)+len(books),title=title,author=author,aliases=aliases,mode=style))
    return books


def add_book(db,book,cache,enc,pending):
    ch=book['chapter']
    records=[pages.load_page(pages.cache_path(cache,book,p,book['mode']),book['digest'],p)
             for p in range(1,book['pages']+1)]
    offset=book['offset'] if 'offset' in book else printed_offset(records)
    path=Path(book['path'])
    db.execute('insert into books values(?,?,?,?,?,?,?,zeroblob(?))',
               (ch,book['title'],book['author'],json.dumps(book['aliases'],ensure_ascii=False),
                book['pages'],offset,book['digest'],path.stat().st_size))
    with db.blobopen('books','pdf',ch,readonly=False) as blob,path.open('rb') as fp:
        while block:=fp.read(1024*1024):blob.write(block)
    if pages.signature(path)!=book['digest']:raise ValueError('PDF 在导入期间发生变化，请重试。')
    indexed=0
    start=len(pending)
    for record,heading in zip(records,page_headings(book),strict=True):
        p=record['page']
        key=f'B{ch:02d}-{p:04d}'
        body=readable(record['lines'])
        db.execute('insert into pages values(?,?,?,?,?,?)',(key,ch,p,heading,body,record['method']))
        before=len(pending)
        for text,combined in segments(body,heading,enc):
            pending.append((key,heading,text,combined))
        indexed+=len(pending)>before
    if not indexed:raise ValueError(book['title']+' 没有可检索文字，扫描版请启用 OCR。')
    print(book['title'],f'总页数 {len(records)}，可检索页 {indexed}，段落 {len(pending)-start}，页码差 {offset}',flush=True)


def vectors(db,cache,enc,pending):
    with closing(sqlite3.connect(cache/'embeddings.sqlite3')) as cached:
        cached.execute('create table if not exists embeddings(k text primary key,vec blob not null)')
        cached.commit()
        total=len(pending)
        for a in range(0,total,120):
            rows=pending[a:a+120]
            keys=[sha((enc.hash+'\n'+row[3]).encode('utf8')) for row in rows]
            found=dict(cached.execute('select k,vec from embeddings where length(vec)=2048 and k in ('+
                                      ','.join('?'*len(keys))+')',keys))
            todo={k:r[3] for k,r in zip(keys,rows) if k not in found}
            if todo:
                encoded=enc.encode(list(todo.values()))
                vecs={k:v.astype('<f4').tobytes() for k,v in zip(todo,encoded,strict=True)}
                cached.executemany('insert or replace into embeddings values(?,?)',vecs.items())
                cached.commit()
                found.update(vecs)
            for idx,(key,(page,heading,text,_)) in enumerate(zip(keys,rows),a+1):
                db.execute('insert into chunks values(?,?,?,?)',(idx,page,text,found[key]))
                db.execute('insert into terms(rowid,heading,body) values(?,?,?)',
                           (idx,' '.join(keywords(heading)),' '.join(keywords(text))))
            print('向量进度',min(a+len(rows),total),'/',total,flush=True)


def build(books,cache,enc,out=TARGET,replace=False):
    out=Path(out)
    cache=Path(cache)
    out.parent.mkdir(parents=True,exist_ok=True)
    cache.mkdir(parents=True,exist_ok=True)
    if out.exists() and not replace:raise FileExistsError('已有教材库，全量重建请明确指定 --replace。')
    fd,name=tempfile.mkstemp(prefix='textbooks-',suffix='.building',dir=out.parent)
    os.close(fd)
    tmp=Path(name)
    try:
        with closing(sqlite3.connect(tmp)) as db:
            db.execute('pragma foreign_keys=on')
            db.executescript(SCHEMA)
            db.executemany('insert into meta values(?,?)',[('schema','textbooks-1'),('fingerprint',enc.hash)])
            pending=[]
            for book in books:add_book(db,book,cache,enc,pending)
            vectors(db,cache,enc,pending)
            db.execute("insert into terms(terms) values('optimize')")
            db.execute("insert into terms(terms) values('integrity-check')")
            db.commit()
            if (not pending or db.execute('pragma quick_check').fetchone()[0]!='ok' or
                db.execute('pragma foreign_key_check').fetchone() or
                db.execute('select count(*) from chunks where length(vec)=2048').fetchone()[0]!=len(pending)):
                raise ValueError('教材索引校验失败。')
        if out.exists() and not replace:raise FileExistsError('目标已存在。')
        tmp.replace(out)
        return len(pending)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf',nargs='*',type=Path,help='PDF 或存放 PDF 的文件夹（仅当前层）')
    parser.add_argument('--manifest',type=Path,help='可选的本地 JSON 清单')
    parser.add_argument('--cache',type=Path,default=ROOT/'data'/'book_cache')
    parser.add_argument('--mode',choices=MODES,default='auto')
    parser.add_argument('--tessdata',type=Path)
    parser.add_argument('--workers',type=int,default=2)
    parser.add_argument('--threads',type=int,default=2)
    parser.add_argument('--replace',action='store_true',help='用本次提供的完整书单替换旧教材库')
    a=parser.parse_args()
    if TARGET.exists() and not a.replace:parser.error('已有教材库，请用完整书单并加 --replace。')
    t=time.monotonic()
    try:
        books=sources(a.pdf,a.manifest,a.mode)
        enc=Encoder()
        with closing(sqlite3.connect(':memory:')) as test:
            test.execute('create virtual table probe using fts5(text)')
        for mode in dict.fromkeys(b['mode'] for b in books):
            group=[b for b in books if b['mode']==mode]
            pages.extract(group,a.cache,a.workers,a.threads,mode,a.tessdata)
        count=build(books,a.cache,enc,replace=a.replace)
    except (ValueError,OSError,RuntimeError,sqlite3.Error) as exc:
        parser.error(str(exc))
    print(f'已导入 {len(books)} 本，{sum(b["pages"] for b in books)} 页，{count} 段，用时 {time.monotonic()-t:.1f} 秒。')
    print('重启本机知识库后，可在“参考教材”中检索。请勿公开教材数据库与缓存。')


if __name__=='__main__':
    multiprocessing.freeze_support()
    main()
