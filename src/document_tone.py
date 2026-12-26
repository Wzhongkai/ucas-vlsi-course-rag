"""比对深色版图的灰度纹理。二值图可能把不同版图都看成同一个实心矩形。"""
from functools import lru_cache

import cv2
import numpy as np


def _areas(gray):
    mask = (gray < 170).astype(np.uint8)
    if cv2.countNonZero(mask) < .17*mask.size:
        return []
    patch = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7,7),np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0)
    stats = cv2.connectedComponentsWithStats(patch, connectivity=8)[2][1:]
    boxes = []
    for x,y,a,b,n in sorted(stats,key=lambda s:-int(s[4]))[:6]:
        if min(a,b)<26 or a*b<.14*mask.size or n<.60*a*b:
            continue
        boxes.append(tuple(map(int,(x,y,x+a,y+b))))
    return boxes


def build(path, rows, atlas_key):
    images, ids, aspects = [], [], []
    for card,gray in rows:
        if card.get('reviewed'):
            continue
        for x,y,r,b in _areas(gray)[:1]:
            img = cv2.resize(gray[y:b,x:r],(96,96),interpolation=cv2.INTER_AREA)
            if img[9:-9,9:-9].std()<4:
                continue
            images.append(img)
            ids.append(card['id'])
            aspects.append((r-x)/(b-y))
    temp = path.with_suffix('.building')
    with temp.open('wb') as out:
        np.savez_compressed(out, images=np.asarray(images), ids=np.asarray(ids),
                            aspects=np.asarray(aspects), atlas_key=atlas_key)
    temp.replace(path)
    return len(images)


@lru_cache(1)
def _load(path, version):
    with np.load(path,allow_pickle=False) as refs:
        return refs['images'],refs['ids'].tolist(),refs['aspects'], str(refs['atlas_key'])


def find(gray, path, atlas_key):
    boxes = _areas(gray)
    if not boxes:
        return []
    images,ids,aspects,key = _load(path,path.stat().st_mtime_ns)
    if key != atlas_key:
        return []
    hits = []
    for x,y,r,b in boxes:
        ratio = (r-x)/(b-y)
        img = cv2.resize(gray[y:b,x:r],(96,96),interpolation=cv2.INTER_AREA)
        if img[8:-8,8:-8].std()<3:
            continue
        img = cv2.GaussianBlur(img,(5,5),1.)
        for i in np.flatnonzero(abs(aspects/ratio-1)<.20):
            ref = images[i]
            region = cv2.GaussianBlur(ref,(5,5),1.)[9:-9,9:-9]
            score = 0.
            for side in (78, 75, 81, 71, 84):
                tpl = cv2.resize(region,(side,side))
                match = cv2.matchTemplate(img,tpl,cv2.TM_CCOEFF_NORMED)
                score = max(score,float(match.max()))
                if score>.955:
                    break
            if score > .81:
                hits.append((ids[i],round(score,5),[x,y,r,b]))
    return sorted(hits,key=lambda z:-z[1])[:6]
