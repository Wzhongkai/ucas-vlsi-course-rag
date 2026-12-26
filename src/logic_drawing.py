"""从截图直接读取向右的 ANSI 逻辑门和引脚。未知端口保留，交叉或反馈不猜组合函数。"""
from collections import defaultdict
import re

import cv2
import numpy as np


def _runs(mask):
    boundaries = np.flatnonzero(np.diff(mask.astype(np.int8),prepend=0,append=0))
    return [(int(a),int(b)) for a,b in zip(boundaries[::2],boundaries[1::2])]


def _family(c,x,y,w,h):
    """内轮廓三个高度的左右边界区分直边、凹边和尖角，排除矩形方框。"""
    if h<20 or not .58<w/h<2.45 or not .34<cv2.contourArea(c)/(w*h)<.951:
        return
    approx = cv2.approxPolyDP(c,.025*cv2.arcLength(c,True),True)
    if len(approx)>12:
        return
    a = np.zeros((h,w),np.uint8)
    cv2.drawContours(a,[c],-1,1,-1,offset=(-x,-y))
    profile = a[np.rint(np.array([.12,.5,.88])*(h-1)).astype(int)]
    left = profile.argmax(axis=1)/w
    right = 1-profile[:,::-1].argmax(axis=1)/w
    if right[1]<.90 or abs(right[0]-right[2])>.14 or max(left)>.32:
        return
    side = (right[0]+right[2])/2
    inset = left[1]-(left[0]+left[2])/2
    if side<.46 and max(left)<.075 and len(approx)<=4:
        return 'BUF'
    if side>.71 and side<.956 and max(left)<.061 and inset<.033:
        return 'AND'
    if .48<side<.86 and inset>.033 and max(left[0],left[2])<.145:
        return 'OR'


