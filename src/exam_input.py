"""记录题干、图注和公共材料的原文，以及每项参数在规范化片段中的来源。"""
import re, math
import symbols
from fractions import Fraction
NUM=r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?'
OPT=re.compile(r'(?:^|(?<=[\s，,；;。?？:：]))(?:[（(]([A-H])[）)]|([A-H])[.．、)）:：](?![A-Z]\b))',re.M)
def split(raw):
    marks=list(OPT.finditer(raw));keys=[m[1] or m[2] for m in marks]
    if len(keys)<2 or keys!=sorted(set(keys)):return raw,[]
    items=[dict(letter=keys[i],text=raw[m.end():marks[i+1].start() if i+1<len(keys) else None].strip(),start=m.start()) for i,m in enumerate(marks)]
    if any(not z['text'] for z in items):return raw,[]
    return raw[:marks[0].start()].strip(),items

def normalize(text,terms=None):
    s=symbols.parser_form(text)
    s=re.sub(r'\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}',r'\1/\2',s)
    for a,b in [('−','-'),('–','-'),('∙','·'),('′',"'"),('’',"'"),('→','->'),('△','δ'),('ε','eps'),('ϵ','eps'),('μ','u'),('γ','gamma'),('λ','lambda'),('ρ','rho'),('τ','tau')]:
        s=s.replace(a,b)
    s=re.sub(r'\\(?:mathrm|text|operatorname|mathbf|left|right|,|;|!|quad|displaystyle|[()[\]])','',s)
    for a,b in [('varepsilon','eps'),('epsilon','eps'),('mu','u'),('Delta','δ'),('times','x'),('cdot','·'),('to','->'),('Omega','Ω'),('alpha','α')]:
        s=s.replace('\\'+a,b)
    s=re.sub(r'[{}_$\\\x60]','',s.replace('**',''))
    s=re.sub(r'(?<![A-Za-z])L\s*D\s*(?==)','漏扩散长度',s)
    s=s.lower().replace('ω','Ω')
    for k,v in (terms or {}).items():s=s.replace(k,v)
    s=re.sub(r'(?<=\d)\s*(?:[x×*·])\s*10\s*\^?\s*([+-]?\d+)',r'e\1',s)
    s=re.sub(r'(?<![\d.])10\s*\^\s*([+-]?\d+)',r'1e\1',s)
    s=re.sub(r'(?<=\d)\s*(纳秒|皮秒|微米|纳米|伏特|毫伏|千欧|欧姆|飞法|皮法|兆赫)',lambda m:dict(zip('纳秒 皮秒 微米 纳米 伏特 毫伏 千欧 欧姆 飞法 皮法 兆赫'.split(),'ns ps um nm v mv kΩ Ω ff pf mhz'.split()))[m[1]],s)
    s=s.replace('^','').replace('原子','').replace('v·s','vs').replace('Ω·m','Ωm').replace('Ω.m','Ωm').replace('v-1','/v').replace('cm-3','/cm3')
    s=re.sub(r'(?<=[0-9 ])m-3(?!\d)','/m3',s)
    s=re.sub(r'(?<=[a-z])\s*(?=[=,/+])|(?<=[=/,])\s+','',s)
    s=re.sub(r'(na\+?|nd|nasw)\s*(?:=|为)\s*10(1[0-9]|2[01])(?=\s*(?:/cm3|[,;。]|$))',r'\1=1e\2',s)
    return s.strip()

