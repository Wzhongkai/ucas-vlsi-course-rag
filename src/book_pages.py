"""离线 PDF 页面提取。OCR 每页写入独立的可复用缓存，失败后可安全重试。"""
import argparse
from functools import lru_cache
import gzip
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import re
import time
import unicodedata

import numpy as np
import pymupdf as pdf


def clean(text):
    value=unicodedata.normalize('NFC',text.encode('utf8','ignore').decode('utf8'))
    return re.sub(r'[\x00-\x08\x0b-\x1f\x7f]','',value).strip()


def signature(path):
    with path.open('rb') as fp:
        return hashlib.file_digest(fp,'sha256').hexdigest()


def inspect(path):
    path=Path(path).expanduser().resolve(strict=True)
    with pdf.open(path) as doc:
        if not doc.is_pdf or doc.needs_pass or not 0<len(doc)<=9999:
            raise ValueError('需要未加密、最多 9999 页的 PDF。')
        outline=[(int(level),clean(title),page) for level,title,page in doc.get_toc()
                 if 1<=page<=len(doc) and clean(title)]
        return dict(path=str(path),digest=signature(path),pages=len(doc),outline=outline)


@lru_cache(4)
def document(path):
    return pdf.open(path)


@lru_cache(2)
def engine(threads):
    import cv2
    from rapidocr_onnxruntime import RapidOCR
    cv2.setNumThreads(1)
    return RapidOCR(use_cls=False,print_verbose=False,det_limit_type='max',det_limit_side_len=1664,
                    det_box_thresh=.44,text_score=.4,rec_batch_num=6,intra_op_num_threads=threads,
                    inter_op_num_threads=1)


def native_lines(page, textpage=None):
    opts={'textpage':textpage} if textpage is not None else {}
    blocks=page.get_text('dict',flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES,sort=True,**opts)
    rows=[]
    for block in blocks['blocks']:
        for line in block.get('lines',[]):
            value=clean(''.join(x['text'] for x in line['spans']))
            if value:
                x0,y0,x1,y1=line['bbox']
                rows.append([round(x0/page.rect.width,4),round(y0/page.rect.height,4),
                             round(x1/page.rect.width,4),round(y1/page.rect.height,4),value,None])
    return rows


def read_page(page,threads=2,mode='auto',tessdata=None):
    native=native_lines(page)
    text=''.join(row[4] for row in native)
    if mode!='force' and len(re.findall(r'[一-龥a-zA-Z0-9]',text))>=70 and text.count('�')<len(text)/40:
        return 'text',native
    if mode=='native':
        return 'text',native
    if mode in ('eng','zh'):
        # 可选的 Tesseract 扫描模式仅使用本地提供的语言数据。
        scale=2400/max(page.rect.width,page.rect.height)
        language='chi_sim+eng' if mode=='zh' else 'eng'
        tp=page.get_textpage_ocr(full=True,dpi=max(30,round(scale*72)),language=language,tessdata=tessdata)
        return 'tesseract-'+language,native_lines(page,tp)
    import cv2
    zoom=2000/max(page.rect.width,page.rect.height)
    pix=page.get_pixmap(matrix=pdf.Matrix(zoom,zoom),colorspace=pdf.csGRAY,alpha=False)
    gray=np.frombuffer(pix.samples,np.uint8).reshape((pix.height,pix.width))
    if np.mean(gray[::6,::6])<82:gray=255-gray
    lines=[]
    if gray.std()>1.0:
        rec,_=engine(threads)(cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR))
        for pts,s,score in rec or ():
            val=clean(s)
            if not val:continue
            x,y=zip(*pts)
            lines.append([round(min(x)/pix.width,4),round(min(y)/pix.height,4),
                          round(max(x)/pix.width,4),round(max(y)/pix.height,4),val,round(float(score),3)])
    if not lines and native:
        return 'text',native
    return 'rapidocr',lines


def cache_path(cache,book,n,mode='auto'):
    return Path(cache)/('v1-'+mode)/book['digest']/f'{n:04d}.json.gz'


def load_page(fn,digest,num):
    record=json.loads(gzip.decompress(fn.read_bytes()))
    if record.get('sha256')!=digest or record.get('page')!=num or not isinstance(record.get('lines'),list):
        raise ValueError('页缓存与源文档不匹配。')
    return record


def job(args):
    src,digest,num,fn,threads,mode,lang=args
    try:
        page=document(src)[num-1]
        method,lines=read_page(page,threads,mode,lang)
        row=dict(page=num,sha256=digest,method=method,lines=lines)
        out=fn.with_suffix('.'+str(os.getpid())+'.tmp')
        out.write_bytes(gzip.compress(json.dumps(row,ensure_ascii=False,separators=(',',':')).encode('utf8'),compresslevel=3))
        out.replace(fn)
        return num,method,sum(len(r[4]) for r in lines),''
    except Exception as exc:
        return num,'error',0,Path(src).name+' '+type(exc).__name__+' '+str(exc)[:190]


def extract(books,cache,workers=2,threads=2,mode='auto',tessdata=None):
    if not 1<=workers<=12 or not 1<=threads<=12:
        raise ValueError('进程数和每进程线程数均应在 1 至 12 内。')
    if mode in ('eng','zh'):
        langs=['eng']+(['chi_sim'] if mode=='zh' else [])
        if not tessdata or any(not (Path(tessdata)/(l+'.traineddata')).is_file() for l in langs):
            raise ValueError('请通过 --tessdata 提供本地语言数据，所需语言为 '+'、'.join(langs))
        tessdata=str(Path(tessdata).resolve())
    tasks=[]
    total=sum(b['pages'] for b in books)
    for book in books:
        cache_path(cache,book,1,mode).parent.mkdir(parents=True,exist_ok=True)
        for page in range(1,book['pages']+1):
            fn=cache_path(cache,book,page,mode)
            if fn.is_file():
                try:
                    load_page(fn,book['digest'],page)
                    continue
                except (OSError,ValueError,EOFError,AttributeError):
                    pass
            tasks.append((book['path'],book['digest'],page,fn,threads,mode,tessdata))
    if not tasks:
        print('全部页已缓存',total,flush=True)
        return
    print('页数',total,'待提取',len(tasks),'工作进程',workers,flush=True)
    os.environ.setdefault('OMP_THREAD_LIMIT',str(threads))
    t0=time.monotonic()
    errors=0
    def consume(results):
        nonlocal errors
        for i,(num,kind,count,error) in enumerate(results,1):
            if error:
                errors+=1
                print('未完成',num,error,flush=True)
            if i==1 or i%20==0 or i==len(tasks):
                print(f'完成 {total-len(tasks)+i}/{total}，本次 {i} 页用时 {time.monotonic()-t0:.1f} 秒，失败 {errors}',flush=True)
    if workers==1:
        consume(map(job,tasks))
    else:
        with multiprocessing.get_context('spawn').Pool(workers,maxtasksperchild=100) as pool:
            consume(pool.imap_unordered(job,tasks,chunksize=1))
    if errors:raise ValueError(f'{errors} 页处理失败，已保留成功页，重试即可恢复。')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('pdf',type=Path,nargs='+')
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--workers',type=int,default=2)
    p.add_argument('--threads',type=int,default=2)
    p.add_argument('--mode',choices=['auto','force','native','eng','zh'],default='auto')
    p.add_argument('--tessdata',type=Path)
    a=p.parse_args()
    extract([inspect(f) for f in a.pdf],a.cache,a.workers,a.threads,a.mode,a.tessdata)


if __name__=='__main__':
    multiprocessing.freeze_support()
    main()
