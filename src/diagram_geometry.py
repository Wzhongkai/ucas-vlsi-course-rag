"""图内直接可测的证据。线段和几何交点不等同于导电连接。坐标取上传图像的像素。"""
import re

import cv2
import numpy as np

def _strokes(mask, keep):
    bridge = np.ones((1, 3), np.uint8)
    segment = np.ones((1, keep), np.uint8)
    joined = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, bridge)
    long = cv2.morphologyEx(joined, cv2.MORPH_OPEN, segment)
    stats = cv2.connectedComponentsWithStats(long, connectivity=8)[2][1:]
    return [(int(x), int(y+(h-1)//2), int(x+w-1), int(h))
            for x,y,w,h,n in stats if h*4 <= w and n >= .50*w*h][:180]


def _nodes(horiz, vert, mask):
    """T 形节点、实点交叉和未确认的十字交叉分别记录，十字交叉不自动短接。"""
    h, w = mask.shape
    out = []
    for l,y,r,th in horiz:
        for t,x,b,tv in vert:
            tol = 2+max(th,tv)//2
            if not l-tol <= x <= r+tol or not t-tol <= y <= b+tol:
                continue
            axis_x = l+tol < x < r-tol
            axis_y = t+tol < y < b-tol
            if not axis_x and not axis_y:
                continue
            kind = 'T'
            if axis_x and axis_y:
                delta = max(2, max(th,tv)//2+1)
                filled = [mask[v,u] for u in (x-delta,x+delta) for v in (y-delta,y+delta)
                          if 0 <= u < w and 0 <= v < h]
                kind = 'dot' if sum(filled) >= 3 else 'cross'
            out.append([x,y,kind])
            if len(out) >= 180:
                return out
    return out


def _outlines(mask):
    h, w = mask.shape
    contours = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]
    rings, boxes = [], []
    for c in contours[:3500]:
        x,y,a,b = cv2.boundingRect(c)
        if min(a,b) < 5:
            continue
        area = cv2.contourArea(c)
        if area < .4*a*b:
            continue
        p = cv2.arcLength(c,True)
        if min(a,b) >= max(20, min(w,h)*.065) and area > .85*a*b and len(cv2.approxPolyDP(c,.026*p,True))==4:
            boxes.append([x,y,x+a,y+b])
        elif (.76 < a/b < 1.31 and max(a,b) < .112*max(w,h)
              and area*12.566 > .70*p*p and not mask[y+b//2,x+a//2]):
            # 同时检查竖直引线，水平传输门的反相泡可能在上端或下端。
            mid = y+b//2
            stop = max(3,a//2)
            left = mask[mid-1:mid+2,max(0,x-stop):x]
            right = mask[mid-1:mid+2,x+a:x+a+stop]
            mx = x+a//2
            top = mask[max(0,y-stop):y,mx-1:mx+2]
            bottom = mask[y+b:y+b+stop,mx-1:mx+2]
            if any(s.shape[1]>=stop and s.any(axis=0).all() for s in (left,right,top.T,bottom.T)):
                pt = [x+a//2,mid]
                if not any(max(abs(pt[j]-q[j]) for j in (0,1)) <= 3 for q in rings):
                    rings.append(pt)
    return boxes[:70], rings[:60]


def waves(mask):
    """只报告确有水平平台及相连垂直边沿的二电平轨迹。顺序为逐列、各列从上到下。"""
    h,w = mask.shape
    horiz = _strokes(mask, max(12, round(w*.053)))
    # 未标时间轴的波形只保留翻转方向，不从截图宽度猜测 ns。
    tracks = []
    for l,y,r,d in sorted(horiz, key=lambda p:p[0]):
        if r-l < max(14,w*.075):
            continue
        for x,z,end,th in horiz:
            span = abs(z-y)
            if (end <= r or end-x < max(14,w*.075) or abs(x-r)>max(4,th+d)
                    or not max(9, 3*max(d,th)) <= span < .72*h):
                continue
            patch = mask[min(y,z):max(y,z)+1, max(0,min(x,r)-3):max(x,r)+4]
            if not patch.size or patch.any(axis=1).mean()<.92:
                continue
            if max(d,th) > span*.22:
                continue
            tracks.append(dict(x=(r+x)//2, y=(y+z)//2, direction='↑' if z<y else '↓',
                               box=[l,min(y,z),end+1,max(y,z)+1]))
    return sorted(tracks,key=lambda t:(t['y'],t['x']))[:60]


def waveform_text(edges):
    if not edges:
        return ''
    rows = []
    for hit in edges:
        y = hit['y']
        band = next((row for row in rows if abs(y-row[0]['y']) <=
                     max(4,.22*(hit['box'][3]-hit['box'][1]))),None)
        if band is None:
            rows.append([hit])
        else:
            band.append(hit)
    return '各行可见跳变（从上到下，行内从左到右）'+ '、'.join(
        ''.join(v['direction'] for v in sorted(row,key=lambda t:t['x'])) for row in rows[:12])+'。'


def geometry(ink, lines, rect=None):
    l,t,r,b = rect if rect is not None else (0,0,ink.shape[1],ink.shape[0])
    l,t,r,b = max(0,l), max(0,t), min(ink.shape[1],r), min(ink.shape[0],b)
    if r<=l or b<=t:
        l,t,r,b = 0,0,ink.shape[1],ink.shape[0]
    mask = ink[t:b,l:r].copy()
    # 对没有长直线的版图、扫描照片或曲线也保留实测轮廓，避免只返回书名和页码。
    ink_pixels = cv2.countNonZero(mask)
    sx,sy,sw,sh = cv2.boundingRect(mask)
    contours = cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
    regions = []
    for x,y,w,h in sorted((cv2.boundingRect(c) for c in contours),key=lambda box:-box[2]*box[3]):
        if w*h < .015*mask.size or len(regions)==12:
            break
        regions.append([x+l,y+t,x+w+l,y+h+t])
    labels = []
    for cell in lines:
        x,y,X,Y = cell['box']
        txt = cell['text'].strip()
        if not (2*l<=x+X<=2*r and 2*t<=y+Y<=2*b):
            continue
        if len(txt) <= 32 and cell.get('confidence',0) >= .58 and re.search('[A-Za-z0-9一-龥α-ωΩΔ]',txt):
            labels.append(dict(text=txt,box=[x,y,X,Y],confidence=cell['confidence']))
        if cell.get('confidence',0)>=.68 and (X-x) < .72*(r-l) and (Y-y) < .18*(b-t):
            mask[max(0,y-t+1):Y-t-1, max(0,x-l+1):X-l-1] = 0
    keep = max(12, round(max(mask.shape)*.029))
    h = _strokes(mask, keep)
    v = _strokes(mask.T.copy(), keep)
    ports = _nodes(h, v, mask)
    boxes, rings = _outlines(mask)
    edges = waves(mask)
    return dict(ink_bounds=[sx+l,sy+t,sx+sw+l,sy+sh+t], ink_pixels=ink_pixels,
                regions=regions, horizontal=[[x+l,y+t,z+l,y+t] for x,y,z,_ in h],
                vertical=[[x+l,y+t,x+l,z+t] for y,x,z,_ in v],
                junctions=[[x+l,y+t,k] for x,y,k in ports],
                rings=[[x+l,y+t] for x,y in rings],
                rectangles=[[a+l,c+t,d+l,e+t] for a,c,d,e in boxes],
                edges=[dict(x=e['x']+l, y=e['y']+t, direction=e['direction'],
                            box=[z+(t if j%2 else l) for j,z in enumerate(e['box'])]) for e in edges],
                labels=labels[:64])


def outline_report(features):
    h, v = len(features['horizontal']),len(features['vertical'])
    labels = list(dict.fromkeys(s['text'] for s in features['labels'] if s['confidence']>=.79))
    if h+v < 5 or (not v and not features['rectangles']):
        return ''
    result = [f'可见较长水平线 {h} 段、竖线 {v} 段。']
    counts = [kind for x,y,kind in features['junctions']]
    if counts:
        result.append('几何交点中有 '+str(counts.count('T'))+' 处 T 形、'+str(counts.count('dot'))+
                      ' 处疑似实点、'+str(counts.count('cross'))+' 处交叉待确认。')
    if features['rings']:
        result.append('带引出线的空心圆候选 '+str(len(features['rings']))+' 处，需核对是否为反相端。')
    if labels:
        result.append('OCR 标注为 '+'、'.join(labels[:18])+'。')
    return '\n'.join(result)
