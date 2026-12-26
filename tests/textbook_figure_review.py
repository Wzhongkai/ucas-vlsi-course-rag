"""离线核对教材插图的定位与读图。默认从真实 PDF 抽取 120 幅，重采样并加入图注。

python -B tests/textbook_figure_review.py --all --mode original --report result.json
python -B tests/textbook_figure_review.py --reviewed --mode jpeg context --ocr
定位成功表示裁图回到了预期视图。接线另用独立断言检查，不能由图号命中率推断。
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import sys
import time

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT)]
from figure_evidence import read
from figure_index import crop
from index_figures import illustrations
from picture_text import inspect_picture
from solvers import truth


# 和图框标注分开编写。图号只用于选择测试断言，从不随图片传入 read。
FUNCTIONS = {
    (11, '图6.5'): '!(A&B)', (11, '图6.6'): '!D&(!A+(!B&!C))',
    (11, '图6.7'): '!(A&B)', (11, '图6.8'): '!(A&B)', (11, '图6.10'): '!(A+B)',
    (11, '图6.11'): '!(A&B&C&D)', (11, '图6.72'): '!(A&B)',
    (11, '图D.4'): '!C+(!A&!B)', (11, '图P6.1'): '!D&(!A+(!B&!C))',
    (12, 'Figure 3-1'): '!A', (12, 'Figure 3-2'): '!(A&B)',
    (12, 'Figure 3-3'): '!(A+B)', (12, 'Figure 3-4'): '!A+(!B&!C)',
    (12, 'Figure 3-6'): '(!A+!B)&!C', (12, 'Figure 3-29'): 'A+B',
    (13, '图1-8'): '!S&A+S&B',
    (13, '图3-10'): '!X', (13, '图3-12'): '!X', (13, '图3-13'): '!(A&B)',
    (13, '图3-15'): '!(A+B)', (13, '图3-16'): '!(A&B&C)',
    (13, '图3-20'): '!(A&B+C&D)', (13, '图3-22'): '!((A+B)&(C+D))',
    (13, '图3-46'): '!S&X+S&Y',
}
UNNUMBERED = {'B12-0124-01': '!(A+B)', 'B12-0124-02': '!(A+B)',
              'B12-0194-01': '(A&!B)+(!A&B)'}
LOGIC = ('static','selector','domino')


def samples(page, rect, modes):
    x,y,r,b = rect
    clip = crop(page,rect)
    if 'original' in modes:
        yield 'original',clip
    if 'jpeg' in modes:
        small = cv2.resize(clip,None,fx=.72,fy=.72,interpolation=cv2.INTER_AREA)
        small = cv2.copyMakeBorder(small,21,14,9,17,cv2.BORDER_CONSTANT,value=255)
        yield 'jpeg',cv2.imdecode(cv2.imencode('.jpg',small,[cv2.IMWRITE_JPEG_QUALITY,78])[1],0)
    if 'context' in modes:
        context = page[max(0,y-14):b+64,max(0,x-18):r+18]
        yield 'context',cv2.resize(context,None,fx=1.19,fy=1.19,interpolation=cv2.INTER_CUBIC)


def check(card, doc, by_id):
    regions = doc.get('panels') or [doc]
    matched = []
    for panel in regions:
        for ref in panel.get('references',[]):
            if ref.get('id') == card['id']:
                matched.append(panel)
            elif (card.get('reviewed') and ref.get('id') in by_id and
                  all(card.get(k)==by_id[ref['id']].get(k) for k in
                      ('chapter','page','number','kind','text','pun','pdn','select','low','high'))):
                # 同一视图可能多截了小图编号和一个说明行，只有人工核定的结构完全相同才接受。
                matched.append(panel)
            # 如同图多处印刷，须同时匹配章节、原页与图框标识。
            elif any(a.get('id')==card['id'] for a in ref.get('also',[])):
                matched.append(panel)
    if not matched:
        return 'different' if doc.get('different') else 'miss'
    panel = matched[0]
    if not panel.get('geometry',{}).get('ink_pixels') or not panel.get('text'):
        return 'no_features'
    if card.get('reviewed') and (panel['kind']!=card['kind'] or
            not by_id[panel['references'][0]['id']].get('reviewed')):
        return 'unconfirmed'
    if card.get('reviewed') and card['kind'] in LOGIC:
        expected = FUNCTIONS.get((card['chapter'],card.get('number'))) or UNNUMBERED.get(card['id'])
        if card.get('number')=='图X3-11':
            expected = '!(A&B+C+D)' if card['rect'][0]<500 else '!((A+B)&C&D)'
        if not expected:
            return 'missing_expectation'
        rows = 2**len(set(c for c in expected if c.isalpha()))
        if not (panel.get('verified_rows')==rows and panel.get('expression') and
                truth(panel['expression'],expected).startswith('两式在所有输入上等价')):
            return 'logic'
    return 'located' if panel.get('different') else 'ok'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--all',action='store_true')
    group.add_argument('--sample',type=int,default=120)
    group.add_argument('--reviewed',action='store_true')
    group.add_argument('--logic',action='store_true',help='只测已核对且有独立真值表断言的逻辑图')
    group.add_argument('--retry', type=Path,help='只重新检查指定报告中失败的图框，按本次 --mode 测试')
    parser.add_argument('--seed',type=int,default=38)
    parser.add_argument('--chapter',type=int,nargs='+')
    parser.add_argument('--ocr',action='store_true',help='加入 RapidOCR、归一化及输入框回填环节')
    parser.add_argument('--mode',choices=['original','jpeg','context'],nargs='+',
                        default=['original','jpeg','context'])
    args = parser.parse_args()
    cv2.setNumThreads(1)
    catalog = ROOT/'notes'/'book_figures.jsonl'
    info = [json.loads(line) for line in catalog.read_bytes().splitlines()[1:] if line.strip()]
    by_id = {r['id']:r for r in info}
    items = [r['id'] for r in info if (not args.reviewed or r.get('reviewed')) and
             (not args.chapter or r['chapter'] in args.chapter)]
    if args.retry:
        retry = {r['sample'] for r in json.loads(args.retry.read_bytes()) if r['status'] not in ('ok','located')}
        items = [k for k in items if k in retry]
    elif args.logic:
        items = [k for k in items if by_id[k].get('reviewed') and by_id[k]['kind'] in LOGIC]
    elif not (args.all or args.reviewed):
        items = random.Random(args.seed).sample(items,min(args.sample,len(items)))
    if not items:
        parser.error('没有符合筛选条件的插图')
    out = []
    tic = time.perf_counter()
    count = Counter()
    rows = illustrations(ROOT/'data'/'textbooks.sqlite3',catalog,ids=set(items),pages=True)
    for i,(card,page) in enumerate(rows,1):
        for mode,g in samples(page,card['rect'],args.mode):
            begin = time.perf_counter()
            if args.ocr:
                scan = inspect_picture(cv2.imencode('.png',g)[1].tobytes())
                doc = scan['diagram']
            else:
                doc = read(g,[])
            status = check(card,doc,by_id)
            if args.ocr and status in ('ok','located') and doc['text'] not in scan['editable']:
                status = 'prefill'
            count[mode,status] += 1
            out.append(dict(sample=card['id'],mode=mode,ocr=args.ocr,status=status,
                            ids=[r['id'] for r in doc.get('references',[])],
                            kind=doc['kind'],seconds=round(time.perf_counter()-begin,3)))
        if i%100==0:
            print(f'{i}/{len(items)}，用时 {time.perf_counter()-tic:.0f} s',flush=True)
    for k,n in sorted(count.items()):
        print(*k,n)
    if args.report:
        args.report.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    return int(len(out)!=len(items)*len(set(args.mode)) or any(r['status'] not in ('ok','located') for r in out))


if __name__=='__main__':
    raise SystemExit(main())
