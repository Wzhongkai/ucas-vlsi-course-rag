"""课程知识、适用条件与工具契约。重建不需要互联网，计算代码不存入 SQLite。"""
from contextlib import closing, nullcontext
import json, sqlite3, re, os
from tempfile import NamedTemporaryFile
import numpy as np
from core import BASE, read_db, Encoder, sha, norm
import teacher
import formula_tools
from solvers import schema

DATA=BASE/'notes'/'course_models.json'
DB=BASE/'data'/'course_rag.sqlite3'

def js(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))

def create(dest,enc,*,study_db=None):
    data=json.loads(DATA.read_text('utf8'))
    study=study_db is not None
    with closing(read_db(study_db) if study else read_db()) as slides, (nullcontext(None) if study else closing(read_db(teacher.DB))) as pdf,closing(sqlite3.connect(dest)) as db:
        db.executescript('''
        CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);
        CREATE TABLE pages(chapter INTEGER,page INTEGER,title TEXT,raw TEXT,body TEXT,vec BLOB,PRIMARY KEY(chapter,page));
        CREATE TABLE source(id TEXT PRIMARY KEY,title TEXT,sha256 TEXT);
        CREATE TABLE problems(q INTEGER PRIMARY KEY,stem TEXT);
        CREATE TABLE parts(q INTEGER,part INTEGER,answer_page INTEGER,title TEXT,derivation TEXT,notes TEXT,figure TEXT,vec BLOB,PRIMARY KEY(q,part));
        CREATE TABLE terms(alias TEXT PRIMARY KEY,canonical TEXT);
        CREATE TABLE tools(id TEXT PRIMARY KEY,title TEXT,endpoint TEXT,parameters TEXT,usage TEXT);
        CREATE TABLE methods(id TEXT PRIMARY KEY,q INTEGER,ref TEXT,keywords TEXT,conditions TEXT,formula TEXT,steps TEXT,outputs TEXT,vec BLOB);
        CREATE TABLE reasoning(id INTEGER PRIMARY KEY,q INTEGER,title TEXT,reason TEXT,guard TEXT,ref TEXT,extra_url TEXT,vec BLOB);
        CREATE TABLE knowledge(id TEXT PRIMARY KEY,kind TEXT,ref TEXT,title TEXT,body TEXT,vec BLOB);
        CREATE TABLE formulas(id TEXT PRIMARY KEY,q INTEGER,doc TEXT,vec BLOB);
        ''')
        if dict(slides.execute('SELECT * FROM meta'))['fingerprint']!=enc.hash or (pdf and dict(pdf.execute('SELECT * FROM meta'))['encoder']!=enc.hash):
            raise ValueError('请先使用同一个嵌入模型更新课件与作业库')
        db.executemany('INSERT INTO meta VALUES (?,?)',[('encoder',enc.hash),('source',sha(DATA.read_bytes())),('dimension','512'),('version','1')])
        db.executemany('INSERT INTO source VALUES (?,?,?)',slides.execute("SELECT key,name,sha256 FROM assets WHERE key LIKE 'pdf%'"))
        if pdf:
            db.execute('INSERT INTO source VALUES (?,?,?)',('solutions','Homework(solutions) - 2026.pdf',sha(teacher.asset('pdf'))))
            db.executemany('INSERT INTO problems VALUES (?,?)',pdf.execute('SELECT n,stem FROM questions'))
            for row in pdf.execute('SELECT n,part,doc,vec FROM parts ORDER BY n,part'):
                p=json.loads(row['doc'])
                db.execute('INSERT INTO parts VALUES (?,?,?,?,?,?,?,?)',(p['n'],p['part'],p['page'],p['title'],p['steps'],p.get('note',''),p.get('image',''),row['vec']))
        db.executemany('INSERT INTO terms VALUES (?,?)',data['terms'].items())
        db.execute('INSERT INTO tools VALUES (?,?,?,?,?)',('symbols','课程符号与单位转换','/api/symbols',
             js(dict(text='题干或表达式',mode='auto、math、logic',value='换算值',source='原单位',target='目标单位')),
             js(dict(notation=dict(text=r'V_{Tp}=-0.4V',mode='auto'),convert=dict(value=2e-8,source='m',target='nm'),
                     guard='保留大小写、反相范围和极性。只换同量纲单位。'))))
        db.executemany('INSERT INTO pages VALUES (?,?,?,?,?,?)',slides.execute("""SELECT p.chapter,p.n,p.heading,p.raw,c.body,c.vec
            FROM pages p JOIN chunks c ON c.chapter=p.chapter AND c.p1=p.n AND c.kind='page' WHERE p.chapter>0"""))
        db.executemany('INSERT INTO knowledge VALUES (?,?,?,?,?,?)',slides.execute("""SELECT id,kind,ref,title,body,vec FROM chunks WHERE kind IN ('guide','method','example')"""))
        cards=data['models'];extra=data['extra']
        texts=[x['tags']+' '+x['when']+' '+x['method'] for x in cards]+[x['title']+' '+x['reason']+' '+x['guard'] for x in extra]
        formulas=formula_tools.catalog()
        texts.extend(f['title']+' '+f['when']+' '+' '.join(f['units']) for f in formulas)
        vectors=iter(v.astype('<f4').tobytes() for v in enc.encode(texts))
        for x in cards:
            q=x['q'];k=x['key']
            fields={n:data['fields'][n] for n in x['inputs']}
            usage={'request':{'tool':k,'params':{n:f['unit'] for n,f in fields.items()}},'parameters':'按所求项提供相应实参。缺少必要条件时返回 missing，不代入样例。','goal':x['outputs']}
            db.execute('INSERT INTO tools VALUES (?,?,?,?,?)',(k,x['tags'].split()[0],'/api/calculate',js(fields),js(usage)))
            db.execute('INSERT INTO methods VALUES (?,?,?,?,?,?,?,?,?)',(k,q,data['refs'][str(q)],x['tags'],x['when'],x['formula'],x['method'],js(x['outputs']),next(vectors)))
        for k,spec in schema().items():
            # 兼容原手动表单，只存参数说明。示例默认值不能进入自动绑定。
            params={p['name']:p['label'] for p in spec['fields']}
            db.execute('INSERT INTO tools VALUES (?,?,?,?,?)',('manual.'+k,spec['title'],'/api/solve',js(params),js(dict(tool=k,params=params))))
        for x in extra:
            q=x['q']
            db.execute('INSERT INTO reasoning(q,title,reason,guard,ref,extra_url,vec) VALUES (?,?,?,?,?,?,?)',
                       (q,x['title'],x['reason'],x['guard'],data['refs'][str(q)],data['sources'].get(str(q)),next(vectors)))
        for f in formulas:
            f['ref']=data['refs'][str(f['q'])]
            db.execute('INSERT INTO formulas VALUES (?,?,?,?)',(f['key'],f['q'],js(f),next(vectors)))
            usage={'formula':f['key'],'target':f['output'],'params':{k:u for k,u in f['units'].items() if k!=f['output']},'targets':list(f['equations'])}
            db.execute('INSERT INTO tools VALUES (?,?,?,?,?)',('formula.'+f['key'],f['title'],'/api/formula',js(f['units']),js(usage)))
        db.commit()
        counts={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('pages','knowledge','parts','methods','reasoning','formulas','tools')}
        assert (counts['pages'],counts['parts'])==((0,0) if study else (440,36))
        assert {r[0] for r in db.execute('SELECT DISTINCT q FROM methods')}==set(range(1,21))
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        return counts

