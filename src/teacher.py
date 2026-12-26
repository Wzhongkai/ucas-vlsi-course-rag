"""2026 年作业原题与分步解。精确命中保留题设，改数、换图和屏蔽作业时不直接套用。"""
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import json, re, sqlite3, unicodedata
import numpy as np
from core import BASE, read_db, sha, norm

DB=BASE/'data'/'solutions.sqlite3'
COUNTS=[1]*9+[3,1,1,2,2,4,3,4,2,3,2]
GROUPS={10:'abc',15:'abbb',16:'abc',17:'abba'}
def code(n,part):
    return f'Q{n:02}'+(GROUPS[n][part-1] if n in GROUPS else '')

def canonical(s):
    s=unicodedata.normalize('NFKC',s).strip()
    s=re.sub(r'^(?:\d{1,2}[.、]\s*)?(?:[Qq]:\s*)?','',s)
    s=re.sub(r'[\ue000-\uf8ff]','',s)
    s=re.sub(r'(?m)^\s*([1-4])\)',r'(\1)',s)
    return norm(s).replace('−','-').replace('×','x').strip('。?. ')

def teacher_questions(pdf):
    raw='\n'.join(p.get_text() for p in pdf)
    parts=re.split(r'(?m)^\s*(\d{1,2})\.\s*(?=Q[:：]|有三个)',raw)
    q={int(n):re.split(r'A[:：]',s,1)[0].strip() for n,s in zip(parts[1::2],parts[2::2])}
    q[6]=q[6].splitlines()[0]
    q[19]=q[19].split('动态功耗。')[0]+'动态功耗。'
    if sorted(q)!=list(range(1,21)):raise ValueError('未识别到完整的 2026 作业题号')
    return q

def build(path):
    import pymupdf
    from core import Encoder
    from tempfile import NamedTemporaryFile
    enc=Encoder()
    source=(BASE/'notes'/'teacher2026.json').read_bytes()
    rows=json.loads(source)
    if [(r['n'],r['part']) for r in rows]!=[(n,p) for n,k in enumerate(COUNTS,1) for p in range(1,k+1)]:
        raise ValueError('小问编号不完整')
    pdf=Path(path).read_bytes() if path else asset('pdf')
    with NamedTemporaryFile(dir=DB.parent,delete=False) as tmp:stage=Path(tmp.name)
    try:
        with pymupdf.open(stream=pdf,filetype='pdf') as doc, closing(sqlite3.connect(stage)) as db:
            db.executescript('''
              CREATE TABLE assets(key TEXT PRIMARY KEY,blob BLOB,sha256 TEXT);
              CREATE TABLE questions(n INTEGER PRIMARY KEY,stem TEXT);
              CREATE TABLE parts(n INTEGER,part INTEGER,doc TEXT,vec BLOB,PRIMARY KEY(n,part));
              CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);''')
            db.executemany('INSERT INTO meta VALUES (?,?)',[('encoder',enc.hash),('source',sha(source))])
            db.execute('INSERT INTO assets VALUES (?,?,?)',('pdf',pdf,sha(pdf)))
            stems=teacher_questions(doc)
            db.executemany('INSERT INTO questions VALUES (?,?)',stems.items())
            for r in rows:
                if r.get('figure'):
                    p,x,y,X,Y=r['figure']
                    page=doc[p-1]
                    clip=pymupdf.Rect(x*page.rect.width/850,y*page.rect.height/1202,X*page.rect.width/850,Y*page.rect.height/1202)
                    key=f"{r['n']}-{r['part']}"
                    img=page.get_pixmap(matrix=pymupdf.Matrix(3,3),clip=clip,alpha=False).tobytes('png')
                    db.execute('INSERT INTO assets VALUES (?,?,?)',(key,img,sha(img)))
                    r['image']='/solution/'+key+'.png'
                r['link']='/solutions.pdf#page='+str(r['page'])
                r['id']=code(r['n'],r['part'])
                label=f"第{r['n']}题"+(f"（{r['part']}）" if COUNTS[r['n']-1]>1 else '')
                r['heading']=label+'　'+r['title']
                r['text']='**'+r['heading']+'**\n\n'+r['steps']+('\n\n**核对**　'+r['note'] if r.get('note') else '')
                # 先按解题步骤分段，长题按段平均，保留全部步骤。
                pieces=[r['title']]
                for line in r['steps'].splitlines():
                    if enc.tokens(pieces[-1]+line)>500:pieces.append(r['title'])
                    pieces[-1]+='\n'+line
                v=enc.encode(pieces).mean(axis=0)
                vec=(v/np.linalg.norm(v)).astype('<f4')
                db.execute('INSERT INTO parts VALUES (?,?,?,?)',(r['n'],r['part'],json.dumps(r,ensure_ascii=False),vec.tobytes()))
            db.commit()
            if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('作业库写入失败')
        stage.replace(DB)
        asset.cache_clear()
    finally:
        stage.unlink(missing_ok=True)

