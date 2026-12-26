"""本机教材附库。只在已导入的本地文件内检索和读取页面。"""
from contextlib import closing, contextmanager
import json
from pathlib import Path
import re

import numpy as np

from book_text import concepts, continuous, keywords, normalize
from core import BASE, NAMES, read_db

KIND='textbook'
TYPE='参考教材'
PATH=BASE/'data'/'textbooks.sqlite3'


def page_key(ch,n):
    return f'B{ch:02d}-{n:04d}'


def primary_topic(q,course,book):
    """仅当课内材料缺少这一概念、教材标题有直接证据时，让教材优先。"""
    if re.search(r'计算|求出|推导|是多少|多少|几倍|多长|[=≈]|[0-9]\s*[μuµnpf]?[sFVΩ]',q,re.I):
        return False
    requested=set(concepts(q))
    if not requested or not requested.intersection(concepts(book['title'])):return False
    return not any(requested.intersection(concepts(r['title']+' '+r['body'])) for r in course[:5])


def evidence(body,isolate):
    """仅摘录可读短段。题面绑定独立进行，数值题另行排除示例数字。"""
    text=continuous(body)
    if isolate:
        sentences=re.split(r'(?<=[。！？])|(?<=[.!?])\s+',text)
        text=' '.join(s for s in sentences if not re.search(r'\d|[=≈]',s)
                      and len(re.findall(r'[一-鿿a-zA-Z]',s))>=10)
    if len(text)>560:
        end=max(text.rfind('。',280,560),text.rfind('. ',280,560))
        text=text[:end+1] if end!=-1 else text[:560]+'…'
    return text.strip()