def _find(mask):
    h,w = mask.shape
    contours,tree = cv2.findContours(mask,cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    if tree is None or len(contours)>14000:
        return []
    holes = [(cv2.boundingRect(c),c) for i,c in enumerate(contours) if tree[0,i,3]>=0]
    bubbles = [(x+a/2,y+b/2,a,b) for (x,y,a,b),c in holes
               if 3<=a<=60 and .7<a/b<1.39 and cv2.contourArea(c)>.39*a*b
               and cv2.contourArea(c)*12.56>.63*cv2.arcLength(c,True)**2]
    if len(bubbles)>1500:
        return []
    found = []
    for (x,y,a,b),contour in holes:
        if b<max(20,.017*min(h,w)) or x<.32*b or x+a+.21*b>=w:
            continue
        typ = _family(contour,x,y,a,b)
        if not typ:
            continue
        r = x+a
        cy = y+b//2
        tips = [(u,v,d) for u,v,d,f in bubbles if .047*b<d<.43*b and
                r-.025*b<=u<=r+.37*b and abs(v-cy)<.13*b]
        if len(tips)>1:
            continue
        inv = bool(tips)
        if inv:
            u,v,d = tips[0]
            ox,oy = round(u+.5*d),round(v)
        else:
            ox,oy = r,cy
        # 输出必须确有一段水平引线，不能把弧形文字、实心圆或未闭合的圆当作门。
        reach = max(6,round(b*.20))
        if ox+reach>=w:
            continue
        strip = mask[oy-round(.10*b):oy+round(.10*b)+1,ox+2:ox+reach+1]
        if not strip.size or strip.any(0).mean()<.96 or strip.mean()>.76:
            continue
        oy += int(np.median(np.flatnonzero(strip.mean(1)>=.6))) - round(.10*b) if (strip.mean(1)>=.6).any() else 0
        # 端口行必须穿过栅形符号的左侧短带。单输入的反相器或缓冲器不允许偏心。
        left_bubbles = [(u,v,d) for u,v,d,f in bubbles if .091*b<=d<=.425*b and
                        x-.4*b<u<x+.06*b and y<v<y+b]
        extra = False
        if typ=='OR' and not left_bubbles:
            # 异或门凹边左侧还有一条连续弧线，须覆盖大部分门高且与凹边分离。
            band = mask[y:y+b, max(0,x-round(.37*b)):x-max(1,round(.035*b))]
            if band.size:
                # 正中向右凸出的孤立弧。相邻的垂直分支或交叉导线不形成异或符号。
                ys = np.flatnonzero(band.any(1) & (band.mean(1)<.61))
                if len(ys)>.64*b:
                    u = np.argmax(band[ys],axis=1)
                    top,mid,bot = (u[(ys>=lo*b)&(ys<hi*b)] for lo,hi in ((0,.24),(.38,.62),(.76,1)))
                    if min(map(len,(top,mid,bot)))>0:
                        extra = np.median(mid)-max(np.median(top),np.median(bot))>.042*b
        gap = .42 if left_bubbles or extra else .095
        l = max(0,x-round((gap+.18)*b))
        u = x-max(2,round(gap*b))
        patch = mask[y:y+b,l:u]
        if patch.shape[1]<3:
            continue
        ports = []
        for lo,hi in _runs(patch.mean(1)>.81):
            mid = y+(lo+hi-1)//2
            if hi-lo>.19*b or lo<.02*b or hi>.98*b:
                continue
            inverted = any(abs(v-mid)<max(3,.085*b) for _,v,_ in left_bubbles)
            if not mask[max(y,mid-2):mid+3,u:x+(round(.08*b) if typ=='OR' else 0)].any(0).mean()>.68 and not inverted:
                continue
            ports.append(((l+u)//2,mid,inverted))
        if not 1<=len(ports)<=8 or (typ=='BUF')!=(len(ports)==1):
            continue
        if typ=='BUF' and abs(ports[0][1]-cy)>.13*b:
            continue
        if len(left_bubbles)!=sum(int(z[2]) for z in ports):
            continue
        if extra:
            typ = 'XOR'
        if inv:
            typ = {'BUF':'INV','AND':'NAND','OR':'NOR','XOR':'XNOR'}[typ]
        found.append(dict(type=typ,box=[x,y,r,y+b],output=[ox+reach-1,oy],
                          pins=ports,erase=[u,y-round(.08*b),ox+max(2,round(.08*b)),y+b+round(.08*b)]))
        if len(found)>60:
            return []
    return sorted(found,key=lambda g:(g['box'][0]//8,g['box'][1]))

def _components(mask,gates):
    data = mask.copy()
    for g in gates:
        x,y,r,b = g['erase']
        data[max(0,y):b,max(0,x):r] = 0
    _,groups,stats,_ = cv2.connectedComponentsWithStats(data,connectivity=8)
    def node(x,y):
        strip = groups[max(0,y-2):y+3,max(0,x-1):x+2]
        ns = np.unique(strip[strip>0])
        return int(ns[0]) if len(ns)==1 else 0
    drivers = defaultdict(list)
    loads = defaultdict(list)
    for i,g in enumerate(gates):
        out = node(*g['output'])
        if out:
            drivers[out].append(i)
        for j,(x,y,_) in enumerate(g['pins']):
            net = node(x,y)
            if net:
                loads[net].append((i,j))
    return data,groups,stats,drivers,loads


def _letter(lines,mask,groups,stats,net,scale):
    """只接受确实位于输入线左端的独立标注，不把中间节点的连线名当外部输入。"""
    x,y,w,h,_ = map(int,stats[net])
    start = groups[y:y+h,x:x+max(1,min(w,3))]
    rows = np.flatnonzero((start==net).any(1))
    if not len(rows) or rows[-1]-rows[0]>.52*scale:
        return
    y += int(np.median(rows))
    options = set()
    for line in lines:
        tx,ty,r,b = line['box']
        name = line['text'].strip()
        if (re.fullmatch('[A-Z]',name) and line.get('confidence',0)>=.82 and
            -.30*scale<x-r<.67*scale and abs((ty+b)/2-y)<.44*scale):
            options.add(name)
    # RapidOCR 会漏掉单字母。按连通域单独核对未与线相接的字符。
    from cmos_image import read_char
    for k in np.flatnonzero((stats[:,0]+stats[:,2]<=x+1)&(stats[:,0]+stats[:,2]>x-.62*scale)):
        l,t,w,h,count = map(int,stats[k])
        if k==0 or k==net or not (.17*scale<h<.79*scale and .18*h<=w<1.48*h) or count<11:
            continue
        if abs(t+h*.5-y)>.38*scale:
            continue
        # 独立上横线表示可能为反相输入，先交给用户核对。
        over = mask[max(0,t-round(.45*h)):max(0,t-1),l:l+w]
        if over.size and (over.mean(1)>.69).any():
            return
        char = read_char(groups[t:t+h,l:l+w]==k)
        if char:
            options.add(char)
    return next(iter(options)) if len(options)==1 else None


def _formula(gates,inputs):
    """仅输出无环、单输出、没有孤立门且全部主输入可读的组合函数。"""
    used = {v for pins in inputs for v in pins if isinstance(v,int)}
    terminals = set(range(len(gates)))-used
    if len(terminals)!=1:
        return
    seen,done = set(),{}
    def build(i):
        if i in done:
            return done[i]
        if i in seen:
            raise ValueError('反馈回路')
        seen.add(i)
        gate = gates[i]
        op = gate['type']
        terms = []
        for v,(_,_,inv) in zip(inputs[i],gate['pins']):
            term = build(v) if isinstance(v,int) else v
            if not term or term.startswith('?'):
                raise ValueError('未知输入')
            terms.append('!('+term+')' if inv else term)
        sep = {'AND':'&','NAND':'&','OR':'+','NOR':'+','XOR':'^','XNOR':'^'}.get(op,'')
        result = sep.join(terms)
        if op in ('INV','NAND','NOR','XNOR'):
            result = '!('+result+')'
        elif op!='BUF':
            result = '('+result+')'
        if len(result)>180:
            raise ValueError('函数过长')
        done[i] = result
        return result
    from solvers import truth
    try:
        expr = build(next(iter(terminals)))
        if len(seen)!=len(gates):
            return
        rows = truth(expr,'').splitlines()[2:]
        if rows:
            return expr,len(rows)
    except (ValueError,RecursionError):
        return


def gate_graph(mask,lines,*,offset=(0,0)):
    """返回候选门和能由引脚连通性支持的边。十字交叉未确认、双驱动或断线均不出式。"""
    gates = _find(mask)
    if len(gates)<2:
        return
    data,groups,stats,drivers,loads = _components(mask,gates)
    scales = [g['box'][3]-g['box'][1] for g in gates]
    scale = float(np.median(scales))
    if max(scales)>2.8*min(scales):
        return
    from diagram_geometry import _nodes,_strokes
    keep = max(10,round(scale*.40))
    uncertain = {int(groups[y,x]) for x,y,typ in _nodes(_strokes(data,keep),_strokes(data.T.copy(),keep),data)
                 if typ=='cross'}
    unknown = {n for n in drivers if len(drivers[n])!=1} | uncertain
    seen = {}
    links = []
    inputs = [[None]*len(g['pins']) for g in gates]
    for k,pins in loads.items():
        if k in unknown:
            continue
        if k in drivers:
            src = drivers[k][0]
        else:
            if stats[k,cv2.CC_STAT_WIDTH]<.34*scale:
                continue
            src = _letter(lines,mask,groups,stats,k,scale)
            if not src:
                seen[k] = '?'+str(len(seen)+1)
                src = seen[k]
        for i,j in pins:
            inputs[i][j] = src
            if isinstance(src,int):
                links.append(dict(source=src+1,target=i+1,pin=j+1))
    # 无真实级间连线时仅提供几何信息，不把散落的符号当成一张组合网络。
    if not links and not (unknown & drivers.keys() & loads.keys()):
        return
    def name(val):
        if isinstance(val,int):
            return 'G'+str(val+1)
        return val or '?'
    ox,oy = offset
    public = []
    summaries = []
    for i,(g,signals) in enumerate(zip(gates,inputs)):
        pins = [('!' if p[2] else '')+name(s) for p,s in zip(g['pins'],signals)]
        public.append(dict(id='G'+str(i+1),type=g['type'],inputs=pins,
                           box=[v+(oy if j%2 else ox) for j,v in enumerate(g['box'])],
                           pins=[[x+ox,y+oy] for x,y,_ in g['pins']],
                           output=[g['output'][0]+ox,g['output'][1]+oy]))
        summaries.append(f"G{i+1} = {g['type']}("+', '.join(pins)+')')
    result = dict(gates=public,connections=links,uncertain=bool(unknown))
    text = '门级连接候选（G 为门编号，! 表示输入反相，? 表示待核对）\n'+'\n'.join(summaries[:28])
    if unknown:
        text += '\n有交叉线或多个输出共线，暂不合并这些节点。'
    elif links and not seen and sum(len(v) for v in drivers.values())==len(gates):
        possible = _formula(gates,inputs)
        if possible:
            expr,count = possible
            result.update(candidate_expression=expr,rows=count)
            text += f'\n按上述连接得到的候选函数 F = {expr}。'
    result['text'] = text
    return result


def trace_gates(gray,lines,*,offset=(0,0)):
    """不同二值化阈值应得到相同的逻辑关系，模糊的单字母不锁定为真值表。"""
    if min(gray.shape)<24:
        return
    from solvers import truth
    results = []
    for threshold in (156,130,187,207):
        graph = gate_graph((gray<threshold).astype(np.uint8),lines,offset=offset)
        if graph:
            results.append(graph)
        elif threshold==130 and not results and np.mean(gray<156)<.0005:
            return
    if not results:
        return
    def priority(d):
        missing = sum('?' in s for gate in d['gates'] for s in gate['inputs'])
        return (len(d['connections']), len(d['gates']), bool(d.get('candidate_expression')), -missing)
    best = max(results,key=priority)
    expression = best.get('candidate_expression')
    if expression:
        agreements = 0
        for g in results:
            alt = g.get('candidate_expression')
            if not alt:
                continue
            try:
                if not truth(expression,alt).startswith('两式在所有输入上等价'):
                    agreements = 0
                    break
            except ValueError:
                agreements = 0
                break
            agreements += 1
        if agreements<2:
            best['text'] = best['text'].partition('\n按上述连接')[0]
            best.pop('candidate_expression')
            best.pop('rows')
            best['uncertain'] = True
    return best
