"""用原始 PDF 和配套讲义建立数据库。默认从数据库回读所有原材料重建，完全离线。"""
import pymupdf as pdf
import argparse,collections,sys,os
from core import *
from solvers import solve,TOOLS
from variants import ITEMS
from contextlib import closing
def gather(slides,course):
    files=[]
    def put(key,f):files.append((key,f.name,f.read_bytes()))
    for ch in range(1,11):
        f,=slides.glob(str(ch)+'.*.pdf')
        alt=course/'课件'/f.name
        if alt.exists() and sha(f.read_bytes())!=sha(alt.read_bytes()):raise RuntimeError(f'教程所依据的 {f.name} 内容不匹配')
        put('pdf'+str(ch),f)
        guide,=(course/'学习教程').glob(f'{ch:02}-*.md')
        put('md'+str(ch),guide)
    put('pdf0',course/'Homework - 2026.pdf')
    for i,name in enumerate(['hw16-1-cmos.svg','hw16-2-domino.svg','hw16-2-domino-direct-input.svg']):
        put(f'fig{i}',course/'figures'/name)
    return files
def page_labels():
    result={}
    for line in (BASE/'notes'/'pages.txt').read_text('utf8').splitlines():
        if not line or line.startswith('#'):continue
        ch,start,data=line.split(' ',2)
        for i,s in enumerate(data.split('｜'),int(start)):
            assert (int(ch),i) not in result and s
            result[int(ch),i]=s
    return result
def paras(s,enc,limit=345):
    # Never silently truncate a long tutorial paragraph or a large LaTeX block.
    parts=[];acc=''
    for p in re.split(r'\n[ \t]*\n',s.strip()):
        p=p.strip()
        if not p:continue
        if enc.tokens(acc+'\n'+p)>limit and acc:
            parts.append(acc);acc=''
        if enc.tokens(p)>limit:
            for sub in re.split('(?<=。)|(?<=\n)',p):
                if acc and enc.tokens(acc+sub)>limit:parts.append(acc);acc=''
                acc+=sub
        else:acc=(acc+'\n\n'+p).strip()
    if acc:parts.append(acc)
    return parts
def clean(raw):
    rows=[]
    for line in raw.splitlines():
        s=re.sub(r'\s+',' ',re.sub('[\ue000-\uf8ff\ufffd]','',line)).strip()
        if not s or re.fullmatch(r'[\d\W]|[a-zA-Z]{1,2}',s):continue
        if re.search(r'[\u3400-\u9fff]|[A-Za-z]{3,}',s):
            if s not in rows:rows.append(s)
    return '\n'.join(rows)
def assemble(files,enc):
    # 公开笔记模式以空文件列表启动，沿用相同的卡片格式与嵌入器。
    study=not files
    aliases=dict(l.split(' ',1) for l in (BASE/'notes'/'terms.txt').read_text('utf8').splitlines() if l.strip())
    docs={k:blob for k,name,blob in files}
    lens={};data=[];page_info=[]
    def put(id,kind,ref,title,body,tool='',params=None,question='',details=None):
        ch,a,b=parse_ref(ref)
        assert 1<=ch<=10 and 1<=a<=b and (study or b<=lens[ch]),(id,ref)
        assert not tool or tool in TOOLS,(id,tool)
        text=f'{NAMES[ch]} {title}\n{body}'
        if id in aliases:text+=' '+aliases[id]
        nt=enc.tokens(text)
        if nt>512:raise RuntimeError(f'{id} {nt} 分词超限，请细分')
        data.append(dict(id=id,kind=kind,chapter=ch,p1=a,p2=b,ref=ref,title=title,body=body,question=question,tool=tool,params=params or {},details=details or {},n_tokens=nt,embed=text))
    labels={} if study else page_labels()
    for ch in (() if study else range(11)):
        with pdf.open(stream=docs['pdf'+str(ch)],filetype='pdf') as doc:
            lens[ch]=len(doc)
            for n,pg in enumerate(doc,1):
                raw=pg.get_text()
                head=labels[ch,n] if ch else '课程作业 · 第'+str(n)+'页'
                page_info.append((ch,n,head,raw))
                if ch:
                    excerpt=clean(raw)
                    body='读图索引 · '+head
                    if excerpt:body+='\n'+excerpt
                    # Retain all raw text in pages.raw including glyphs; keep only readable snippets here.
                    if enc.tokens(body)>435:body=paras(body,enc,415)[0]
                    put(f'P{ch:02}-{n:03}','page',f'{ch}.{n}',head,body)
    if not study:assert len(labels)==sum(lens.values())-lens[0]
    for ch in (() if study else range(1,11)):
        g=docs['md'+str(ch)].decode('utf-8-sig').replace('\r','')
        g=re.sub(r'\[([^\]]+)\]\([^)]+\)',r'\1',g)
        # Imported guide 04 contains VT/FF control characters and a broken LaTeX command.
        # Correct the search copy against the diagram and formula on 4.Wire.pdf p8.
        if ch==4:
            g=g.replace('\x0barepsilon',r'\varepsilon')
            g=re.sub(r'c_\{\s*m fringe\}approx\x0crac.*?\}\.',lambda m:r'c_{\rm fringe}\approx\frac{2\pi\varepsilon_{di}}{\ln(2t_{di}/H+1)}.',g)
        assert not re.search('[\x00-\x08\x0b-\x1f]',g),f'教程 {ch} 含意外控制符'
        for j,part in enumerate(re.split(r'(?m)^## ',g)[1:],1):
            title,body=part.split('\n',1)
            ma=re.search(r'第\s*(\d+)(?:[–—-](\d+))?\s*页',title)
            if ma:a=int(ma[1]);b=int(ma[2] or a)
            else:a,b=1,lens[ch]
            title=title.split('｜')[-1].strip()
            pieces=paras(body,enc)
            for i,s in enumerate(pieces,1):
                if ch==6 and '逻辑努力' in s and 'GBH' in s:
                    s='【符号提醒】本段用常见教材记号 F 表总努力、H 表负载比。第6讲第20页交换了 F 与 H 的含义。\n'+s
                put(f'G{ch:02}-{j:02}-{i:02}','guide',f'{ch}.{a}-{b}',title+(f' · {i}/{len(pieces)}' if len(pieces)>1 else ''),s)
    serial=collections.Counter()
    # 仅原题复算预填原题参数，通用工具保留独立示例。
    hw_examples={'Q16c':dict(upper='A&B',lower='C',en0='!P',en1='P',rhs=''),
                 'Q14':dict(tp0=0.,tp1=70.),'Q17b':dict(driver=1.5)}
    for f in sorted((BASE/'notes').glob('*.cards')):
        for line in f.read_text('utf8').splitlines():
            if not line.strip() or line.startswith('#'):continue
            meta,title,q,how,ex,check=line.split('｜')
            # 行内换行供表格和波形使用，保留其它卡片原有字面内容。
            how,ex,check=(s.replace(r'\n','\n') for s in (how,ex,check))
            ref,*flags=meta.split()
            c=parse_ref(ref)[0]
            homework=next((k for k in flags if k.startswith('Q')),'')
            if study and homework:continue
            tool=next((k for k in flags if not k.startswith('Q')),'')
            if not homework:serial[c]+=1
            id=homework or f'D{c:02}-{serial[c]:02}'
            body=f'问题　{q}\n推导　{how}\n结果与例子　{ex}\n检查　{check}'
            put(id,'homework' if homework else 'method',ref,title,body,tool,params=hw_examples.get(id),question=q,details={'how':how,'example':ex,'check':check})
    for i,(tool,title,vars) in enumerate(ITEMS,1):
        res=solve(tool,vars)
        inp='，'.join(f['label']+'='+str(res['params'][f['name']]) for f in TOOLS[tool]['fields'])
        put(f'E{i:03}','example',res['ref'],title,'给定　'+inp+'\n'+res['steps'],tool,res['params'])
    assert len({r['id'] for r in data})==len(data)
    if not study:assert not set(aliases).difference(r['id'] for r in data)
    return data,page_info,lens
