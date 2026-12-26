"""从原图的形状、引脚和导线提取可核对的事实。不会按题号、文件名或例题匹配。"""
import re
from itertools import combinations

import cv2
import numpy as np

from cmos_image import read_gray
from solvers import truth


def runs(mask):
    p = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(np.int8)))
    return [(int(a), int(b)) for a,b in p.reshape(-1,2)]


def centre(c):
    l,t,r,b = c['box']
    return (l+r)//2, (t+b)//2


def region(im, x0, y0, x1, y1):
    return im[max(0,round(y0)):max(0,round(y1)), max(0,round(x0)):max(0,round(x1))]


def horiz(im, x0, x1, y, margin=2):
    strip = region(im, x0, y-margin, x1, y+margin+1)
    return bool(strip.size and np.mean(strip.any(axis=0)) > .91)


def record(kind, text, **other):
    return dict(kind=kind, text=text, **other)


def mux_record(p):
    sel = p['en0'].lstrip('!')
    on = int(p['en0']==sel)
    if p['en1'] != ('!' if on else '')+sel:
        raise ValueError('两路选择端必须互补。')
    exp = '({en0})&!({upper})+({en1})&!({lower})'.format(**p)
    # 两个独立的静态级，按开关的两个状态构造选通结果。
    hi, lo = (p['upper'],p['lower']) if on else (p['lower'],p['upper'])
    equivalent = f'!(({sel})&({hi})+!({sel})&({lo}))'
    checked = truth(exp,equivalent)
    if not checked.startswith('两式在所有输入上等价'):
        raise ValueError('两路选择关系不一致。')
    text = ('双传输门选择器。两路静态门分别在下拉导通时输出 0，传输门不反相。\n'
            '上路下拉 = {upper}\n下路下拉 = {lower}\n上路使能 = {en0}\n下路使能 = {en1}').format(**p)
    explain = (f'上路静态门输出 !({p["upper"]})，下路静态门输出 !({p["lower"]})。\n'
               f'{sel}=0 时选{"下" if on else "上"}路，输出 !({lo})。'
               f'{sel}=1 时选{"上" if on else "下"}路，输出 !({hi})。')
    return record('mux',text, topology=p, expression=exp, explanation=explain,
                  nets=[dict(node='X',function='!('+p['upper']+')'),dict(node='Y',function='!('+p['lower']+')'),
                        dict(node='Out',select=sel,low='Y' if on else 'X',high='X' if on else 'Y')],
                  verified_rows=len(checked.splitlines()[2:]))


def parse_mux(text):
    """输入框中的表达式是唯一依据，用户改动控制极性后重新验证。"""
    params = {'rhs':''}
    for name, label in [('upper','上路下拉'),('lower','下路下拉'),('en0','上路使能'),('en1','下路使能')]:
        m = re.findall(r'(?m)^\s*'+label+r'\s*[=＝:：]\s*(.+?)\s*$', text)
        if not m:
            return None
        if len(m)>1:
            raise ValueError('重复的'+label+'，请只保留一个表达式。')
        val = re.sub(r'\s+', '', m[0].upper()).translate(str.maketrans('·×*∧∨~¬＋｜', '&&&&+!!++'))
        val = re.sub(r'(?<=[A-Z)])(?=[A-Z!(])','&',val)
        if not re.fullmatch(r'!?[A-Z]' if name.startswith('en') else r'[!A-Z&+()]{1,40}',val):
            raise ValueError(label+'表达式有误，请使用单字母、!、&、+ 和括号。')
        params[name]=val
    return mux_record(params)