GROUPS=[
 {'ps':1,'ns':1e3,'us':1e6,'ms':1e9,'s':1e12},
 {'nm':1,'um':1e3,'mm':1e6,'cm':1e7,'m':1e9},
 {'v':1,'mv':.001,'uv':1e-6},{'ff':1,'pf':1e3,'nf':1e6,'uf':1e9,'f':1e15},
 {'Ω':1,'kΩ':1e3,'megaΩ':1e6,'mΩ':.001,'ohm':1,'kohm':1e3},{'hz':1,'khz':1e3,'mhz':1e6,'ghz':1e9},
 {'uw':1,'mw':1e3,'w':1e6,'nw':.001},{'ua':1,'ma':1e3,'a':1e6},
 {'ua/v2':1,'ma/v2':1e3,'a/v2':1e6},
 {'ff/um':1,'pf/m':.001,'f/m':1e9},{'f/m2':1,'ff/um2':.001},
 {'cm2/vs':1,'m2/vs':1e4},{'1':1,'%':.01},{'k':1},{'c':1},
 {'/cm3':1,'/m3':1e-6},{'/v':1},{'Ωm':1},{'Ω/um':1},{'um2':1,'nm2':1e-6,'mm2':1e6,'cm2':1e8,'m2':1e12},{'v1/2':1,'√v':1}]
LOOK={x:g for g in GROUPS for x in g}
def canon(u):
    if u in ('MΩ','Mohm'):return 'megaΩ'
    return u.lower().replace('ω','Ω').replace('μ','u').replace('²','2').replace('⁻³','-3').replace('cm-3','/cm3').replace('1/v','/v').replace('½','1/2')
PAT='|'.join(map(re.escape,sorted(LOOK.keys()-{'1'},key=len,reverse=True)))
VALUE=re.compile('('+NUM+r')\s*('+PAT+r'|[a-zΩ]{1,8}(?:/[a-z0-9]+)?)?(?![a-z0-9Ω])')
def convert(n,u,want,implicit=True):
    w=canon(want)
    if not u:
        if implicit or w=='1':return n
        raise ValueError('缺少单位')
    if w not in LOOK or u not in LOOK[w]:raise ValueError(f'单位 {u} 与 {want} 不符')
    return n*(LOOK[w][u]/LOOK[w][w])

def prep(raw,terms,ocr='',figure='',material=''):
    stem,choices=split(raw);ocr_stem,opt=split(ocr)
    if not choices:choices=opt
    if '【题目】' in stem and '【公共材料】' in stem:
        shared,stem=stem.split('【题目】',1);material+='\n'+shared.replace('【公共材料】','')
    chunks=[dict(source=k,text=normalize(v,terms),raw=v) for k,v in [('公共材料',material),('图中标注',figure),('题图文字',ocr_stem),('题干',stem)] if v.strip()]
    for x in chunks:
        std=symbols.standardize(x['raw'])
        if x['raw']!=std:x['notation']=std
        if re.search(r'(?i)(?:N[AD]\+?\s*(?:=|为)\s*10(?:1\d|20|21)(?!\d)|\d\s*[×x·*]\s*10\s*[-−]\s*\d|(?<![a-z])v(?:sg|sd|bs)\s*(?:=|为))',std+' '+x['raw']):
            x['warnings']=symbols.explain(x['raw'],terms,'math')['warnings']
            if re.search(r'(?i)(?<![a-z])v(?:sg|sd|bs)\s*(?:=|为)',std):
                x['warnings'].append('参数解析按相反参考方向取负，VSG = −VGS，VSD = −VDS，VBS = −VSB。')
    return dict(raw=raw,stem=stem,choices=choices,chunks=chunks,normalized='\n'.join(x['text'] for x in chunks))

def readlist(s):
    values=[float(Fraction(a.strip())) for a in re.split('[,、，;\\s]+',s.strip()) if a.strip()]
    if not values or len(values)>64 or not all(0<x<=1e6 for x in values):raise ValueError('逐级参数无效')
    return values

