"""离线图像检索。先按轮廓/局部关键点召回，再逐图配准、双向核对笔画。

只读本机的特征文件。不从题号、文件名、OCR 题干或文本检索排名选择电路。
坐标均为左闭右开。对不上图或与原图局部不一致时不提供原图的接线和数值。
"""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import threading

import cv2
import numpy as np

BASE = Path(__file__).resolve().parents[1]
INDEX = BASE / 'notes' / 'figures'
SIDE = 800
TILE = 28
VERSION = 1


def binary(gray, scan=False):
    """保留细灰线。先到此处二值化，避免缩小电路时丢失浅色的引线。"""
    if min(gray.shape[:2]) < 4:
        return np.zeros_like(gray, np.uint8)
    t, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_OTSU)
    bg = float(np.percentile(gray[::5, ::5], 86))
    level = min(245, max(182, t + 55, bg*.944), bg - 10)
    if scan:
        # 纸张背面的透印会把整幅扫描图连成一块。教材索引和查询用相同的抑制阈值。
        # 有些例题印在半色调的浅灰底上，用局部亮度抑制网点，保留真正的电路细线。
        blurred = cv2.GaussianBlur(gray, (3,3), .53)
        surround = cv2.blur(blurred, (17,17))
        level = min(level, bg*.83)
        level = np.minimum(level, np.maximum(146, surround.astype(np.int16)-26))
        gray = blurred
    mask = (gray < level).astype(np.uint8)
    # 保留只有一个像素宽的反号和导线，消除压缩在文字周围留下的零星小点。
    if min(gray.shape) >= 60:
        _, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        allowed = np.maximum(stats[:, 2], stats[:, 3]) >= max(3, round(max(gray.shape)*.003))
        allowed[0] = False
        mask = allowed.astype(np.uint8)[labels]
    return mask


def tight(a, rect=None):
    x, y, r, b = rect if rect is not None else (0, 0, a.shape[1], a.shape[0])
    if r <= x or b <= y:
        return None
    l, t, w, h = cv2.boundingRect(a[y:b, x:r])
    if w < 12 or h < 10:
        return None
    return (x+l, y+t, x+l+w, y+t+h)


def crop(a, rect):
    x, y, r, b = rect
    return a[y:b, x:r]


def area(rect):
    return max(0, rect[2]-rect[0])*max(0, rect[3]-rect[1])


def common(a, b):
    return area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def canonical(ink, size=SIDE):
    h, w = ink.shape
    ratio = size/max(w, h)
    method = cv2.INTER_AREA if ratio < 1 else cv2.INTER_LINEAR
    resized = cv2.resize(ink*255, (max(1, round(w*ratio)), max(1, round(h*ratio))),
                         interpolation=method)
    return (resized >= (max(30, round(120*ratio)) if ratio < 1 else 120)).astype('uint8')


def silhouette(ink):
    tile = cv2.resize(ink.astype(np.float32), (TILE, TILE), interpolation=cv2.INTER_AREA)
    # 以邻域的墨迹密度描述结构，降低不同笔宽和扫描噪声的影响。
    tile = cv2.GaussianBlur(tile, (3, 3), .64)
    tile = np.sqrt(np.maximum(0., tile)).ravel()
    tile -= tile.mean()*.58
    return tile / (np.linalg.norm(tile)+1e-8)


def features(ink, limit):
    """保留线端、转角和标注等局部特征，同一位置仅保留一个稳定尺度。"""
    a = cv2.copyMakeBorder(ink*255, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=0)
    detector = cv2.SIFT_create(nfeatures=limit*3, contrastThreshold=.025, edgeThreshold=14)
    points = sorted(detector.detect(a), key=lambda k: -k.response)
    seen = set()
    kept = []
    for k in points:
        pos = tuple(round(v/4) for v in k.pt)
        if pos in seen or k.size > 75:
            continue
        seen.add(pos)
        k.angle = 0.  # 扫描件和截图通常为正向，避免细线产生相反的主方向。
        kept.append(k)
        if len(kept) == limit:
            break
    if not kept:
        return np.empty((0, 2), np.float32), np.empty((0, 128), np.float32)
    kp, raw = detector.compute(a, kept)
    xy = np.float32([k.pt for k in kp]) - 12
    desc = np.sqrt(raw/(raw.sum(axis=1, keepdims=True)+1e-8))
    return xy, desc


