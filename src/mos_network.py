"""从常规竖直 MOS 符号重建单级静态互补网络，按导线连通分量枚举路径。"""
import re
from collections import Counter,defaultdict

import cv2
import numpy as np

from cmos_image import gates, label, strokes
from solvers import truth


def static_record(up, down):
    """上、下拉导通式必须对每组输入恰好一个成立。"""
    if not up or not down:
        raise ValueError('请同时提供上拉、下拉导通条件。')
    if any(not re.fullmatch(r'[A-Z!()+&]{1,120}',x) for x in (up,down)):
        raise ValueError('导通式请用单字母、!、&、+ 和括号。')
    expected=f'!({down})'
    comparison=truth(expected,up)
    if not comparison.startswith('两式在所有输入上等价'):
        raise ValueError('上拉和下拉未能互补，可能出现悬空或争用。请核对导通条件。')
    return dict(kind='static',topology=dict(pun=up,pdn=down),expression=expected,
                text=f'静态 CMOS 互补网络。\n上拉导通 = {up}\n下拉导通 = {down}',
                explanation='上拉导通时输出高电平，下拉导通时输出低电平。两者互补，输出等于下拉条件的反相。',
                verified_rows=len(comparison.splitlines()[2:]))


def parse_static(text):
    def take(name):
        rows=re.findall(r'(?m)^[ \t]*'+name+r'导通[ \t]*[=:：＝][ \t]*(.*)$',text)
        if len(rows)!=1:
            raise ValueError('请保留一行'+name+'导通式。')
        val=re.sub(r'\s+', '',rows[0].upper()).translate(str.maketrans('·×*∧∨~¬＋｜','&&&&+!!++'))
        return re.sub(r'(?<=[A-Z)])(?=[A-Z!(])','&',val)
    return static_record(take('上拉'),take('下拉'))


def conduction(devices):
    """只接受从同一端流到另一端的无环二端网络，所有管子都要出现在某条路径中。"""
    edges=defaultdict(list)
    for i,t in enumerate(devices):
        edges[t['top']].append((i,t['bottom'],t['gate']))
    starts=set(edges)
    ends={t['bottom'] for t in devices}
    if len(starts-ends)!=1 or len(ends-starts)!=1:
        raise ValueError('网络存在开路或额外端口')
    src,=(starts-ends)
    dst,=(ends-starts)
    paths=[]
    visited=set()

    def walk(node,nodes,terms):
        if node in nodes or len(paths)>32:
            raise ValueError('网络有环路或路径过多')
        if node==dst:
            paths.append('&'.join(terms))
            return
        for i,v,k in edges[node]:
            visited.add(i)
            if devices[i]['type']=='PMOS':
                k=k[1:] if k.startswith('!') else '!'+k
            walk(v,nodes|{node},terms+[k])

    walk(src,set(),[])
    if len(visited)!=len(devices):
        raise ValueError('电路中有孤立器件')
    return src,dst,'+'.join(sorted(set(paths))),starts|ends


def extract(gray,level):
    ink=gray<level
    text=gray<160
    strong=gray<130
    candidates=list(gates(strokes(ink.T)))
    if not 2<=len(candidates)<=16 or len(candidates)%2:
        return
    # 在每个管子的沟道中心切开图形。外部导线的像素连通性决定端子属于哪个网络。
    wires=ink.copy()
    chips=[]
    for g,y,d,direction in candidates:
        if direction!=-1 or d<32 or min(g,ink.shape[1]-g)<.66*d or min(y,ink.shape[0]-y)<.55*d:
            return
        def band(x0,x1,y0,y1):
            return ink[round(y+y0*d):round(y+y1*d),round(g+x0*d):round(g+x1*d)]
        if not band(-.48,-.19,-.045,.045).any(0).all():
            return
        # 圆泡应在栅极左侧、同时跨过输入线的上方与下方。
        bubble=[band(-.14,-.035,a,b).any() for a,b in ((-.125,-.042),(.042,.125))]
        if bubble[0]!=bubble[1]:
            return
        kind='PMOS' if bubble[0] else 'NMOS'
        name=(label(text,g,y,d,(-.72,-.51,-.20,-.055)) or label(text,g,y,d,(-.78,-.55,-.21,-.075))
              or label(strong,g,y,d,(-.72,-.51,-.20,-.055)))
        if not name:
            return
        # 搜索沟道两端引出的短水平线，不能只按器件的行列位置推测接线。
        pins=[]
        for sign in (-1,1):
            a,b=sorted((sign*.18,sign*.43))
            tap=band(.30,.49,a,b)
            rows=np.flatnonzero(tap.mean(1)>.9)
            if len(rows)==0 or rows[-1]-rows[0]>.095*d:
                return
            pins.append((round(g+.39*d),round(y+a*d)+int(np.median(rows))))
        wires[round(y-.14*d):round(y+.14*d),round(g+.095*d):round(g+.3*d)]=False
        chips.append(dict(type=kind,gate=name,pins=pins,center=[g,round(y)],length=d))
    _,components,stats,_=cv2.connectedComponentsWithStats(wires.astype('uint8'),connectivity=8)
    for t in chips:
        top,bottom=[int(components[y,x]) for x,y in t['pins']]
        if not top or not bottom or top==bottom:
            return
        t.update(top=top,bottom=bottom)
    p=[t for t in chips if t['type']=='PMOS']
    n=[t for t in chips if t['type']=='NMOS']
    if not p or Counter(t['gate'] for t in p)!=Counter(t['gate'] for t in n):
        return
    if max(t['center'][1] for t in p)>=min(t['center'][1] for t in n):
        return
    vdd,a,up,high=conduction(p)
    b,gnd,down,low=conduction(n)
    if a!=b or high&low!={a}:
        return
    # 输出导线必须从共同节点向器件外伸出。
    if stats[a,cv2.CC_STAT_WIDTH]<.85*np.median([t['length'] for t in chips]):
        return
    doc=static_record(up,down)
    nets={vdd:'VDD',gnd:'GND',a:'Out'}
    for t in chips:
        for terminal in ('top','bottom'):
            node=t[terminal]
            t[terminal]=nets.setdefault(node,'N'+str(len(nets)-2))
    y0=min(t['center'][1]-.62*t['length'] for t in chips)
    y1=max(t['center'][1]+.62*t['length'] for t in chips)
    doc.update(devices=chips,nets=list(nets.values()),bounds=[0,max(0,int(y0)),gray.shape[1],int(y1)])
    return doc


def read_static(gray):
    for level in (215,241):
        try:
            result=extract(gray,level)
            if result:return result
        except (ValueError,IndexError):
            continue
