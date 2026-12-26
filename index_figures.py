"""用本地课程库及标注重建离线图像特征库。使用示例见 docs/figures.md。"""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'src'))
from figure_index import Atlas, INDEX, save_index


def read_db(file):
    return sqlite3.connect(Path(file).resolve().as_uri()+'?mode=ro', uri=True)


def exercises(db, annotations):
    with closing(read_db(db)) as conn:
        for row in json.loads(Path(annotations).read_bytes()):
            key = row['key']
            binary = conn.execute('SELECT blob FROM assets WHERE key=?', (key,)).fetchone()
            if not binary:
                raise ValueError('配图缺失 '+key)
            img = cv2.imdecode(np.frombuffer(binary[0], np.uint8), cv2.IMREAD_GRAYSCALE)
            if img is None:
                raise ValueError('无法解码 '+key)
            if 'clip' in row:
                h, w = img.shape
                x, y, r, b = (round(c*z/1000) for c, z in zip(row['clip'], [w,h,w,h]))
                img = img[y:b,x:r]
            row.update(id='hw-'+key+('-'+row['part'] if row.get('part') else ''), source='exercise')
            yield row, img


def book_page(page):
    """三本教材的图框以 1800 像素长边的整页为坐标系，PDF 原始纸张大小各不相同。"""
    import pymupdf as pdf
    s = 1800/max(page.rect.width, page.rect.height)
    pix = page.get_pixmap(matrix=pdf.Matrix(s,s), colorspace=pdf.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)


def illustrations(db, file, *, ids=None, pages=False):
    import pymupdf as pdf
    with file.open(encoding='utf-8') as fp:
        meta = json.loads(next(fp))
        annotations = [json.loads(s) for s in fp if s.strip()]
    with closing(read_db(db)) as conn:
        for entry in meta['books']:
            ch = entry['chapter']
            source = conn.execute('SELECT pdf FROM books WHERE chapter=?',(ch,)).fetchone()
            if not source or hashlib.sha256(source[0]).hexdigest()!=entry['digest']:
                raise ValueError('批注与当前课本版本不一致 '+entry['heading'])
            with pdf.open(stream=source[0], filetype='pdf') as book:
                last = 0
                for row in annotations:
                    if row['chapter']!=ch or (ids is not None and row['id'] not in ids):
                        continue
                    if row['page']!=last:
                        last = row['page']
                        image = book_page(book[last-1])
                    x,y,r,b = row['rect']
                    if not 0<=x<r<=image.shape[1] or not 0<=y<b<=image.shape[0]:
                        raise ValueError('图框越界 '+row['id'])
                    yield dict(row, source='book', **entry), (image if pages else image[y:b,x:r])
            del source
            pdf.TOOLS.store_shrink(100)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=ROOT/'data')
    parser.add_argument('--out', type=Path, default=INDEX)
    parser.add_argument('--cards', type=Path, default=ROOT/'notes'/'circuit_figures.json')
    parser.add_argument('--books', action='store_true', help='一并重建三本教材的插图索引')
    parser.add_argument('--books-only', action='store_true', help='只重建教材插图索引')
    parser.add_argument('--textures-only', action='store_true', help='仅更新深色版图的灰度特征')
    parser.add_argument('--catalog', type=Path, default=ROOT/'notes'/'book_figures.jsonl')
    args = parser.parse_args()
    cv2.setNumThreads(2)
    if not (args.books_only or args.textures_only):
        rows = exercises(args.data/'solutions.sqlite3', args.cards)
        print('作业图与分图', save_index(args.out/'exercises.npz', rows, detailed=True))
    if args.books or args.books_only:
        rows = illustrations(args.data/'textbooks.sqlite3', args.catalog)
        print('教材图与分图', save_index(args.out/'textbooks.npz',rows,scan=True))
    if args.books or args.books_only or args.textures_only:
        from document_tone import build
        atlas = Atlas(args.out/'textbooks.npz')
        ids = {c['id'] for i,c in enumerate(atlas.cards)
               if not c.get('reviewed') and atlas.bitmap(i).mean()>=.30}
        regions = illustrations(args.data/'textbooks.sqlite3',args.catalog,ids=ids)
        print('深色图形特征',build(args.out/'textbooks.tones.npz',regions,atlas.key))


if __name__ == '__main__':
    main()