def _pca(desc):
    if len(desc) < 40:
        return np.zeros(128, np.float32), np.eye(128, dtype=np.float32)
    train = desc[::max(1, len(desc)//36000)]
    mean, axes = cv2.PCACompute(train, mean=None, maxComponents=32)
    return mean.ravel(), axes


def _project(raw, mean, axes):
    if not len(raw):
        return np.empty((0, len(axes)), np.float32)
    return cv2.gemm(raw - mean, axes, 1, None, 0, flags=cv2.GEMM_2_T)


def save_index(path, rows, *, detailed=False, scan=False):
    """rows 为 (卡片, 原图灰度阵列)。不保存上传图片、整页文本或模型权重。"""
    records, shapes, offsets, blobs, ids, desc, coords = [], [], [0], [], [], [], []
    tones, ends = [], [0]
    for card, gray in rows:
        raw = binary(gray, scan=scan)
        bounds = tight(raw)
        if not bounds:
            raise ValueError('找不到图内笔画 '+str(card.get('id')))
        ink = canonical(crop(raw, bounds))
        i = len(records)
        xy, ft = features(ink, 420 if detailed else 138)
        ids.extend([i]*len(ft))
        desc.append(ft)
        coords.append(xy)
        h, w = ink.shape
        records.append(dict(card, size=[w, h]))
        shapes.append(silhouette(ink))
        # 位图只供比对细节使用，1 bit/像素。按行保存便于快速切片解压。
        blob = np.packbits(ink).tobytes()
        offsets.append(offsets[-1]+len(blob))
        blobs.append(blob)
        if detailed or (scan and card.get('reviewed')):
            # 对接线图另存灰阶，可区分扫描的淡色边框、压缩伪影与真实的控制线。
            g = cv2.resize(crop(gray, bounds), (w, h), interpolation=cv2.INTER_AREA)
            if scan:
                # 四级灰度只区分实笔画、淡笔画、纸背和背景，避免保存整幅连续色调扫描件。
                g = np.select([g<132,g<181,g<228],[48,158,210],default=255).astype(np.uint8)
            tones.append(cv2.imencode('.png', g,[cv2.IMWRITE_PNG_COMPRESSION,4])[1].tobytes())
            ends.append(ends[-1]+len(tones[-1]))
        else:
            ends.append(ends[-1])
    if not records or len({x['id'] for x in records}) != len(records):
        raise ValueError('缺少插图或图标识重复')
    d = np.concatenate(desc)
    mean, axes = _pca(d)
    if len(records) >= 65536:
        raise ValueError('一个索引最多 65535 张图，可按书分卷')
    # 0.004 的量化步长把 128 维浮点向量压缩到每个关键点 32 字节。
    data = dict(version=VERSION, cards=np.frombuffer(json.dumps(records, ensure_ascii=False,
                separators=(',', ':')).encode('utf-8'), np.uint8), mean=mean, axes=axes,
                ids=np.asarray(ids, np.uint16), xy=np.round(np.concatenate(coords)*4).astype(np.int16),
                feat=np.rint(_project(d, mean, axes)*250).clip(-127, 127).astype(np.int8),
                shape=np.rint(np.float32(shapes)*720).clip(-127, 127).astype(np.int8),
                offsets=np.array(offsets), bits=np.frombuffer(b''.join(blobs), np.uint8))
    if tones:
        data.update(ends=np.array(ends), tones=np.frombuffer(b''.join(tones), np.uint8))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.building').open('wb') as f:
        np.savez_compressed(f, **data)
    path.with_suffix('.building').replace(path)
    return len(records)


def runs(mask, gap=1):
    idx = np.flatnonzero(mask)
    if not len(idx):
        return []
    edges = np.flatnonzero(np.diff(idx) > gap+1)
    return [(int(i), int(j+1)) for i, j in zip(idx[np.r_[0, edges+1]], idx[np.r_[edges, -1]])]


def rectangles(ink):
    """候选包含整图、图文之间的空白分隔带和左右并列的子图。"""
    h, w = ink.shape
    boxes = {}
    def add(rect):
        r = tight(ink, rect)
        if not r or r in boxes:
            return
        x, y, a, b = r
        if a-x < 38 or b-y < 23 or area(r) < 2700:
            return
        boxes[r] = None
    add((0, 0, w, h))
    for l, r in runs(ink.any(0), max(12, round(w*.031))):
        add((l, 0, r, h))
    # 波形间留白经常大于题干与图之间的留白。也尝试成组的相邻区域。
    wide = [(y,b) for y,b in runs(ink.any(1), 6) if b-y > max(15, .065*h)]
    if 2 <= len(wide) <= 7:
        for i,(y,_) in enumerate(wide):
            for _,b in wide[i+1:i+4]:
                add((0,y,w,b))
    for gap in sorted({0, 3, max(4, round(max(w, h)*.011)), max(6, round(h*.041))}):
        bands = [(y, b) for y, b in runs(ink.any(1), gap) if b-y >= 22]
        for y, b in bands:
            add((0, y, w, b))
            if b-y < max(32, h*.046):
                continue
            for l, r in runs(ink[y:b].any(0), max(12, round(w*.048))):
                add((l, y, r, b))
    bands = runs(ink.any(1), max(3, round(h*.006)))
    # 插图主块两侧可能还有短尺寸线/地线。连同相邻的标注尝试纵向分栏。
    for j, (top, end) in enumerate(bands):
        if end-top < h*.18:
            continue
        for y, _ in bands[max(0, j-2):j+1]:
            for _, b in bands[j:j+4]:
                if b-y > (end-top)*1.72:
                    continue
                for l, r in runs(ink[y:b].any(0), max(8, round(w*.032))):
                    if .16*w < r-l < .90*w:
                        add((l, y, r, b))
    # 页边标题、图注与斜印的表格边框会在行投影中相接。另取较大闭合轮廓的范围。
    if w*h>=20000:
        for contour in cv2.findContours(ink,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
            x,y,dx,dy=cv2.boundingRect(contour)
            if dx*dy>.12*w*h and dx>.28*w and dy>.10*h:
                add((x,y,x+dx,y+dy))
    return sorted(boxes, key=area, reverse=True)[:52]


def transform(ref, rect):
    x, y, r, b = rect
    w, h = ref['size']
    return np.float32([[(r-x)/w, 0, x], [0, (b-y)/h, y]])


def mapped_box(w, h, m, width, height):
    corners = np.float32([[0, 0], [w, 0], [w, h], [0, h]]) @ m[:, :2].T + m[:, 2]
    x, y = np.floor(corners.min(0))
    r, b = np.ceil(corners.max(0))
    return (max(0, int(x)), max(0, int(y)), min(width, int(r)), min(height, int(b)))


def _agreement(a, b, tol):
    count = int(a.sum())
    if not count:
        return 0., a
    dist = cv2.distanceTransform(1-b, cv2.DIST_L2, 3)
    diff = (dist > tol).astype(np.uint8) & a
    return 1. - float(diff.sum())/count, diff


def _registration(src, ref, m):
    h, w = ref.shape
    def warp(mat):
        return cv2.warpAffine(src*255, mat, (w, h), flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    a = warp(m)
    if not a.any():
        return None
    # 对裁剪、JPEG 重采样和 1～2 像素的边框误差做小幅配准。禁止镜像、旋转或局部形变。
    f = min(1., 360/max(w, h))
    def shrink(x):
        return cv2.GaussianBlur(cv2.resize(x, None, fx=f, fy=f, interpolation=cv2.INTER_AREA), (5, 5), 1.)
    try:
        correction = np.eye(2, 3, dtype=np.float32)
        cc, correction = cv2.findTransformECC(shrink(ref*255), shrink(a), correction, cv2.MOTION_AFFINE,
                                     (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 18, .00003), None, 3)
        if cc < .37:
            return None
        if np.max(np.abs(correction[:, :2]-np.eye(2))) < .09 and np.max(abs(correction[:, 2])) < 20:
            correction[:, 2] /= f
            m = m[:, :2] @ correction + np.column_stack((np.zeros((2, 2), np.float32), m[:, 2]))
            a = warp(m)
    except cv2.error:
        return None
    return m, (a > 89).astype(np.uint8)


def _change(diff, scale, strict):
    """按连通的差异块检查小标注，不用全图相似度掩盖一个反号/数字的改变。"""
    if not diff.any():
        return False
    joined = cv2.dilate(diff, np.ones((5, 5), np.uint8))
    _, regions, stats, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    counts = np.bincount(regions[diff != 0])
    limit = max(10, round(7/max(.2, scale))) if strict else max(24, round(13/max(.2, scale)))
    for n in np.flatnonzero(counts >= limit):
        if max(stats[n, 2:4]) >= (10 if strict else 14):
            return True
    return False


def _gray_change(reference, gray, m, scale, outlines=None):
    h, w = reference.shape
    # 链接同一引脚时重采样可能落在一像素的细线两侧，先聚合再比较。
    if scale > 1.12:
        gray = cv2.GaussianBlur(gray, (3, 3), .52*scale)
    patch = cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                           borderMode=cv2.BORDER_CONSTANT, borderValue=255)
    diff = np.zeros((h,w), np.uint8)
    for j,(a, b) in enumerate(((reference, patch), (patch, reference))):
        nearby = cv2.erode(b, np.ones((3, 3), np.uint8)) if scale >= .64 else cv2.erode(b, np.ones((5, 5), np.uint8))
        delta = ((a < 174) & (nearby > 218) & (nearby.astype(np.int16)-a > 88)).astype(np.uint8)
        if outlines is None and scale >= .45:
            # 浅灰沟道、控制线可能比字符淡。连续十几个像素都在另一张图变成纸白时，
            # 单独拦截这段断线，避免整图相似度很高时沿用原接线。
            pale = ((nearby > 246) & (nearby.astype(np.int16)-a > 52)).astype(np.uint8)
            for k in ((1, 12), (12, 1)):
                if cv2.morphologyEx(pale, cv2.MORPH_OPEN, np.ones(k, np.uint8),
                                    borderType=cv2.BORDER_CONSTANT, borderValue=0).any():
                    return True
        if outlines is not None and delta.any():
            # 原书扫描先二值化和先缩放灰阶图时，一像素细线有时只在其中一个版本可见。
            # 仅在对面实际也测得了相应的笔画时才消除灰度差。缺失横线仍保留。
            ink = outlines[1-j]
            delta &= 1-cv2.dilate(ink,np.ones((5,5),np.uint8))
            # 书上外框常正好落在裁剪边界。只对横跨整幅图的连续框线容忍边缘取整，
            # 短反号、数字或框内接线仍逐点比较。作业图不使用这一宽容规则。
            for change,border in ((delta,outlines),(delta.T,tuple(v.T for v in outlines))):
                for band in (slice(0,2),slice(-2,None)):
                    if any(v[band].mean(1).max()>.67 for v in border):
                        change[band]=0
        diff |= delta
    return _change(diff, scale, True)


def verify(src, ref, mat, strict, gray=None, tone=None):
    scale = math.hypot(*mat[:, 0])
    location_only = not strict and tone is None
    min_scale = .085 if location_only else .105
    if not min_scale <= scale <= 9 or abs(mat[1, 0]) > scale*.105 or mat[0, 0] < 0:
        return None
    h, w = ref.shape
    box = mapped_box(w, h, mat, src.shape[1], src.shape[0])
    if area(box) < .87*(scale**2)*w*h or area(box) < 2600:
        return None
    match = _registration(src, ref, mat)
    if match is None:
        return None
    mat, patch = match
    tol = min(6., max(2., 1.34/scale))
    coverage, missing = _agreement(ref, patch, tol)
    precision, extra = _agreement(patch, ref, tol)
    score = 2*coverage*precision/(coverage+precision+1e-9)
    # 浅灰填充在缩放后可能被二值化滤掉。只对无结构标注的教材图回看原灰度。
    # 要求截图实测笔画已有充分对应，再核对缺笔处的颜色。补证结果只供原页定位。
    weak = scale < .105
    if (location_only and gray is not None and .68 <= coverage < .94 and
            precision > .935 and score < .92):
        aligned = cv2.warpAffine(gray, mat, (w, h), flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,
                                 borderMode=cv2.BORDER_CONSTANT, borderValue=255)
        faint = cv2.erode(aligned, np.ones((5,5), np.uint8))
        support = np.count_nonzero((missing>0) & (faint<194))
        coverage += support/max(1, int(ref.sum()))
        score = 2*coverage*precision/(coverage+precision+1e-9)
        weak = True
    if min(coverage, precision) < .78 or score < .85:
        return None
    changed = (weak or score < (.961 if strict else .932) or
               (_gray_change(tone, gray, mat, scale, None if strict else (ref,patch)) if tone is not None
                else _change(missing | extra, scale, strict)))
    return dict(bounds=list(mapped_box(w, h, mat, src.shape[1], src.shape[0])),
                score=round(score, 5), changed=bool(changed))


class Query:
    def __init__(self, gray, *, scan=False):
        self.gray = gray
        self.ink = binary(gray, scan=scan)
        self.rects = rectangles(self.ink)
        self.shapes = np.float32([silhouette(crop(self.ink, r)) for r in self.rects])
        self.aspects = np.float32([(r-x)/(b-y) for x, y, r, b in self.rects])
        self._points = None

    def points(self):
        if self._points is None:
            h, w = self.ink.shape
            scale = min(2.5, 1350/max(h, w))
            resized = canonical(self.ink, max(1, round(scale*max(h, w))))
            xy, d = features(resized, 900)
            self._points = xy/scale, d
        return self._points


class Atlas:
    def __init__(self, path):
        self.path = Path(path)
        with np.load(self.path, allow_pickle=False) as z:
            if int(z['version']) != VERSION:
                raise ValueError('插图索引版本不匹配')
            raw = z['cards'].tobytes()
            self.key = hashlib.sha256(raw).hexdigest()
            self.cards = json.loads(raw)
            self.by_id = {card['id']: card for card in self.cards}
            self.shapes = z['shape'].astype(np.float32)
            self.shapes /= np.maximum(np.linalg.norm(self.shapes, axis=1, keepdims=True), 1e-6)
            self.aspects = np.float32([r['size'][0]/r['size'][1] for r in self.cards])
            self.ids, self.xy, self.f, self.mean, self.axes = (z[k] for k in ('ids','xy','feat','mean','axes'))
            self.offsets, self.bits = z['offsets'], z['bits']
            self.ends, self.tones = (z['ends'], z['tones']) if 'ends' in z else (None, None)
        self._matcher, self._training = None, None
        self.lock = threading.RLock()
        # 同一幅图可能有两个只差留白的框。逐位相同、图号和页码相同才视为同图。
        self.copies = {}
        identical = {}
        for i,c in enumerate(self.cards):
            if c.get('source')!='book' or c.get('reviewed'):
                continue
            code = hashlib.sha256(self.bits[self.offsets[i]:self.offsets[i+1]]).digest()
            identity = (c['chapter'], c['page'], c.get('number'), tuple(c['size']), code)
            self.copies[c['id']] = identical.setdefault(identity, [])
            self.copies[c['id']].append(c)

    def bitmap(self, i):
        w, h = self.cards[i]['size']
        return np.unpackbits(self.bits[self.offsets[i]:self.offsets[i+1]], count=w*h).reshape(h, w)

    def texture(self, gray):
        """只返回出处候选，绝不从灰度纹理推断连接。"""
        from document_tone import find
        path = self.path.with_suffix('.tones.npz')
        if not path.is_file():
            return
        hits = find(gray, path, self.key)
        if not hits or hits[0][1]<.89:
            return
        k,score,bounds = hits[0]
        card = self.by_id[k]
        if card.get('reviewed'):
            return
        alt = []
        for key,value,box in hits[1:]:
            if score-value>.054:
                break
            other = self.by_id[key]
            if (box!=bounds or not card.get('number') or not all(card.get(t)==other.get(t)
                    for t in ('chapter','page','number'))):
                return
            if value>=.94 and not other.get('reviewed'):
                alt.append(other)
        return dict(card=card,score=score,bounds=bounds,changed=True,texture=True,also=alt)

    def _pose(self, q):
        xy, raw = q.points()
        if len(xy) < 4 or len(self.f) < 4:
            return
        v = _project(raw, self.mean, self.axes)*250
        with self.lock:
            if self._matcher is None:
                self._training = self.f.astype(np.float32)
                self._matcher = cv2.flann_Index(self._training, dict(algorithm=1, trees=2))
            idx, dist = self._matcher.knnSearch(v, 4, params=dict(checks=55))
        # 不要求同一局部只有一个近邻。电路里常有许多完全相同的门。
        row, col = np.where((dist < 15000) & (dist <= dist[:, :1]*1.55+20) & (idx >= 0))
        ids = self.ids[idx[row, col]]
        support = np.bincount(ids, minlength=len(self.cards))
        for i in np.argsort(-support)[:18]:
            if support[i] < 4:
                break
            mask = ids == i
            xy0 = self.xy[idx[row[mask], col[mask]]].astype(np.float32)/4
            xy1 = xy[row[mask]]
            m, votes = cv2.estimateAffinePartial2D(xy0, xy1, method=cv2.RANSAC, ransacReprojThreshold=4,
                                                   maxIters=600, confidence=.995, refineIters=8)
            if m is None or int(votes.sum()) < 4:
                continue
            spread = np.ptp(xy0[votes.ravel() != 0], axis=0)/self.cards[i]['size']
            if max(spread) < .31 or min(spread) < .08:
                continue
            yield int(i), m.astype(np.float32)

    def search(self, q, *, strict=True, local=True):
        if not q.rects:
            return []
        sims = cv2.gemm(q.shapes, self.shapes, 1., None, 0., flags=cv2.GEMM_2_T)
        rel = q.aspects[:, None]/self.aspects[None, :]
        sims[(rel > 1.105) | (rel < .905)] = 0
        result = []

        def needs_context(hits):
            # 只认到一个子图时，检查四周是否还有被二值化滤去的浅灰图形。
            if (not hits or strict or area(q.rects[0]) > .55*q.gray.size or
                    not all(t['card'].get('panel') and not t['card'].get('reviewed') for t in hits)):
                return False
            x,y,r,b = q.rects[0]
            surrounding = (q.gray < 240).astype(np.uint8)
            surrounding[max(0,y-5):b+5,max(0,x-5):r+5] = 0
            return cv2.countNonZero(surrounding) > .001*q.gray.size

        # 同一分辨率的原始裁图无需用插值逼近。逐像素相同才跳过配准，
        # 以免原来就很细的笔画被再次采样后消失，误报局部改动。
        if not strict and len(self.cards):
            candidates = np.flatnonzero(sims[0]>.994)
            if len(candidates):
                ink = canonical(crop(q.ink, q.rects[0]))
                for i in candidates:
                    if np.array_equal(ink,self.bitmap(i)):
                        result.append(dict(card=self.cards[i],bounds=list(q.rects[0]),score=1.,changed=False))
                if result and not needs_context(result):
                    return disjoint(result)
        def check(i, m):
            tone = None if self.tones is None or self.ends[i]==self.ends[i+1] else cv2.imdecode(
                self.tones[self.ends[i]:self.ends[i+1]], cv2.IMREAD_GRAYSCALE)
            r = verify(q.ink, self.bitmap(i), m, strict, q.gray, tone)
            if r is not None:
                result.append(dict(r, card=self.cards[i]))
        for v in np.argsort(-sims.ravel())[:9]:
            j, i = map(int, divmod(v, len(self.cards)))
            if sims[j, i] < (.77 if strict else .71):
                break
            check(i, transform(self.cards[i], q.rects[j]))
            # 扫描纸背的零星透印可能改变最外层墨迹范围。根据不受影响的一边
            # 恢复等比例候选，仍须用整幅图和灰阶笔画重新验证，不外推连接。
            if not strict and sims[j,i]>.87 and .025<abs(rel[j,i]-1)<.098 and not result:
                x,y,r,b=q.rects[j]
                if rel[j,i]>1:
                    H=round((r-x)/self.aspects[i])
                    boxes=[(x,b-H,r,b),(x,y,r,y+H)]
                else:
                    W=round((b-y)*self.aspects[i])
                    boxes=[(r-W,y,r,b),(x,y,x+W,b)]
                for box in boxes:
                    check(i,transform(self.cards[i],box))
                    if result:break
        if needs_context(result) or (local and not any(
                not x['changed'] and area(x['bounds']) > .79*area(q.rects[0]) for x in result)):
            for i, m in self._pose(q):
                check(i, m)
        return disjoint(result)


def disjoint(proposals):
    chosen = []
    # 完整图与其子图同时命中时优先保留完整范围；轻微差异也须留给后续验证，不能被小块覆盖。
    def priority(hit):
        penalty = .016 if hit['changed'] else 0.
        # 与母图有局部差异时，优先保留确实吻合的子图，不借母图推断被裁掉的部分。
        if hit['changed'] and hit['card']['source']=='book' and not hit['card'].get('reviewed'):
            penalty = .05
        return hit['score'] + .071*math.log(area(hit['bounds'])) - penalty
    for item in sorted(proposals, key=priority, reverse=True):
        r = item['bounds']
        prev = next((t for t in chosen if common(r,t['bounds']) >
                     .36*min(area(r),area(t['bounds']))), None)
        if not prev:
            chosen.append(item)
        elif (item['card'].get('source') == prev['card'].get('source') == 'book' and
              item['card']['id'] != prev['card']['id'] and
              common(r,prev['bounds']) > .88*max(area(r), area(prev['bounds'])) and
              abs(item['score']-prev['score']) < .019 and not item['changed']):
            # 同一教材的习题和正文可能出现同一个电路。保留两处出处，不把图像相同当作页码唯一。
            other = prev.setdefault('also', [])
            if all(p['id'] != item['card']['id'] for p in other):
                other.append(item['card'])
    return sorted(chosen, key=lambda r: (r['bounds'][1]//50, r['bounds'][0]))[:8]


@lru_cache(2)
def _cached(path, version):
    return Atlas(path)


def load(path):
    """索引文件原子替换后自动生效，避免旧进程持续使用过期标注。"""
    path = Path(path)
    info = path.stat()
    return _cached(path,(info.st_mtime_ns,info.st_size,info.st_ino))