def extract(doc,method):
    key=method['id'];fields=method['parameters']
    facts=[];issues=[];bound={};origins={}
    def add(name,v,m):
        if name not in fields:return
        tag=block['source'];unit=fields[name]['unit']
        if isinstance(v,float) and not math.isfinite(v):
            issues.append(name+' 超出数值范围');return
        item=dict(id=len(facts)+1,key=name,value=v,unit=unit,source=tag,quote=m[0],start=m.start(),end=m.end())
        if name in bound and bound[name]!=v:
            if origins[name]=='公共材料' and tag!='公共材料':
                for f in facts:
                    if f['key']==name:f['overridden']=True
            elif name=='vr' and 'vr2' not in bound:
                name='vr2';item['key']=name
            else:issues.append(name+' 对应多个值，请区分小问或核对原图')
        facts.append(item);bound[name]=v;origins[name]=tag;taken.append(m.span())
    for block in doc['chunks']:
        s=block['text'];taken=[]
        for k,f in fields.items():
            aliases=sorted(set(f['aliases']+[k] if len(k)>2 and k not in ('len','lenn','lenp','mod') else f['aliases']),key=len,reverse=True)
            prefix=r'(?<![a-z])(?:'+'|'.join(map(re.escape,aliases))+r')(?![a-z])\s*(?:(?:约?为|取值?|等于|是|约|=|:|≈)\s*)?'
            if f['unit']=='list':
                for m in re.finditer(prefix+r'[\[(]?\s*(\d[\d/.,、\s]*\d|\d)',s):
                    try:add(k,readlist(m[1]),m)
                    except (ArithmeticError,ValueError):issues.append(k+' 序列无法识别')
                continue
            if f['unit']=='expr':continue
            for m in re.finditer(prefix+VALUE.pattern,s):
                # F（总扇出）和 f（频率）规范化后同形，功耗题按量纲消歧。
                name=m.string[m.start():m.start(1)].strip(' =:为约取是≈')
                if name in ('cgd','cc') and m[2] is None and s[m.start(1)-1].isalpha():
                    # Cgd1 是器件编号，下标不代表电容数值。
                    continue
                # 分式中的 t+1、VDD−1 是运算，不能反向绑定成 t=1 或 VDD=-1。
                if (m[1].startswith(('+','-')) and not m[2] and
                    not s[m.start():m.start(1)].rstrip().endswith(('=',':','为','是','取','约','≈'))):
                    continue
                if k=='delay' and name=='tp' and re.match(r'tp[01]\s*(?:为|=)',m.string[m.start():]):continue
                if name=='f' and k=='fanout' and m[2] in LOOK['mhz']:continue
                if name=='f' and k=='freq' and not m[2] and '反相器链' in s:continue
                if m.start(1)>0 and s[m.start(1)-1].isascii() and s[m.start(1)-1].isalpha() and m.end(1)<len(s) and s[m.end(1)]=='=':continue
                if k in ('n','len','lenn','lenp') and m.start() and s[m.start()-1]=='/':continue
                if k=='ld' and s[max(0,m.start()-3):m.start()]=='ls=':continue
                if k=='vr' and m[2] is None and s[m.end():].lstrip().startswith('和'):continue
                try:
                    v=convert(float(m[1]),m[2],f['unit'])
                    if k in ('vtp','sp','kp','lp'):v=abs(v)
                    add(k,v,m)
                except ValueError as exc:
                    if m.string[m.start():m.start(1)].strip().endswith(('=',':','为','是','取')):issues.append(k+' '+str(exc))
                    taken.append(m.span())
        if key=='rc':
            pairs=list(re.finditer('('+NUM+r')\s*(%|vdd)',s))
            if len(pairs)>=2:
                for k,m in zip(('a','b'),pairs[-2:]):add(k,float(m[1])/(100 if m[2]=='%' else 1),m)
            elif m:=re.search(r'从\s*(0|1)\s*(?:->|到|至|升到|降到)\s*(0?\.\d+)\s*vdd',s):
                add('a',float(m[1]),m);add('b',float(m[2]),m)
        if key in ('chain','series','fan'):
            for m in re.finditer(r'([一二两三四五六七八九十]|\d+)\s*(?:级(?:反相器)?|[个只]\s*(?:反相器|nmos|串联管))',s):
                if s[max(0,m.start()-1):m.start()] in ('第','其','他'):continue
                n=int(m[1]) if m[1].isdigit() else '一二三四五六七八九十'.index(m[1].replace('两','二'))+1
                # 比较单管和多管时，n 是串联支路的管数，旁边那只作比较的单管不参与。
                if key=='series' and n==1 and '串联' in doc['normalized'] and not re.match(r'\s*串联',s[m.end():]):
                    continue
                add('n',n,m)
        if key=='junction':
            if m:=re.search(r'(?:vd|vr|反偏)\s*(?:为|=)?\s*([\d.]+)\s*v?\s*(?:和|与|及|、|,|或)\s*([\d.]+)\s*v',s):
                if 'vr' not in bound:add('vr',float(m[1]),m)
                add('vr2',float(m[2]),m)
            if m:=re.search(r'([\d.]+)\s*k(?![a-z])',s):add('temp',float(m[1]),m)
        if key=='inverter' and (m:=re.search(r'ln=lp=([\d.]+)\s*(nm|um|mm|m)',s)):
            add('lenn',convert(float(m[1]),m[2],'μm'),m)
        if key=='counter':
            for k,pat in [('mod',r'最大(?:计数|状态|值)(?:值)?\s*(?:为|是|=)?\s*(\d+)'),('bits',r'(\d+)\s*(?:比特|位(?:二进制|计数器)|bit)'),
                 ('ci',r'(?<![a-z])in(?:\[[^\]]+\])?[^，,。;]{0,23}?电容\s*(?:为|是|=)\s*([\d.]+)\s*(ff|pf|nf)'),
                 ('co',r'(?<![a-z])out(?:\[[^\]]+\])?[^，,。;]{0,23}?电容\s*(?:为|是|=)\s*([\d.]+)\s*(ff|pf|nf)')]:
                for m in re.finditer(pat,s):
                    v=int(m[1])+(k=='mod') if k in ('mod','bits') else convert(float(m[1]),m[2],'fF')
                    add(k,v,m)
        if key=='effort':
            if m:=re.search(r'(?:path|gates|主路径|路径门型)\s*(?:=|:|为)\s*\[?\s*((?:inv|not|nand[2-9]|nor[2-9])(?:\s*(?:->|,|、)\s*(?:inv|not|nand[2-9]|nor[2-9]))+)',s):
                stages=re.split(r'\s*(?:->|,|、)\s*',m[1])
                gains=[1 if g in ('inv','not') else (int(g[-1])+2)/3 if g.startswith('nand') else (2*int(g[-1])+1)/3 for g in stages]
                add('g',gains,m)
                if re.search('无旁支|无分支|没有分支',s):add('branches',[1]*len(stages),m)
        for m in VALUE.finditer(s):
            if not m[2] or m[2] not in LOOK or any(a<=m.start()<b for a,b in taken):continue
            if m.start() and s[m.start()-1].isalnum() and s[m.start()-1].isascii():continue
            v=float(m[1])
            if math.isfinite(v):facts.append(dict(id=len(facts)+1,key='',value=v,unit=m[2],source=block['source'],quote=s[max(0,m.start()-12):m.end()],start=m.start(),end=m.end()))
    return bound,facts,list(dict.fromkeys(issues))

