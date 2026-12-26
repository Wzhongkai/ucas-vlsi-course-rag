"""保守识别教材里的双传输门图。以沟道长度作相对尺度，证据不全时不提供接线。"""
import base64
import re
import string
from functools import lru_cache

import numpy as np
import pymupdf as pdf
from solvers import truth

def glyph(mask):
    rows,cols=np.nonzero(mask)
    if len(rows)<6:return
    patch=mask[rows.min():rows.max()+1,cols.min():cols.max()+1]
    h,w=patch.shape
    if min(w,h)<4 or w>h*1.5:return
    grid=(np.arange(24)+.5)/24
    return patch[np.ix_((grid*h).astype(int),(grid*w).astype(int))], w/h

@lru_cache(1)
def letters():
    # 运行包内置拉丁字体组成字形表，避免依赖外部 OCR 或网络。
    atlas=[]
    with pdf.open() as doc:
        pg=doc.new_page(width=26*36,height=96)
        for k,font in enumerate(('tiro','helv','tibo')):
            for i,c in enumerate(string.ascii_uppercase):
                pg.insert_text((i*36+1,k*32+25),c,fontname=font,fontsize=28)
        for size in (14,16,18,20,22,25,28,36):
            scale=size/28
            pix=pg.get_pixmap(colorspace=pdf.csGRAY,matrix=pdf.Matrix(scale,scale))
            data=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)
            for k in range(3):
                for i,c in enumerate(string.ascii_uppercase):
                    patch=data[round(k*32*scale):round((k+1)*32*scale),round(i*36*scale):round((i+1)*36*scale)]
                    for level in (122,156,190):
                        shape=glyph(patch<level)
                        if shape:atlas.append((c,*shape))
    names,masks,ratios=zip(*atlas)
    masks=np.stack(masks)
    return np.array([ord(c)-65 for c in names]),masks,np.array(ratios),extent(masks)

def extent(masks):
    # 小字号的衬线、横笔常只有一个像素，按分区投影另行比较笔画的延伸范围。
    tiles=masks.reshape((-1,6,4,6,4))
    return tiles.any(axis=(2,4))

def read_char(mask):
    shape=glyph(mask)
    if shape is None:return
    a,ratio=shape
    names,masks,ratios,outlines=letters()
    costs=(.8*np.mean(masks!=a,axis=(1,2))+.20*np.abs(ratios-ratio)
           +.30*np.mean(outlines!=extent(a),axis=(1,2)))
    scores=np.ones(26)
    np.minimum.at(scores,names,costs)
    first,second=np.argsort(scores)[:2]
    if scores[first]<.24 and scores[second]-scores[first]>.025:
        return string.ascii_uppercase[first]