def build():
    p=argparse.ArgumentParser()
    p.add_argument('--slides',type=Path);p.add_argument('--course',type=Path)
    p.add_argument('--full',action='store_true',help='强制重新计算所有向量')
    args=p.parse_args()
    enc=Encoder()
    files=gather(args.slides,args.course) if args.slides and args.course else None
    cache={}
    if DB.exists():
        with closing(read_db()) as old:
            if not files:files=list(old.execute('select key,name,blob from assets'))
            if not args.full and old.execute('select value from meta where key="fingerprint"').fetchone()[0]==enc.hash:
                cache=dict(old.execute('select embed,vec from chunks'))
    if not files:raise SystemExit('首次构建需同时指定 --slides 和 --course')
    write_index(files,enc,cache,DB)

def write_index(files,enc,cache,dest):
    data,pages,lens=assemble(files,enc)
    new=[r['embed'] for r in data if r['embed'] not in cache]
    print('记录',len(data),'需要计算的向量',len(new),'最长分词',max(r['n_tokens'] for r in data),flush=True)
    if new:
        for text,vec in zip(new,enc.encode(new,progress=True)):cache[text]=vec.astype('<f4').tobytes()
    tmp=dest.with_suffix('.building')
    if tmp.exists():tmp.unlink()
    with closing(sqlite3.connect(tmp)) as db:
        db.executescript("""
        CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE assets(key TEXT PRIMARY KEY,name TEXT,blob BLOB,sha256 TEXT);
        CREATE TABLE pages(chapter INTEGER,n INTEGER,heading TEXT,raw TEXT,PRIMARY KEY(chapter,n));
        CREATE TABLE chunks(id TEXT PRIMARY KEY,kind TEXT,chapter INTEGER,p1 INTEGER,p2 INTEGER,ref TEXT,
            title TEXT,body TEXT,question TEXT,tool TEXT,params TEXT,details TEXT,n_tokens INTEGER,
            embed TEXT,vec BLOB NOT NULL CHECK(length(vec)=2048));
        CREATE INDEX by_section ON chunks(chapter,kind,p1);
        """)
        db.executemany('insert into assets values(?,?,?,?)',[(k,name,blob,sha(blob)) for k,name,blob in files])
        db.executemany('insert into pages values(?,?,?,?)',pages)
        for r in data:
            vals=[json.dumps(v,ensure_ascii=False) if isinstance(v,dict) else v for v in r.values()]
            db.execute('insert into chunks values('+','.join('?'*15)+')',vals+[cache[r['embed']]])
        counts=collections.Counter(r['kind'] for r in data)
        meta={'fingerprint':enc.hash,'encoder':MODEL,'pooling':'CLS / L2 / float32 LE / 512','query_prefix':QINS,'counts':json.dumps(counts),'pages':json.dumps(lens)}
        if not files:meta['edition']='study'
        db.executemany('insert into meta values(?,?)',meta.items());db.commit()
        assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
    os.replace(tmp,dest)
    print('完成',counts,dest,flush=True)
if __name__=='__main__':build()