class Shelf:
    def __init__(self,encoder,path=PATH):
        self.path=Path(path)
        self.books={}
        self.catalog={}
        self.aliases=[]
        if not self.path.is_file():return
        self.modified=self.path.stat().st_mtime_ns
        with closing(read_db(self.path)) as db:
            meta=dict(db.execute('select key,value from meta'))
            if meta.get('schema')!='textbooks-1' or meta.get('fingerprint')!=encoder.hash:
                raise ValueError('教材索引版本或嵌入模型不一致，请重新导入教材。')
            for row in db.execute('select chapter,title,author,aliases,pages,offset from books order by chapter'):
                book=dict(row)
                ch=book['chapter']
                if ch!=len(NAMES)+len(self.books):raise ValueError('教材目录不连续。')
                aliases=json.loads(book.pop('aliases'))
                for term in set([book['title'],book['author'],*aliases]):
                    if len(term)<2:continue
                    pattern=r'\s*'.join(re.escape(t) for t in term.strip() if not t.isspace())
                    if term.isascii():pattern=r'(?<![a-zA-Z])'+pattern+r'(?![a-zA-Z])'
                    self.aliases.append((ch,re.compile(pattern,re.I),len(term)))
                self.books[ch]=book
            self.aliases.sort(key=lambda t:-t[2])
            for row in db.execute('select id,chapter,p1,heading from pages order by chapter,p1'):
                key,ch,n,title=row
                self.catalog[key]=dict(id=key,chapter=ch,p1=n,p2=n,ref=f'{ch}.{n}',kind=KIND,
                         type=TYPE,title=title or f'PDF 第 {n} 页',tool='')
            counts=db.execute('''select chapter,count(*),count(distinct page_id)
                      from pages join chunks on pages.id=chunks.page_id group by chapter''')
            for ch,chunk_count,text_pages in counts:
                self.books[ch].update(chunks=chunk_count,indexed=text_pages)
            chunks=db.execute('select id,page_id,vec from chunks order by id')
            keys=[];vectors=[]
            for i,key,vec in chunks:
                if i!=len(keys)+1 or key not in self.catalog:raise ValueError('教材目录与向量不一致。')
                keys.append(key)
                vectors.append(np.frombuffer(vec,dtype='<f4'))
            self.pages=keys
            self.chapters=np.array([self.catalog[key]['chapter'] for key in keys])
            self.matrix=np.stack(vectors)
            if self.matrix.shape!=(len(keys),512) or not np.isfinite(self.matrix).all():
                raise ValueError('教材向量异常，请重建教材索引。')

    @contextmanager
    def connection(self):
        if not self.path.exists() or self.path.stat().st_mtime_ns!=self.modified:
            raise ValueError('教材库已经更新，请重新启动知识库。')
        with closing(read_db(self.path)) as db:yield db

    @contextmanager
    def pdf(self,ch):
        if ch not in self.books:raise KeyError('没有这本教材')
        with self.connection() as db,db.blobopen('books','pdf',ch,readonly=True) as blob:yield blob

    def row(self,key):
        entry=self.catalog[key]
        ch,n=entry['chapter'],entry['p1']
        book=self.books[ch]
        label=book['title']+f' · PDF P{n}'
        off=book['offset']
        printed=n-off if off is not None and n>off else None
        if printed:label+=f' · 书页约 {printed}'
        source=dict(chapter=ch,page=n,end=n,label=label,image=f'/page/{ch}/{n}.png',pdf=f'/pdf/{ch}#page={n}')
        return dict(entry,source=label,sources=[source],printed=printed,question='',params={},details={})

    def item(self,key):
        result=self.row(key)
        with self.connection() as db:
            body,method=db.execute('select body,method from pages where id=?',(key,)).fetchone()
        return dict(result,body=body,method=method)

    def scope(self,q,chapter=0,kind=''):
        """返回仅搜教材、指定书号和去掉定位词的语义查询。"""
        if not self.books or (chapter and chapter not in self.books) or kind not in ('',KIND):
            return False,0,q
        text=q.strip()
        forced=bool(chapter or kind==KIND or text.upper() in self.catalog)
        prefix=re.match(r'^(?:在|查|查询|检索|根据|参考|请查)?(?:参考教材|教材|教科书)[中里：: ]*',text)
        if prefix:forced=True;text=text[prefix.end():]
        for ch,pat,_ in self.aliases:
            if chapter and ch!=chapter:continue
            m=pat.search(text)
            if not m:continue
            # 书名中可能含一般课程术语，普通句子中不据此强制限书。
            if not (forced or m[0].isascii() or m.start()==0 or '《' in text[:m.start()] or
                    re.search(r'(?:查|参考|根据|在|按照|请看)$',text[:m.start()])):continue
            if not forced and m.start()==0 and m.end()<len(text) and not m[0].isascii() and not re.match(
                    r'[\s，,：:《》的]|第|书页|[Pp]',text[m.end():]):continue
            forced=True;chapter=ch
            text=(text[:m.start()]+text[m.end():]).replace('《》','').strip(' 《》:：，,')
            text=re.sub(r'^(?:(?:请查|请看|查询|检索|参考|根据|按照|在)\s*)?(?:一书)?(?:里|中|上)?的?\s*','',text)
            break
        return forced,chapter,text

    def _pages(self,q,chapter,k):
        if q.upper() in self.catalog:
            found=self.catalog[q.upper()]
            return [self.item(found['id'])] if not chapter or found['chapter']==chapter else []
        pattern=r'(?:(书页|书内页|印刷页|正文第|书中第|pdf|p)\.?\s*)?第?\s*(\d{1,4})\s*(页)?'
        m=re.fullmatch(pattern,q.strip(' 。？?'),re.I)
        if m and (chapter or m[1] or m[3]):
            rows=[]
            for ch,book in self.books.items():
                if chapter and ch!=chapter:continue
                n=int(m[2])
                if n<=0:continue
                if (m[1] or '').lower() not in ('','p','pdf'):
                    if book['offset'] is None:continue
                    n+=book['offset']
                key=page_key(ch,n)
                if key in self.catalog:rows.append(self.item(key))
            return rows[:k]
        if not q:
            return [self.row(key) for key,r in self.catalog.items()
                    if not chapter or chapter==r['chapter']][:k]
        return None

    def _lexical(self,db,q,eligible):
        tokens=list(dict.fromkeys(keywords(q)))[:72]
        weights=np.zeros(len(self.pages),dtype=np.float32)
        if not tokens:return weights
        expr=' OR '.join('"'+t+'"' for t in tokens)
        for idx,score in db.execute('select rowid,bm25(terms,2.2,1) from terms where terms match ?',(expr,)):
            weights[idx-1]=-score
        scale=weights[eligible].max(initial=0)
        return weights/scale if scale else weights

    def search(self,q,k,chapter,mode,qvector,*,explicit=False):
        if not self.books:return []
        if explicit:
            direct=self._pages(q,chapter,k)
            if direct is not None:return direct
        allowed=(self.chapters==chapter) if chapter else np.ones(len(self.pages),dtype=bool)
        dense=np.zeros(len(self.pages)) if mode=='keyword' else np.einsum('ij,j->i',self.matrix,qvector(q))
        with self.connection() as db:
            bm=np.zeros(len(dense)) if mode=='dense' else self._lexical(db,q,allowed)
            if mode=='keyword':allowed&=bm>0
            base=dense+.32*bm if mode=='hybrid' else (bm if mode=='keyword' else dense)
            best=np.flatnonzero(allowed)
            top=best[np.argsort(-base[best],kind='stable')[:max(60,k*5)]]
            if not len(top):return []
            raw=dict(db.execute('select id,text from chunks where id in ('+','.join('?'*len(top))+')',
                                [int(i)+1 for i in top]))
        requested=set(concepts(q))
        phrase=normalize(q).replace(' ','')
        ranked=[]
        for i in top:
            key=self.pages[i]
            title=self.catalog[key]['title']
            text=raw[int(i)+1]
            score=float(base[i])
            if mode!='dense':
                heading=normalize(title).replace(' ','')
                body=normalize(text).replace(' ','')
                if len(phrase)>=2:
                    if phrase in heading:score+=.10
                    if phrase in body:score+=.10
                if requested:
                    score+=.12*len(requested.intersection(concepts(title)))/len(requested)
                    score+=.15*len(requested.intersection(concepts(text)))/len(requested)
                if re.search(r'版权|书名|封面|封底|目录|参考文献|^Index$|^(?:\S+ )?References$|Table of Contents',title,re.I):score-=.32
            if not explicit:
                if mode=='dense' and dense[i]<.43:continue
                if mode=='keyword' and bm[i]<.47:continue
                if mode=='hybrid' and (score<.57 or (dense[i]<.32 and bm[i]<.5)):continue
            ranked.append((score,key,i,text))
        rows=[];seen=set()
        for score,key,i,text in sorted(ranked,key=lambda x:-x[0]):
            if key in seen:continue
            seen.add(key)
            rows.append(dict(self.row(key),body=text,excerpt=True,score=round(score,5),
                             cosine=round(float(dense[i]),5),lexical=round(float(bm[i]),5)))
            if len(rows)>=k:break
        return rows
