"""离线图像回归。测试时从随库 PDF 重新渲染，既不传题号也不传参考 OCR。

python -B tests/figure_review.py --ocr --report report.json
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import time

import cv2
import numpy as np
import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'),str(ROOT)]
from figure_evidence import read
from picture_text import decode, inspect_picture


# 独立按原始图中可见的结构验收，不以召回相同图号作为通过标准。
FACTS = {
    '3': ('inverter','PMOS','NMOS','VDD','GND','Rn','Rp'),
    '3r': ('switch','Vin=VDD','Rn','Vin=0','Rp'),
    '4': ('miller','Cgd1','2Cgd1','M1','Vin','Vout','上升','下降'),
    '9': ('rc','Vin','Vout','电阻 R','电容 C','接地'),
    '12': ('series','W/(2L)','W/L','VDD','VDS','V1','IDS1','IDS2','串联'),
    '14': ('chain','I1','I2','I3','Ci=1pF','CL=1000pF'),
    '15a': ('bus','GND、A、B、C、GND','长度为 L'),
    '15b': ('section','GND、A、B、C、GND','Cc','CL','W','T','S','H','衬底'),
    '15': ('bus','长度为 L','Cc','CL','W','T','S','H','衬底'),
    '15w': ('waveform','下降、上升、下降','同向'),
    '16a': ('static','上拉导通','下拉导通','PMOS','NMOS'),
    '16b': ('domino','CLK','Mp','Me','!A','!B','!C','反相器'),
    '16': ('mux','上路下拉 = A&B','下路下拉 = C','上路使能 = !P','下路使能 = P'),
    '17': ('latch','D','a','b','c','Q','CLK','!CLK','反馈'),
    '17b': ('feedback','VGND','CLK','VDD','D','反相器','反馈'),
    '18': ('effort','INV,NAND2,NOR3,NAND2,INV,NOR2','1,3,1,4,1,1','Cout=200fF'),
    '19': ('counter','IN[3:0]','OUT[3:0]','Reg','反馈','4 位'),
    '20': ('timing','Reg1','Reg2','fmax=25ns','fmin=5ns','rmax=20ns','rmin=8ns')
}


def retrieve(name, key):
    path = ROOT/'data'/(name+'.sqlite3')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        return db.execute('SELECT blob FROM assets WHERE key=?',(key,)).fetchone()[0]


def render(page, clip, zoom):
    pix = page.get_pixmap(matrix=pdf.Matrix(zoom,zoom),clip=clip,colorspace=pdf.csGRAY,alpha=False)
    return np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width).copy()


def scans():
    # 区别题面与解答里的图。解答第七页嵌入的一行正文另作纯文字反例。
    problems = {1:['9'],2:['12','14','15a','15b'],3:['16','17'],4:['18','19','20']}
    answers = {1:['3r'],2:['4'],3:['9'],4:['12'],6:['14'],7:['15a',None,'15b'],8:['15w'],
               9:['16','16a'],10:['16b','17'],11:['17b'],12:['18'],13:['19','20']}
    for label, name, key, parts in [('question','vlsi','pdf0',problems),('answer','solutions','pdf',answers)]:
        with pdf.open(stream=retrieve(name,key),filetype='pdf') as source:
            for page, segments in parts.items():
                p=source[page-1]
                infos=p.get_image_info()
                assert len(infos)==len(segments), (label,page)
                for idx,(seg,info) in enumerate(zip(segments,infos)):
                    if not seg:
                        continue
                    rect=pdf.Rect(info['bbox'])+(-2,-2,2,2)
                    yield f'{label}/{page}-{idx}',seg,render(p,rect,3)
    with pdf.open(stream=retrieve('vlsi','pdf0'),filetype='pdf') as doc:
        for id,page,y,b in [(9,1,395,518),(12,2,65,221),(14,2,347,505),(15,2,505,755),
                            (16,3,195,440),(17,3,440,760),(18,4,82,330),(19,4,334,575),(20,4,580,756)]:
            yield f'context/{id}',str(id),render(doc[page-1],pdf.Rect(80,y,522,b),2.35)
    special = {'15-2':'15w','16-1':'16a','16-2':'16b','17-2':'17b'}
    with closing(sqlite3.connect((ROOT/'data'/'solutions.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        for key,blob in db.execute("SELECT key,blob FROM assets WHERE key!='pdf' ORDER BY key"):
            yield 'asset/'+key,special.get(key,key.split('-')[0]),cv2.imdecode(np.frombuffer(blob,np.uint8),0)


def variations(gray):
    yield 'png',cv2.imencode('.png',gray)[1].tobytes()
    for label,scale in [('small',.68),('large',1.40)]:
        a=cv2.resize(gray,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA if scale<1 else cv2.INTER_CUBIC)
        a=cv2.copyMakeBorder(a,12,9,18,28,cv2.BORDER_CONSTANT,value=255)
        yield label,cv2.imencode('.jpg',a,[cv2.IMWRITE_JPEG_QUALITY,73])[1].tobytes()


def check(seg, doc):
    kind,*terms=FACTS[seg]
    missing=[x for x in terms if x not in doc.get('text','')]
    if doc['kind']!=kind:
        missing.append('kind='+kind)
    if seg=='16' and (doc.get('verified_rows')!=16 or doc.get('expression')!='(!P)&!(A&B)+(P)&!(C)'):
        missing.append('传输门真值表')
    if seg in ('16a','16b'):
        from solvers import truth
        if doc.get('verified_rows')!=8 or not truth(doc.get('expression','A'),'!(A&B+A&C+B&C)').startswith('两式在所有输入上等价'):
            missing.append('互补网络真值表' if seg=='16a' else '多米诺求值真值表')
    if seg=='17' and doc.get('clocks')!=['CLK','!CLK']:
        missing.append('时钟互补')
    if seg=='15w' and doc.get('waves')!=[['↓','↑','↓'],['↑','↑','↑']]:
        missing.append('跳变方向')
    return missing


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ocr',action='store_true',help='原大小图走包括 RapidOCR、回填在内的完整流程')
    p.add_argument('--all-ocr',action='store_true',help='压缩和放大图也执行 OCR')
    p.add_argument('--report',type=Path)
    args=p.parse_args()
    cv2.setNumThreads(2)
    out=[]
    for name,seg,g in scans():
        for mode,raw in variations(g):
            t=time.perf_counter()
            use_ocr=args.all_ocr or (args.ocr and mode=='png')
            if use_ocr:
                scan=inspect_picture(raw)
                d=scan['diagram']
            else:
                d=read(cv2.cvtColor(decode(raw),cv2.COLOR_BGR2GRAY),[])
            missing=check(seg,d)
            if use_ocr and ('【图中信息】' not in scan['editable'] or d['text'] not in scan['editable']):
                missing.append('回填')
            if use_ocr and name.startswith('context/') and not scan['text'].strip():
                missing.append('题干')
            item=dict(sample=name,mode=mode,ocr=use_ocr,kind=d['kind'],missing=missing,
                      seconds=round(time.perf_counter()-t,3))
            if missing:print('FAIL',item,flush=True)
            out.append(item)
    count=Counter((x['sample'].split('/')[0],x['mode']) for x in out if not x['missing'])
    passed=sum(count.values())
    print(f"字段通过 {passed}/{len(out)}，含 OCR {sum(x['ocr'] for x in out)}")
    for k,n in sorted(count.items()):print(*k,n)
    if args.report:
        args.report.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    return int(passed!=len(out))


if __name__=='__main__':
    raise SystemExit(main())