def build():
    with NamedTemporaryFile(dir=DB.parent,delete=False) as f:path=f.name
    try:
        counts=create(path,Encoder());os.replace(path,DB);return counts
    finally:
        if os.path.exists(path):os.unlink(path)

def split_vec(row):
    r=dict(row)
    return r,np.frombuffer(r.pop('vec'),dtype='<f4')

class Index:
    def __init__(self,lib):
        with closing(read_db(DB)) as db:
            if dict(db.execute('SELECT * FROM meta'))['encoder']!=lib.enc.hash:raise ValueError('知识库模型版本不一致')
            self.terms=dict(db.execute('SELECT * FROM terms'))
            self.methods={};self.fields={}
            vectors=[]
            for row in db.execute("SELECT m.*,t.parameters,t.endpoint FROM methods m JOIN tools t ON m.id=t.id ORDER BY m.q,m.id"):
                r,v=split_vec(row);vectors.append(v)
                r['parameters']=json.loads(r['parameters']);r['outputs']=json.loads(r['outputs'])
                self.methods[r['id']]=r
                self.fields.update(r['parameters'])
            self.mat=np.stack(vectors)
            self.notes,vec=zip(*(split_vec(row) for row in db.execute('SELECT * FROM reasoning')))
            self.reasoning=np.stack(vec)
            self.formulas,vec=zip(*((json.loads(row['doc']),np.frombuffer(row['vec'],dtype='<f4')) for row in db.execute('SELECT * FROM formulas ORDER BY q,rowid')))
            self.formula_mat=np.stack(vec)
            self.stems=dict(db.execute('SELECT q,stem FROM problems'))
            self.parts=[dict(row) for row in db.execute('SELECT q,part,answer_page,title,derivation,notes,figure FROM parts ORDER BY q,part')]
            self.page_count=db.execute('SELECT count(*) FROM pages').fetchone()[0]
        self.lib=lib

    def shortlist(self,question,topic=None):
        v=self.lib.qvector(question)
        dense=self.mat@v
        s=norm(question)
        scores={}
        for i,(k,row) in enumerate(self.methods.items()):
            tags=row['keywords'].lower().split()
            matches=sum(1 for x in tags if norm(x) in s)
            scores[k]=float(dense[i])+.16*min(4,matches)+int(row['q']==topic)
        keys=sorted(scores,key=scores.get,reverse=True)[:5]
        return keys,v

    def expand(self,key,v):
        order=(self.reasoning@v).argsort()[::-1]
        q=self.methods[key]['q']
        return [self.notes[i] for i in order if self.notes[i]['q']==q][:3]

    def related(self,key,v):
        q=self.methods[key]['q']
        return [self.formulas[i] for i in (self.formula_mat@v).argsort()[::-1] if self.formulas[i]['q']==q]

if __name__=='__main__':print(build())