def match_option(outputs,choices,goal,s):
    if not choices or re.search('多选|错误|不正确|不符合|不可能',s):return
    if goal not in outputs:
        if len(outputs)!=1:return
        goal=next(iter(outputs))
    z=outputs[goal];v=z['value'];unit=z['unit'];hits=[]
    if not isinstance(v,(float,int)):return
    for opt in choices:
        raw=normalize(opt['text']).strip(' 。,;')
        if goal=='coef' and (m:=re.fullmatch(r'(?:rc|tau)\s*ln\s*\(?([\d.]+)\)?',raw)) and float(m[1])>0:
            if math.isclose(math.log(float(m[1])),v,rel_tol=1e-6):hits.append(opt['letter'])
            continue
        m=VALUE.fullmatch(raw)
        if not m:continue
        try:
            actual=convert(float(m[1]),m[2],unit)
            resolution=10.**(int(m[1].partition('e')[2] or 0)-len(m[1].partition('e')[0].partition('.')[2]))
            err=abs(convert(resolution,m[2],unit))*.500001
        except (ValueError,OverflowError):continue
        if abs(actual-v)<=max(1e-12,abs(v)*1e-7,min(err,abs(v)*.05)):hits.append(opt['letter'])
    return hits[0] if len(hits)==1 else None