def selector_record(select, low, high):
    """从传输门的两个数据输入构造选择关系。数据可能直接来自端口，也可能先过逻辑门。"""
    if not re.fullmatch(r'[A-Z]',select) or not all(
            re.fullmatch(r'[A-Z!&+()01]{1,64}',v) for v in (low,high)):
        raise ValueError('选择信号请用单字母，数据输入请用逻辑表达式。')
    p = dict(select=select,low=low,high=high)
    expr = f'!{select}&({low})+{select}&({high})'
    # 以两输入选择器的积之和和等价的和之积交叉核对。
    checked = truth(expr,f'({select}+({low}))&(!{select}+({high}))')
    if not checked.startswith('两式在所有输入上等价'):
        raise ValueError('选择条件不确定，请核对控制端和输入。')
    text = f'传输门数据选择器。\n选择端 = {select}\n低时传入 = {low}\n高时传入 = {high}'
    return record('selector',text,topology=p,expression=expr,
                  explanation=f'{select}=0 时传入 {low}，{select}=1 时传入 {high}。传输门本身不反相。',
                  verified_rows=len(checked.splitlines()[2:]))


def parse_selector(text):
    fields = []
    for name in ('选择端','低时传入','高时传入'):
        values = re.findall(r'(?m)^[ \t]*'+name+r'[ \t]*[:=：＝][ \t]*([^\n]+)$',text)
        if len(values)!=1:
            raise ValueError('请保留一行「'+name+'」。')
        val = re.sub(r'\s+','',values[0].upper()).translate(str.maketrans('·×*∧∨~¬＋｜','&&&&+!!++'))
        fields.append(re.sub(r'(?<=[A-Z01)])(?=[A-Z01!(])','&',val))
    return selector_record(*fields)


def domino_record(evaluate):
    """仅限预充高、NMOS 求值、末端有一级反相器的多米诺门。"""
    if not re.fullmatch('[A-Z!()+&]{1,110}',evaluate):
        raise ValueError('请用单字母、!、&、+ 和括号写下拉导通条件。')
    truth_table = truth(evaluate,'')
    return record('domino','求值阶段的下拉导通条件 = '+evaluate,
                  topology={'evaluate':evaluate},evaluation=evaluate,expression=evaluate,
                  explanation='预充时动态节点为高，反相器输出为低。求值时，若下拉导通，动态节点放电，反相器输出为高。'
                              '输入在求值期间稳定且预充充分时，输出等于下拉导通条件。',
                  verified_rows=len(truth_table.splitlines()[2:]))


def parse_domino(text):
    conditions=re.findall(r'(?m)^[ \t]*求值阶段的下拉导通条件[ \t]*[:=：＝][ \t]*([^\n]+)$',text)
    if len(conditions)!=1:
        raise ValueError('请只保留一个求值阶段的下拉导通条件。')
    value=re.sub(r'\s+','',conditions[0].upper()).translate(str.maketrans('·×*∧∨~¬＋｜','&&&&+!!++'))
    return domino_record(re.sub(r'(?<=[A-Z)])(?=[A-Z!(])','&',value))