def strokes(ink):
    # 每组平行线只取一条中心线，避免扫描线宽影响栅极计数。
    rows,ends=np.nonzero(np.diff(ink.astype(np.int8),axis=1,prepend=0,append=0))
    keep=np.flatnonzero(ends[1::2]-ends[::2]>=max(14,min(ink.shape)//40))
    if len(keep)>700:return []
    lines=[]
    for i in keep:
        y,l,r=map(int,(rows[2*i],ends[2*i],ends[2*i+1]))
        if not any(0<=y-b<=(r-l)*.08 and abs(l-u)+abs(r-v)<(r-l)*.09 for b,u,v in lines[-10:]):
            lines.append((y,l,r))
    merged=[]
    for y,l,r in lines:
        for idx,(my,ml,mr) in enumerate(merged):
            ov=min(mr,r)-max(ml,l)
            if 0<abs(y-my)<=2 and 0<=ov<=10 and max(mr,r)-min(ml,l)>max(mr-ml,r-l)+10:
                merged[idx]=(my if (mr-ml)>=(r-l) else y,min(ml,l),max(mr,r))
                break
        else:
            merged.append((y,l,r))
    return merged

def gates(lines):
    # 一长一短且中心对齐的相邻线分别为沟道和栅。返回栅坐标、中心、沟道长度和栅朝向。
    for x,l,r in lines:
        d=r-l
        for g,a,b in lines:
            if .59*d<b-a<.84*d and .14*d<abs(x-g)<.28*d and abs(l+r-a-b)<.14*d:
                yield g,(l+r)/2,d,1 if g>x else -1

def label(mask,x,y,s,rect):
    l,t,r,b=rect
    block=mask[max(0,round(y+t*s)):round(y+b*s),max(0,round(x+l*s)):round(x+r*s)]
    rows=np.flatnonzero(block.any(axis=1))
    if not rows.size:return
    splits=np.flatnonzero(np.diff(rows)>1)
    if splits.size:
        # 上横线须与字母分离、细而连续，不能把字母内部的横画识别成取反。
        bar=block[rows[0]:rows[splits[0]]+1]
        if len(splits)>1 or len(bar)>.085*s or bar.sum(axis=1).max()<.105*s:return
        block=block[rows[splits[0]+1]:]
    c=read_char(block)
    if c:return ('!' if splits.size else '')+c

def detect(ink,text):
    rows=strokes(ink)
    cols=strokes(ink.T)
    if not rows or not cols:return
    flat=list(gates(rows))
    if not 4<=len(flat)<=18:return
    # 一组包含上下两只水平传输门，源漏相接，右边为共同的输出线。
    pairs=[(y,x,s,b,z) for y,x,s,side in flat if side<0 for b,z,t,d in flat
           if d>0 and abs(x-z)<s*.12 and abs(t-s)<s*.13 and 1.25*s<b-y<1.55*s
           and sum(any(abs(v-x-sign*.35*s)<.08*s and abs(l-y-.2*s)<.12*s
                       and abs(r-b+.2*s)<.12*s for v,l,r in cols) for sign in (-1,1))==2]
    if len(pairs)!=2:return
    (y,x,s,b,z),(c,u,t,f,v)=sorted(pairs)
    if abs(x-u)>.18*s or abs(t-s)>.13*s or c-b<s:return
    top=(y+b)/2
    bottom=(c+f)/2
    # 另一组远离选择器的晶体管很可能属于同页另一道题，不能把整页当成单个选择器。
    unrelated=[(a,h) for a,h,d,side in gates(cols)
               if .45*s<d<1.7*s and (h<top-4*s or h>bottom+3*s)]
    if len(unrelated)>=2:return
    if not any(x+.4*s<k<x+2*s and abs(l-top)+abs(r-bottom)<.16*s for k,l,r in cols):return
    # 确认上下靠外的两个控制端及中间的公共控制线。
    middle=[h for h,l,r in rows if abs(r-z)<.08*s and b+.26*s<h<c-.26*s and r-l>.58*s]
    if len(middle)!=1 or not any(abs(k-z)<.08*s and abs(l-b)+abs(r-c)<.26*s for k,l,r in cols):return
    outer1=label(text,x,y,s,(.07,-.76,.53,-.05))
    inner=label(text,z,middle[0],s,(-.72,-.54,-.08,-.055))
    outer2=label(text,v,f,s,(.07,.14,.54,.79))
    if not outer1 or not inner or outer1!=outer2 or (outer1!='!'+inner and inner!='!'+outer1):return
    # 上方无泡、下方有泡，检查两个外侧栅上的小圆圈，不能仅凭信号位置判断极性。
    def bubble(a,h,sign):
        patch=ink[round(h+.035*s):round(h+.15*s)] if sign>0 else ink[round(h-.15*s):round(h-.035*s)]
        return (patch[:,round(a-.10*s):round(a-.04*s)].any() and
                patch[:,round(a+.04*s):round(a+.10*s)].any())
    if bubble(x,y,-1) or not bubble(z,b,1) or bubble(u,c,-1) or not bubble(v,f,1):return
    static=[(g,h) for g,h,d,side in gates(cols) if side<0 and g<x-.6*s and abs(d-s)<s*.15]
    # 一路为两输入互补静态门，另一路为共栅反相器。验证反相器左右两个短接点。
    if len(static)!=6:return
    inv=[(a,h,k) for a,h in static for w,k in static if abs(w-a)<s*.08 and
         abs((h+k)/2-bottom)<.10*s and 1.4*s<k-h<1.8*s and
         any(abs(l-h)+abs(r-k)<.16*s and .48*s<a-j<.8*s for j,l,r in cols)
         and any(abs(l-bottom)<.09*s and abs(m-a-.60*s)<.1*s and n>u-.6*s for l,m,n in rows)]
    if len(inv)!=1:return
    a,h,k=inv[0]
    common=next(j for j,l,r in cols if abs(l-h)+abs(r-k)<.16*s and .48*s<a-j<.8*s)
    lower=label(text,common,bottom,s,(-.54,-.5,-.06,-.04))
    if not lower:return
    other=[(g,j) for g,j in static if abs(g-a)>.12*s]
    p=sorted((g,j) for g,j in other if j<top)
    n=sorted((g,j) for g,j in other if top<j<bottom)
    if len(n)!=2 or len(p)!=2:return
    def layout(pair):
        (g,j),(w,k)=pair
        if abs(g-w)<.1*s and abs(j-k)>s:return 'series'
        if abs(j-k)<.1*s and abs(g-w)>s:return 'parallel'
    if {layout(n),layout(p)}!={'series','parallel'}:return
    def names(pair):
        return [label(text,g,j,s,(-.70,-.51,-.23,-.06)) or label(text,g,j,s,(-.75,-.52,-.20,-.04)) for g,j in pair]
    upper=names(n)
    if not all(upper) or set(upper)!=set(names(p)) or len(set(upper))!=2:return
    return dict(upper=('&' if layout(n)=='series' else '+').join(upper),lower=lower,
                en0=outer1,en1=inner,rhs='')

def read_mux(image):
    # 只接受已通过 validate_images 像素和长度检查的 PNG 或 JPEG。
    try:
        pix=pdf.Pixmap(base64.b64decode(image,validate=True))
        if pix.alpha:pix=pdf.Pixmap(pix,0)
        gray=pdf.Pixmap(pdf.csGRAY,pix)
        values=np.frombuffer(gray.samples,np.uint8).reshape(gray.height,gray.width)
        return read_gray(values)
    except (ValueError,RuntimeError,IndexError,TypeError,pdf.mupdf.FzErrorBase):
        return

def read_gray(gray):
    # PDF 渲染的细连线有时是浅灰色，截图的字母则通常更深。
    # 每次仍须通过完整的连线、极性和输入标签检查。
    for wire, char in ((211,150),(240,150),(236,185),(206,177)):
        try:
            if found:=detect(gray<wire,gray<char):
                alt=detect(gray<wire,gray<(183 if char<=160 else 144))
                if alt and alt!=found:return None
                return found
        except (IndexError, ValueError, StopIteration):
            continue

def guidance(params):
    # 只陈述识别出的结构，串并联和两个选择值均从图中导出。
    if 'evaluate' in params:
        return '本图动态节点之后有一级反相器，求值期下拉导通条件为 '+params['evaluate']+'。分别讨论预充与求值阶段。'
    if 'select' in params:
        return ('以 {select} 为选择端，低电平传入 {low}，高电平传入 {high}。'
                '按选择端分情况求输出，不要给数据输入额外取反。').format(**params)
    if 'pdn' in params:
        return ('按识别或订正的连接，上拉导通条件为 '+params['pun']+'，下拉导通条件为 '+params['pdn']+
                '。请核对互补关系，输出等于下拉导通条件取反。用 LaTeX 独立列出 Out 等式。')
    label=''
    if re.fullmatch(r'[A-Z]([&+])[A-Z]',params['upper']) and re.fullmatch('[A-Z]',params['lower']):
        n,p,gate=('串联','并联','与非') if '&' in params['upper'] else ('并联','串联','或非')
        label=f'上路是{gate}门，下拉 NMOS {n}、上拉 PMOS {p}，下路是反相器。'
    control=params['en0'].lstrip('!')
    on=int(params['en0']==control)
    return (
        f'按当前接线，上路输出 !({params["upper"]})，下路输出 !({params["lower"]})。{label}'
        f'{control}={on} 只通上路，{control}={1-on} 只通下路。'
        '复算式中 ! 表示逻辑取反，& 表示与，+ 表示或。'
        '如果问输出逻辑，请先用独立公式写出完整的 Out 等式，用 LaTeX 上横线表示取反。'
        '再给出上下两路静态门的输出和两个选通状态。每个静态门各自都有上拉和下拉网络，勿将两路称为上拉和下拉。避免重复写总式或真值表。')

def format_output(answer):
    """有些小模型在加粗 Out 公式时漏掉开头的 $。只修复独占一行的数学式。"""
    return re.sub(r'(?im)^\s*\*\*\s*(Out\s*=\s*[^$*\n一-鿿]+)\$\s*\*\*[ \t]*$',
                  lambda m:'$$'+m[1].strip()+'$$',answer)

def verify_output(params,answer):
    """只核对可解析的完整 Out 式，不把模型的文字说明或未识别的图宣称为已验证。"""
    matches=re.findall(r'(?i)(?<![A-Za-z])Out\}?\s*\$?\s*=\s*\${0,2}([^\n$。；，]+)',answer)
    if not matches:return
    expr=matches[0].strip().rstrip(' .,:;')
    expr=re.sub(r'\\(?:left|right|,|;|!|quad)|\s+','',expr)
    expr=re.sub(r'\\(?:cdot|times|land)|[·×*]','&',expr)
    expr=re.sub(r'\\(?:lor|vee)','+',expr)
    expr=re.sub(r'\\(?:overline|bar|neg)|[¬~]','!',expr)
    expr=expr.replace('{','(').replace('}',')')
    if expr.endswith(')') and expr.count(')')==expr.count('(')+1:expr=expr[:-1]
    expr=re.sub(r'(?<=[A-Z01)])(?=[A-Z01!(])','&',expr)
    if not re.fullmatch(r'[A-Z!&+01()]{1,180}',expr):return
    if 'evaluate' in params:
        expected=params['evaluate']
    elif 'pdn' in params:
        expected='!('+params['pdn']+')'
    elif 'select' in params:
        expected='!{select}&({low})+{select}&({high})'.format(**params)
    else:
        expected='({en0})&!({upper})+({en1})&!({lower})'.format(**params)
    try:result=truth(expected,expr)
    except (ValueError,RecursionError,ArithmeticError):return
    rows=result.splitlines()[2:]
    if not rows:return
    wrong=sum(row.split()[-1]!=row.split()[-2] for row in rows)
    return dict(total=len(rows),different=wrong)