@lru_cache(maxsize=22)
def asset(key):
    with closing(read_db(DB)) as db:
        row=db.execute('SELECT blob,sha256 FROM assets WHERE key=?',(key,)).fetchone()
        if not row or sha(row[0])!=row[1]:raise KeyError('作业原页不存在或有变化')
        return row[0]

def numbered(q):
    s=norm(q).strip('。?！!.,，、')
    # 只允许题号和作答指令，留有任何额外数值或条件的输入都按新题处理。
    digits='零一二三四五六七八九'
    nums=[digits[i] if i<10 else '十'+(digits[i-10] if i>10 else '') if i<20 else '二十' for i in range(1,21)]
    for n in sorted(range(1,21),key=lambda i:len(nums[i-1]),reverse=True):
        s=s.replace(nums[n-1],str(n))
    m=re.fullmatch(r'(?:请|帮我|给出|解答|讲解|求解|详细|画出|分析|做|一下|2026)*'
                   r'(?:(?:课后)?作业(?:题)?(?:第|q)?|第(?=\d{1,2}题)|q|hw|习题|题)?0?(20|1\d|[1-9])(?!\d)(?:题)?'
                   r'(?:[.、-]?第?\(?([a-d1-4])\)?(?:小问|小题|问)?)?'
                   r'(?:的|[，,]|答案|解析|详解|步骤|详细|完整|过程|解答|解题|怎么做|怎么写|怎么解|推导|画图|电路图|给出|求|请|讲解|一下|和)*',s)
    if not m:return
    n=int(m[1]);p=m[2]
    part=0 if not p else int(p) if p.isdigit() else 'abcd'.index(p)+1
    if part<=COUNTS[n-1]:return n,part

class NoWorkbook:
    """只包含自编笔记的安装没有原题、原卷或可复用的作业参数。"""
    parts=()
    questions={}
    def match(self,q):return []
    def similarities(self,query):return {}
    def try_solve(self,q):return {}

class Book:
    def __init__(self,stems,enc):
        self.by_id={};self.exact={}
        with closing(read_db(DB)) as c:
            if dict(c.execute('select * from meta'))['encoder']!=enc.hash:raise ValueError('作业向量模型不符')
            self.questions=dict(c.execute('select * from questions'))
            rows=c.execute('select doc,vec from parts order by n,part').fetchall()
        self.parts=[json.loads(r[0]) for r in rows]
        self.matrix=np.stack([np.frombuffer(r[1],dtype='<f4') for r in rows])
        if self.matrix.shape!=(sum(COUNTS),512):raise ValueError('作业索引不完整')
        for i,r in enumerate(self.parts):
            self.by_id.setdefault(r['id'],[]).append(i)
            self.exact[canonical(r['title'])]=(r['n'],r['part'])
            if r.get('prompt'):self.exact[canonical(r['prompt'])]=(r['n'],0)
        for n,s in [*self.questions.items(),*((int(k[1:]),v) for k,v in stems.items())]:
            key=canonical(s)
            self.exact[key]=(n,0)
            # 第 13 题末尾只列教材公式号。登记原卷去掉提示的版本，保留全部实参和小问。
            if n==13 and '(提示:' in key:
                self.exact[key.split('(提示:',1)[0].rstrip('。')]=(n,0)
            if COUNTS[n-1]==1:continue
            fields=re.split(r'\(([1-4])\)',key)
            for j,t in zip(fields[1::2],fields[2::2]):
                t=t.split('(提示')[0].strip('。?；;')
                if not t or int(j)>COUNTS[n-1]:continue
                for prefix in ('',f'({j})',fields[0],fields[0]+f'({j})'):
                    if len(prefix+t)>8:self.exact[(prefix+t).strip('。?. ')]=(n,int(j))
    def match(self,q):
        item=self.exact.get(canonical(q)) or numbered(q)
        if not item:return []
        n,p=item
        return [r for r in self.parts if r['n']==n and (not p or r['part']==p)]
    def decorate(self,r):
        parts=[self.parts[i] for i in self.by_id[r['id']]]
        r['solution']=parts
        r['body']=answer(parts)
        r['details']=dict(how=parts[0]['steps'],example='\n\n'.join(x['steps'] for x in parts[1:]),check='\n'.join(x.get('note') or '' for x in parts))
        r['source']='作业答案 2026 · P'+ '、'.join(dict.fromkeys(str(p['page']) for p in parts))
        # 旧版说明中的示例公式和本题的近似有差异，不自动预填。
        if r['id'] in ('Q10a','Q10b','Q10c','Q13','Q15a','Q15b'):r['params']={}
    def similarities(self,query):
        values=self.matrix@query
        return {key:max(float(values[i]) for i in ids) for key,ids in self.by_id.items()}

def answer(parts):
    return '\n\n'.join(p['text'] for p in parts)

if __name__=='__main__':
    import sys
    build(sys.argv[1] if len(sys.argv)>1 else None)
    print('2026 作业已写入',DB)