def paths(ink):
    """利用逻辑门内部闭合轮廓、输出泡和输入引线区分 INV、NAND 与 NOR。"""
    h,w = ink.shape
    contours, tree = cv2.findContours(ink.astype('uint8'),cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    if tree is None or len(contours)>18000:
        return
    loops = [(cv2.boundingRect(c), c) for i,c in enumerate(contours) if tree[0,i,3]>=0]
    bubbles = [(l+a/2,t+b/2,a,b) for (l,t,a,b),c in loops
               if 3<=a<=min(65,w*.09) and .66<a/b<1.5 and cv2.contourArea(c)>.35*a*b]
    if not bubbles or len(bubbles)>2000:
        return
    found = []
    for (x,y,a,b),ct in loops:
        if not (.68<a/b<1.8 and b>=max(19,min(h,w)*.032)):
            continue
        fill = cv2.contourArea(ct)/a/b
        approx = cv2.approxPolyDP(ct,.025*cv2.arcLength(ct,True),True)
        cy = y+b//2
        if .39<fill<.59 and len(approx)==3:
            triangle = sorted(approx[:,0].tolist())
            if triangle[1][0]-x>.18*a or abs(triangle[2][1]-cy)>.14*b:
                continue
            family = 'INV'
        elif .63<fill<.825 and 4<=len(approx)<=10:
            family = 'NOR'
        elif .835<fill<.97 and 4<=len(approx)<=10:
            family = 'NAND'
        else:
            continue
        bub = [(u,v,d) for u,v,d,e in bubbles if .035*b<=d<=.32*b and
               x+a-.03*b<=u<=x+a+.25*b and abs(v-cy)<.09*b]
        if not bub:
            continue
        ox,oy,d = min(bub,key=lambda z:abs(z[1]-cy))
        if not horiz(ink,ox+.14*b,ox+.31*b,oy,max(1,b*.05)):
            continue
        strip = region(ink, x-.24*b,y,x-.065*b,y+b)
        if not strip.size:
            continue
        inputs = [int(y+(l+r-1)/2) for l,r in runs(strip.mean(1)>.73) if r-l<.18*b]
        n = len(inputs)
        if not (1<=n<=6 and (family=='INV')==(n==1)):
            continue
        if len(found)>60:
            return
        found.append(dict(type=family+('' if n==1 else str(n)),box=[x,y,x+a,y+b],
                          pins=inputs,out=[int(ox+d/2),round(oy)],height=b))
    if len(found)<2:
        return
    found.sort(key=lambda z:z['box'][0])
    edges = [[] for _ in found]
    for i,item in enumerate(found):
        x0,y0=item['out']
        b=item['height']
        for j,nxt in enumerate(found[i+1:],i+1):
            x1 = nxt['box'][0]
            if x1-x0<.15*b or x1-x0>5*b:
                continue
            for y1 in nxt['pins']:
                if abs(y1-y0)<.09*b and horiz(ink,x0,x1-.05*b,y0,max(2,b*.06)):
                    edges[i].append(j)
                    break
                if abs(y1-y0)<.25*b:
                    continue
                area = region(ink,x0+2,min(y0,y1),x1-2,max(y0,y1))
                if not area.size:
                    continue
                for offset in np.flatnonzero(area.mean(axis=0)>.92):
                    joint = int(x0+2+offset)
                    if horiz(ink,x0,joint,y0) and horiz(ink,joint,x1-.04*b,y1):
                        edges[i].append(j)
                        break
                if j in edges[i]:
                    break
    # 只接受从最左端到最右端有唯一连通路径的电路。不能按横坐标补断线。
    ends = [i for i,d in enumerate(found) if d['out'][0]>=max(x['out'][0] for x in found)-.25*d['height']]
    if len(ends)!=1:
        return
    route=[ends[0]]
    while True:
        previous=[i for i,items in enumerate(edges) if route[0] in items]
        if not previous:
            break
        if len(previous)>1:
            return
        route.insert(0,previous[0])
    if len(route)<2 or route[0]!=0 or {0,*[j for edge in edges for j in edge]}!=set(range(len(found))):
        return
    if any(edges[i] for i in range(len(found)) if i not in route):
        return
    labels=[found[i]['type'] for i in route]
    branches=[max(1,len(edges[i])) for i in route]
    net=[dict(node=f'G{i+1}',to=[f'G{j+1}' for j in edge]) for i,edge in enumerate(edges)]
    bounds=[0,max(0,min(t['box'][1] for t in found)-4),w,h]
    if all(x=='INV' for x in labels) and max(branches)==1:
        text=f'反相器链，级数={len(route)}。主路径为 '+' → '.join(labels)+'。'
        kind='chain'
    else:
        text='逻辑努力主路径 path=['+','.join(labels)+']'
        kind='effort'
        matched=all(len({found[j]['type'] for j in e})<=1 and
                    (not e or max(found[j]['height'] for j in e)<=1.16*min(found[j]['height'] for j in e)) for e in edges)
        if not matched:
            return record('partial',text,devices=found,nets=net,review=['旁支与主支门型或尺寸不同，需核对实际输入电容比。'])
        if max(branches)>1:
            text+='\n假定同一节点所接的同型、同尺寸门输入电容相等，末端无额外分支。'
        text+='\n分支比 b=['+','.join(map(str,branches))+']'
    return record(kind,text,devices=found,nets=net,main=[i+1 for i in route],path=labels,
                  branches=branches,bounds=bounds)


def timing(ink, lines):
    groups=[]
    for cell in lines:
        src=cell['text'].lower().replace(' ','').replace('＝','=')
        pairs=re.findall(r't?(max|min)[=：:](\d+(?:\.\d+)?)(ps|ns|μs|us)',src)
        if len(pairs)==2 and {k for k,v,u in pairs}=={'max','min'}:
            groups.append((*centre(cell),{k:v+u for k,v,u in pairs},cell['box']))
    if len(groups)!=2:
        return
    groups.sort()
    (x,y,left,bb),(x2,y2,right,bb2)=groups
    regs=sorted(centre(c) for c in lines if re.fullmatch(r'(?:reg|ff|寄存器)\s*[0-9lI]+',c['text'],re.I))
    if len(regs)!=2 or not regs[0][0]<x<regs[1][0]<x2:
        return
    gap=regs[1][0]-regs[0][0]
    if max(abs(v-y) for _,v in regs+[(x2,y2)])>.20*gap:
        return
    yy=(regs[0][1]+regs[1][1])//2
    xx=regs[0][0]
    # 检查两条寄存器路径上方的反馈折线，不由延时文字臆测反馈方向。
    top=max(0,round(yy-.8*gap))
    roi=ink[top:round(yy-.12*gap),xx:x2]
    valid=False
    if roi.size:
        for iy in np.flatnonzero(roi.mean(1)>.96):
            yp=int(iy+top)
            def vertical(a,b):
                strip=ink[yp:yy,max(0,a):b]
                return bool(strip.size and strip.mean(0).max()>.89)
            if vertical(int(xx-gap*.7),xx) and vertical(x2, int(x2+gap*.7)):
                valid=True
                break
    if not valid:
        return record('partial','识别到两个寄存器和两组延时，未确认反馈线。',review=['需确认各组最大、最小延时属于哪条路径。'])
    text=(f'正向 Reg1 → 组合逻辑 → Reg2，fmax={left["max"]}，fmin={left["min"]}。\n'
          f'反馈 Reg2 → 组合逻辑 → Reg1，rmax={right["max"]}，rmin={right["min"]}。')
    return record('timing',text,nets=[dict(source='Reg1',target='Reg2',**left),dict(source='Reg2',target='Reg1',**right)],
                  bounds=[0,yp,ink.shape[1],ink.shape[0]])


def latch(gray, lines):
    from cmos_image import gates, strokes
    clocks=sorted([c for c in lines if c['text'].upper()=='CLK'],key=lambda c:centre(c)[0])
    if len(clocks)!=2:
        return
    ink=gray<227
    rows=strokes(ink)
    cols=strokes(ink.T)
    switches=list(gates(rows))
    tags=[]
    for c in clocks:
        x,y=centre(c)
        l,t,r,b=c['box']
        scale=r-l
        gates_near=[g for g in switches if g[3]<0 and abs(g[1]-x)<scale*.25 and 0<g[0]-y<scale*1.6]
        if len(gates_near)!=1:
            return
        gate,mid,d,_=gates_near[0]
        # 反相线必须足够深、靠近 CLK 顶部且与字母分离。左右灰色边框不当成反相线。
        bars=[yy for yy,a,z in rows if .66*scale<z-a<1.65*scale
              and abs((a+z)/2-x)<.2*scale and t-.48*scale<yy<t+.08*scale]
        dark=[yy for yy in bars if np.median(gray[yy,l+2:r-2])<155]
        if bars and not dark and any(np.median(gray[yy,l+2:r-2])<175 for yy in bars):
            return
        vertical=[u for u,a,z in cols if x+.45*d<u<x+4.1*d and .22*d<a-gate<.9*d and z-a>2*d]
        if len(vertical)<2:
            return
        tags.append('!CLK' if dark else 'CLK')
    if len(set(tags))!=2:
        return record('partial','识别到两级时钟控制的反馈回路。',review=['两处 CLK 未能确认互补关系，请核对反相横线和传输管类型。'])
    text='两级锁存器串联，每级都有反馈线。前级传输管栅极='+tags[0]+'，后级传输管栅极='+tags[1]+'。'
    return record('latch',text,clocks=tags,bounds=[0,min(c['box'][1] for c in clocks)-5,gray.shape[1],gray.shape[0]])


def passive(ink, lines):
    """串联电阻锯齿、输出节点、平行电容极板和地线必须同时存在。"""
    from cmos_image import strokes
    rows=strokes(ink)
    cols=strokes(ink.T)
    for a,l,r in rows:
        d=r-l
        if d<16:
            continue
        for b,m,n in rows:
            if not .095*d<b-a<.35*d or abs(l-m)+abs(r-n)>.13*d:
                continue
            x=(l+r)//2
            top=[v for u,v,w in cols if abs(u-x)<.08*d and abs(w-a)<.13*d and a-v>.68*d]
            end=[w for u,v,w in cols if abs(u-x)<.08*d and abs(v-b)<.13*d and w-b>.65*d]
            if not top or not end or not any(abs(y-end[0])<d*.13 and z<x-d*.3<k and k-z>.86*d for y,z,k in rows):
                continue
            y=top[0]
            if not horiz(ink,x,x+.52*d,y+.09*d,.14*d):
                continue
            # 验证锯齿在中线之上与之下交替出现。只有电容符号不构成 RC 证据。
            patch=region(ink,x-2.35*d,y-.23*d,x-.3*d,y+.42*d)
            if not patch.size or patch.any(0).mean()<.93:
                continue
            centers=(np.argmax(patch,axis=0)+len(patch)-1-np.argmax(patch[::-1],axis=0))/2
            low,high=np.percentile(centers[patch.any(0)],[5,95])
            if high-low < .12*d:
                continue
            # 波峰、波谷的判据跟随实际电阻符号的位置和振幅。
            signs=np.where(centers<low+.21*(high-low),-1,np.where(centers>high-.21*(high-low),1,0))
            peaks=signs[(signs!=0)&patch.any(0)]
            # 先删掉过零的过渡区，再数真正交替的波峰和波谷。两个实心接点不能当成电阻。
            if not 4<=np.count_nonzero(np.diff(peaks))<=14 or len(peaks)>.81*len(signs):
                continue
            tags=[c for c in lines if centre(c)[1]>y-1.2*d and '=' in c['text']]
            text='一阶 RC 低通网络。输入经串联电阻 R 到达输出节点，电容 C 从输出节点接地。'
            if tags:
                text+='\n'+'，'.join(c['text'] for c in tags)
            return record('rc',text,nets=[['Vin','R','Vout'],['Vout','C','GND']],
                          bounds=[0,int(y-1.2*d),ink.shape[1],ink.shape[0]])


def annotated(ink, lines):
    from cmos_image import strokes
    rows=strokes(ink)
    cols=strokes(ink.T)
    h,w=ink.shape
    # 寄存器回授计数器。只有闭合的下方回线才报告反馈。
    counter=next((c for c in lines if c['text'].lower()=='counter'),None)
    reg=next((c for c in lines if c['text'].lower()=='reg'),None)
    if counter and reg:
        x,y=centre(counter)
        rx,ry=centre(reg)
        if rx>x and any(v>max(y,ry) and l<x<rx<r and
                all(any(abs(j-e)<6 and abs(b-v)<6 and v-a>.18*(rx-x) for j,a,b in cols)
                    for e in (l,r)) for v,l,r in rows):
            bus=[c['text'] for c in lines if re.fullmatch(r'(?:IN|OUT)\[\d+[:：]\d+\]',c['text'],re.I)]
            return record('counter','计数器输出经寄存器反馈到计数器输入。图中端口 '+'、'.join(bus),
                          bounds=[0,y-45,w,h],nets=[['Counter','Reg'],['Reg','Counter']])
    # 一左一右两组 W/L 标注，同时验证右边同栅横线和两栅间的竖线。
    dims=[c for c in lines if re.fullmatch('W/(?:2)?L',c['text'],re.I)]
    if len(dims)==3:
        dims.sort(key=lambda c:centre(c)[0])
        x,y=centre(dims[0])
        rx,ry=centre(dims[1])
        rx2,ry2=centre(dims[2])
        gap=abs(ry-ry2)
        if (gap>=16 and rx-x>gap*2 and abs(rx-rx2)<.35*gap and
            any(abs(v-min(ry,ry2))<.15*gap and rx-3*gap<l<rx-gap*.45 and r-l>.6*gap and
                any(abs(a-l)<5 and abs(v2-max(ry,ry2))<.17*gap and abs(r-b)<5 for v2,a,b in rows) and
                any(abs(j-l)<5 and start<=min(ry,ry2)+5 and end>=max(ry,ry2)-5 for j,start,end in cols)
                for v,l,r in rows)):
            right=sorted(dims[1:],key=lambda c:centre(c)[1])
            return record('series','左支路标注为 '+dims[0]['text']+'。右支路有两只共栅管，尺寸从上到下分别为 '+
                          '、'.join(c['text'] for c in right)+'。请按题干确定工作区。',bounds=[0,0,w,h])
    gnds=[centre(c) for c in lines if c['text'].upper()=='GND']
    if len(gnds)>=3:
        for (x,y),(z,v) in combinations(sorted(gnds,key=lambda t:t[1]),2):
            if abs(x-z)>.06*w or v-y<.14*h:
                continue
            wires=[l for l in rows if y-.05*h<=l[0]<=v+.05*h and l[2]<=x and l[2]-l[1]>.14*w]
            count=len({round(a, -1) for a,_,_ in wires})
            if 4<=count<=10:
                return record('bus',f'平行线共 {count} 根，两侧标为 GND，中间有 {count-2} 根信号线。',bounds=[0,y-20,w,h])


def describe(gray, lines, topology=None):
    from mos_network import read_static
    p=topology or read_gray(gray)
    if p:
        doc=mux_record(p)
        doc['bounds']=[0,0,gray.shape[1],gray.shape[0]]
        return doc
    ink=gray<242
    result=(timing(ink,lines) or latch(gray,lines) or read_static(gray) or paths(ink)
            or annotated(ink,lines) or passive(ink,lines))
    if result:
        return result
    from cmos_image import gates,strokes
    words=' '.join(c['text'] for c in lines)
    # 对未覆盖的图只列局部证据，明确不能推出逻辑式。
    trans=[(x,y,r,s) for x,y,r,s in gates(strokes(ink.T)) if r>=30]
    labels=[c for c in lines if re.fullmatch(r'!?[A-Z]|CLK|GND|VDD|VSS|In|Out|Vin|Vout|Reg\d*',c['text'],re.I)]
    if (len(trans)>=2 or len(labels)>=3 or
        re.search(r'如[下]?图|图示|图所示|下图|图中|电路图|波形图|写出.{0,12}电路的逻辑',words)):
        facts=[]
        if trans:
            facts.append(f'检测到 {len(trans)} 组疑似竖向 MOS 栅极。')
        if labels:
            facts.append('标注（从上往下） '+'、'.join(c['text'] for c in labels[:30]))
        return record('partial','\n'.join(facts),review=['连线或控制极性未能完整确认，请核对图中各支路，暂不推断输出。'])
    return record('text','')
