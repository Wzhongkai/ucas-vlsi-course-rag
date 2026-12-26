"""只使用测试过程中创建的 PDF。无需真实教材、视觉大模型或在线服务。"""
from contextlib import closing,redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request,build_opener,ProxyHandler

import numpy as np
import pymupdf

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT)]
import import_textbooks as importer
import book_pages
from book_text import concepts, page_headings, printed_offset, segments
from core import Encoder,NAMES,read_db
from search import Library
from server import Handler, ThreadingHTTPServer, render, book_pdf
from textbooks import Shelf, evidence, page_key
import pipeline


def fixture(path,texts):
    with pymupdf.open() as doc:
        for text in texts:
            page=doc.new_page(width=470,height=620)
            if text:page.insert_textbox((30,60,440,570),text,fontsize=14)
        doc.set_toc([[1,'Logic and timing',1],[2,'2.1 Pipelining',2]])
        doc.save(path)


class TextbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.addClassCleanup(book_pages.document.cache_clear)
        cls.base=Path(tmp.name)
        cls.path=cls.base/'textbooks.sqlite3'
        cls.cache=cls.base/'cache'
        cls.pdf=cls.base/'test book.pdf'
        fixture(cls.pdf,['Simple timing overview.','Pipelining increases throughput. A pipeline register adds delay. '*12,''])
        other=cls.base/'another.pdf'
        fixture(other,['A flip-flop has a setup time and hold time. '*5,'Clock skew affects timing. '*7])
        cls.manifest=cls.base/'books.json'
        cls.manifest.write_text(json.dumps([
            dict(path=cls.pdf.name,title='Sample Logic',aliases=['演示样书'],author='Example Author',offset=1),
            dict(path=other.name,title='Sample Timing',aliases=['演示时序'])]),encoding='utf8')
        cls.books=importer.sources([],cls.manifest,'native')
        cls.ch=len(NAMES)
        cls.key=page_key(cls.ch,2)
        cls.enc=Encoder()
        with redirect_stdout(io.StringIO()):
            book_pages.extract(cls.books,cls.cache,workers=1,mode='native')
            importer.build(cls.books,cls.cache,cls.enc,cls.path)
        cls.lib=Library(textbook_path=cls.path)
        cls.srv=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        cls.srv.lib=cls.lib
        cls.url='http://127.0.0.1:%d'%cls.srv.server_port
        cls.thread=threading.Thread(target=cls.srv.serve_forever,daemon=True)
        cls.thread.start()
        cls.client=build_opener(ProxyHandler({}))

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.thread.join()
        render.cache_clear()
        book_pdf.cache_clear()

    def get(self,path,headers=None):
        with self.client.open(Request(self.url+path,headers=headers or {}),timeout=10) as response:
            return response.status,response.read()

    def test_portable_database(self):
        with closing(read_db(self.path)) as db:
            self.assertEqual(db.execute('pragma integrity_check').fetchone()[0],'ok')
            self.assertEqual(db.execute('select count(*) from pages').fetchone()[0],5)
            self.assertEqual(db.execute('select count(*) from chunks where length(vec)<>2048').fetchone()[0],0)
        self.assertEqual(self.lib.counts['textbook'],5)
        self.assertEqual(self.lib.shelf.books[self.ch]['indexed'],2)
        self.assertNotIn(str(self.base).encode(),self.path.read_bytes())
        self.assertEqual(self.lib.item(page_key(self.ch,3))['body'],'')
        self.assertTrue(np.allclose(np.linalg.norm(self.lib.shelf.matrix,axis=1),1,atol=.001))
        self.assertFalse(Shelf(self.enc,self.base/'none.sqlite3').books)
        with self.assertRaisesRegex(ValueError,'嵌入模型'):
            Shelf(type('WrongEncoder',(),{'hash':'different'})(),self.path)

    def test_search_and_evidence(self):
        for q in ['演示样书 流水线','Sample Logic P2','Example Author 书页1',self.key]:
            with self.subTest(q=q):
                found=self.lib.search(q)
                self.assertEqual(found[0]['id'],self.key)
                self.assertEqual(found[0]['printed'],1)
        for mode in ['dense','keyword','hybrid']:
            with self.subTest(mode=mode):
                found=self.lib.search('流水线',chapter=self.ch,mode=mode)
                self.assertTrue(found)
                self.assertTrue(all(z['chapter']==self.ch for z in found))
        result=self.lib.search('时钟偏斜',kind='textbook',mode='keyword')
        self.assertEqual(result[0]['id'],page_key(self.ch+1,2))
        self.assertEqual(self.lib.search('第4页',chapter=self.ch),[])
        self.assertEqual(self.lib.search('寄存器',kind='method',chapter=self.ch),[])
        self.assertEqual(self.lib.search('寄存器',kind='textbook',chapter=1),[])
        self.assertFalse(any(r['kind']=='textbook' for r in self.lib.search('反相器',chapter=5)))
        pack=self.lib.context('演示样书 流水线',k=2,exclude_homework=True)
        self.assertIn('Pipelining increases',pack['context'])
        self.assertEqual(pack['references'][0]['id'],self.key)
        self.assertFalse(pack.get('solution'))
        self.assertFalse(self.lib.solution('作业第1题',chapter=self.ch))
        _,_,source=pipeline.run(self.lib,dict(q='演示样书 流水线',use_4b=False))
        self.assertIn('Pipelining increases',source)
        self.assertNotIn('3.75',evidence('Example: C=3.75 pF. Capacitance increases with the area.',True))

    def test_web_sources_and_ranges(self):
        meta=json.loads(self.get('/api/health')[1])
        self.assertEqual(meta['textbooks'][0]['pages'],3)
        catalog=json.loads(self.get('/api/catalog')[1])
        self.assertEqual(catalog['kinds']['textbook'],'参考教材')
        self.assertEqual(catalog['names'][self.ch],'Sample Logic')
        self.assertFalse('path' in catalog['textbooks'][0])
        entry=json.loads(self.get('/api/item?id='+self.key)[1])
        link=entry['sources'][0]
        self.assertTrue(self.get(link['image'])[1].startswith(b'\x89PNG'))
        url=link['pdf'].split('#')[0]
        contents=self.pdf.read_bytes()
        self.assertEqual(self.get(url),(200,contents))
        for spec,segment in [('0-11',contents[:12]),('304-',contents[304:]),('-18',contents[-18:])]:
            self.assertEqual(self.get(url,{'Range':'bytes='+spec}),(206,segment))
        for endpoint,headers,expected in [(url,{'Range':'bytes=999999999-'},416),
                        (f'/page/{self.ch}/4.png',{},404),(f'/page/{self.ch}/0.png',{},404)]:
            with self.assertRaises(HTTPError) as caught:self.get(endpoint,headers)
            self.assertEqual(caught.exception.code,expected)
            caught.exception.close()

    def test_cache_repair_and_atomic_replace(self):
        with self.assertRaises(FileExistsError):
            importer.build(self.books,self.cache,self.enc,self.path)
        old=self.path.read_bytes()
        with self.assertRaises(ValueError):
            importer.sources([self.pdf,self.pdf],None,'native')
        with patch.object(importer,'vectors',side_effect=ValueError('abort')),self.assertRaisesRegex(ValueError,'abort'),redirect_stdout(io.StringIO()):
            importer.build(self.books,self.cache,self.enc,self.path,True)
        self.assertEqual(self.path.read_bytes(),old)
        self.assertFalse(list(self.base.glob('*.building')))
        fn=book_pages.cache_path(self.cache,self.books[0],2,'native')
        fn.write_bytes(b'bad')
        with redirect_stdout(io.StringIO()):
            book_pages.extract(self.books,self.cache,workers=1,mode='native')
        self.assertEqual(book_pages.load_page(fn,self.books[0]['digest'],2)['method'],'text')

    def test_text_boundaries(self):
        body='电容的量纲与电压的单位需要区分。'*120+'The effect of clock skew. '*70
        pairs=list(segments(body,'数字电路',self.enc))
        self.assertGreater(len(pairs),3)
        self.assertEqual(''.join(''.join(x.split()) for x,_ in pairs),''.join(body.split()))
        self.assertTrue(all(self.enc.tokens(x)<=505 for _,x in pairs))
        self.assertEqual(concepts('时钟偏差'),concepts('clock skew'))
        self.assertEqual(concepts('流水线'),concepts('pipelining'))
        pages=[dict(page=p,lines=[[0,0,1,.1,str(p-2),None]]) for p in range(3,23)]
        self.assertEqual(printed_offset(pages),2)
        self.assertIsNone(printed_offset(pages[:2]))
        toc=list(page_headings(dict(pages=4,outline=[(1,'第1章 逻辑门',1),(1,'1.1 非门',2),(1,'第2章 互连',4)])))
        self.assertIn('非门',toc[2])
        self.assertNotIn('非门',toc[3])


if __name__=='__main__':unittest.main()
