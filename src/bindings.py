"""题干量的单位换算和受约束的工具参数。缺值一律不借用表单示例。"""
import re, math, unicodedata
from functools import lru_cache
from pathlib import Path
import json, quickjs
from solvers import schema, solve
from equations import Work,extend,junction_geometry,junction_side,junction_bias,overlap

# 浏览器预览、题图转录和 API 共用纯计算模块。题干只作为参数传入，脚本无文件和网络接口。
@lru_cache(maxsize=1)
def goal_source():
    body=(Path(__file__).resolve().parents[1]/'web'/'qa.js').read_text('utf8')
    return body.split('// BEGIN condition matcher',1)[1].split('// END condition matcher',1)[0]+(
        '\nfunction findGoals(question){return JSON.stringify(ExamMath.solve(question))}')

def goal_plan(text):
    if not isinstance(text,str) or len(text)>4000 or not re.search(r'\d',text):return {}
    ctx=quickjs.Context()
    ctx.set_memory_limit(16*1024*1024)
    ctx.set_max_stack_size(1024*1024)
    ctx.set_time_limit(.3)
    try:
        ctx.eval(goal_source())
        result=json.loads(ctx.get('findGoals')(text))
    except (quickjs.JSException,ValueError,OverflowError,UnicodeError):return {}
    return {result['tool']:result} if result else {}

NUM=r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?'
SCALES={
 'v':{'mv':.001,'v':1,'伏':1}, 'ff':{'ff':1,'pf':1e3,'nf':1e6,'af':.001,'f':1e15,'飞法':1},
 'ps':{'fs':1e-3,'ps':1,'ns':1e3,'us':1e6,'s':1e12}, 'ns':{'ps':1e-3,'ns':1,'us':1e3,'s':1e9},
 'um':{'um':1,'nm':.001,'mm':1e3,'cm':1e4,'m':1e6,'微米':1},
 'nm':{'nm':1,'um':1e3,'m':1e9,'纳米':1},
 'kohm':{'kω':1,'kohm':1,'千欧':1,'ω':1e-3,'ohm':1e-3,'欧姆':1e-3},
 'ohm':{'kω':1000,'kohm':1000,'ω':1,'ohm':1,'欧姆':1},
 'mhz':{'mhz':1,'ghz':1000,'khz':.001,'hz':1e-6},
 'ua':{'ua':1,'ma':1e3,'a':1e6}, 'cm2':{'cm2':1,'m2':1e4},
 'eps':{'f/m':1,'f/cm':100}, 'rho':{'ω':1,'ω·m':1,'ωm':1},
 'lambda':{'v':1,'/v':1},
 'density':{'cm^-3':1,'cm-3':1,'/cm3':1,'m^-3':1e-6,'m-3':1e-6},
 'charge':{'c':1},
}
def norm(q):
    s=unicodedata.normalize('NFKC',q).lower().translate(str.maketrans({'−':'-','﹣':'-','μ':'u','′':"'",'’':"'",'ε':'eps','ϵ':'eps','γ':'gamma','λ':'lambda','ρ':'rho'}))
    s=re.sub(r'\\(?:mathrm|text|left|right|,|;)|[$_{}]','',s)
    s=re.sub(r'(?<=\d)\s*(?:×|x|\*|·|\\times)\s*10\s*\^?\s*([+-]?\d+)',r'e\1',s)
    s=re.sub(r'(?<![\d.])10\s*\^\s*([+-]?\d+)',r'1e\1',s)
    s=re.sub(r'(?<=\d)\s*e\s*([+-]\d+)',r'e\1',s)
    s=re.sub(r'(?<![\d.])10\s*\^\s*([+-]?\d+)',r'1e\1',s)
    return re.sub(r'\^2(?!\d)','2',s).replace('μ','u').replace('µ','u')

def one(values):
    return next(iter(values)) if len(set(values))==1 else None

def number(s,key,unit='',absolute=False):
    """同一符号有冲突的值时留给分问处理，不取第一个数。"""
    block=SCALES.get(unit,{})
    units='|'.join(sorted(map(re.escape,block),key=len,reverse=True)) or '(?!)'
    rx=r'(?<![a-z])(?:'+key+r')(?:\s*(?:=|:|为|是|取|约为|等于)\s*|\s*(?![+-]))('+NUM+r')(?![\d.])\s*('+units+r')?(?![a-zω])'
    vals=[]
    for m in re.finditer(rx,s):
        v=float(m[1])*block.get(m[2],1)
        if math.isfinite(v):vals.append(abs(v) if absolute else v)
    return one(vals)

def part(s,word):
    for x in re.split(r'[。;]|\(\s*\d+\s*\)',s):
        if re.search(word,x):return x
    return ''

def plans(query):
    """只为有明确题设和所求量的调用绑定参数。同一逻辑可用于预览、直接求解和模型回调。"""
    s=norm(query)
    items={}
    def n(key,unit='',mag=False,scope=None):return number(s if scope is None else scope,key,unit,mag)
    def record(tool,values,why='',add=''):
        if None in values.values():return
        try:
            if set(values)!={f['name'] for f in schema()[tool]['fields']}:return
            result=solve(tool,values)
            if why:extend(result,why,'' if tool in ('feedback','chain') else why,before=True)
            if add:extend(result,add)
            result['origin']='自动复算'
            items[tool]=result
        except (ValueError,ArithmeticError,TypeError):return
    hit=lambda rx:bool(re.search(rx,s))
    if not re.search(r'\d',s):return items
    vdd=n(r'vdd|电源电压','v')
    cl=n(r'cl|总负载电容|负载电容|输出电容','ff')
    size=n(r'\(?w\s*/\s*l\)?\s*n?|宽长比')
    vtn=n(r'vtn?|阈值电压','v',True)
    sn=n('vdsatn?|速度饱和电压','v',True)
    kn=n(r"k\s*'\s*n?|un\s*cox|工艺跨导(?:参数)?",'ua',True)
    ln=n(r'lambdan?','lambda',True)
    mhz=n(r'f|频率|时钟频率','mhz')
    ignore=r'(?:忽略|不计|不考虑|略去)(?:\s*沟道?(?:长度?)?调制|\s*lambda)'
    loads=[n(k,'ff') for k in ['cdp','cdn','cgn','cgp','cw']]
    if None not in loads and cl is None:cl=sum(loads)
    if hit(r'\brc\b|一阶|阶跃|充电|放电|时间常数'):
        r=n('r|电阻','kohm');c=n('c|电容','ff')
        if c is None:c=cl
        levels=[float(a)/100 if b=='%' else float(a) for a,b in re.findall(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(%|(?:\*|·)?\s*vdd)',s)]
        if len(levels)!=2:
            m=re.search(r'(?<![\d.])(0(?:\.\d+)?|1)\s*(?:→|->|至|到|降至|上升到|下降到)\s*(0?\.\d+|1)',s)
            if m:levels=[float(m[1]),float(m[2])]
        if len(levels)==2:
            if r is not None and c is not None:
                record('rc',dict(r=r,c=c,a=levels[0],b=levels[1]))
            elif r is None and c is None:
                a0,b0=levels[0],levels[1]
                if 0<=a0<b0<1:
                    ratio=(1-a0)/(1-b0);coef=math.log(ratio)
                    e=Work(locals())
                    e.text('上升阶跃从零开始，令 $x=V_{out}/V_{DD}$。')
                    e.math(r'x=1-e^{-t/(RC)}\quad\Longrightarrow\quad t(x)=-RC\ln(1-x)')
                    e.eq(r'\frac{\Delta t}{RC}=\ln\frac{1-a}{1-b}',r'\ln\frac{1-@a0}{1-@b0}',coef)
                    e.math(r'\Delta t=RC\ln(@ratio)\approx @coef\,RC')
                    steps=f'输出上升，Vout(t)=VDD(1−e^(−t/τ))。Δt=τ ln[(1−{a0:g})/(1−{b0:g})]=τ ln({ratio:g})≈{coef:.7g}τ（τ=RC）。'
                    items['rc']=dict(tool='rc',title='一阶 RC 任意两电平间隔',origin='自动复算',ref='1',params={},steps=steps,latex=e.body(),covers=1)
                elif 0<b0<a0<=1:
                    ratio=a0/b0;coef=math.log(ratio)
                    e=Work(locals())
                    e.text('下降阶跃从 $V_{DD}$ 开始，令 $x=V_{out}/V_{DD}$。')
                    e.math(r'x=e^{-t/(RC)}\quad\Longrightarrow\quad t(x)=-RC\ln(x)')
                    e.eq(r'\frac{\Delta t}{RC}=\ln\frac{a}{b}',r'\ln\frac{@a0}{@b0}',coef)
                    e.math(r'\Delta t=RC\ln(@ratio)\approx @coef\,RC')
                    steps=f'输出下降，Vout(t)=VDD e^(−t/τ)。Δt=τ ln({a0:g}/{b0:g})=τ ln({ratio:g})≈{coef:.7g}τ（τ=RC）。'
                    items['rc']=dict(tool='rc',title='一阶 RC 任意两电平间隔',origin='自动复算',ref='1',params={},steps=steps,latex=e.body(),covers=1)
    if hit('tox|氧化层厚|氧化硅厚|栅氧厚'):
        tox=n('tox|栅氧厚度|氧化层厚度','nm');eps=n('epsox|介电常数','eps');mu=n('un|up|迁移率','cm2')
        if eps and eps<1e-6:
            record('gain',dict(tox=tox,eps=eps,mu=mu,size=size))
            if 'gain' in items:
                # 不从模型文字中抄 k′。由同一组物理量直接传递未舍入值。
                kn=mu*1e-4*eps/(tox*1e-9)*1e6
    vg=n('vgs|vsg','v');vd=n(r'vds|vsd','v')
    if vg is not None and vd is not None and hit(r'电流|[iI]d\b|工作区'):
        long=hit('长沟道|平方律|忽略速度饱和')
        assume=sn is None and long and vtn is not None
        bound=max(1,vg-vtn) if assume else sn
        why=('由栅氧和迁移率结果传入 k′，取未舍入值。' if 'gain' in items else '')+('长沟道平方律不考虑速度饱和，计算中令速度上限不约束过驱动。' if assume else '')
        record('mos',dict(vg=vg,vd=vd,vt=vtn,vsat=bound,k=kn,size=size,lam=0 if hit(ignore) or long and ln is None else ln),why)
    if hit(r'vm|开关阈值|转换阈值'):
        target=part(s,'vm|开关阈值|转换阈值')
        ideal=bool(re.search(ignore,target)) or (hit(ignore) and not hit('计入|考虑沟|考虑lambda'))
        args=dict(vdd=vdd,vm=n('vm|开关阈值|转换阈值','v'),vtn=vtn,vtp=n('vtp','v',True),
                  sn=sn,sp=n('vdsatp','v',True),kn=kn,kp=n(r"k\s*'\s*p|up\s*cox",'ua',True),
                  ln=0 if ideal else ln,lp=0 if ideal else n('lambdap','lambda',True))
        record('ratio',args,'本小问忽略沟长调制，取 λn=λp=0。' if ideal else '')
        wn=n(r'wn\s*/\s*ln|\(w\s*/\s*l\)n');wp=n(r'wp\s*/\s*lp|\(w\s*/\s*l\)p')
        if hit('噪声容限|nmh|nml|求.{0,10}(?:vm|开关阈值)'):
            vopts={k:v for k,v in args.items() if k!='vm'}
            vopts.update(wn=wn,wp=wp,ln=ln if ln is not None or not ideal else 0,
                         lp=n('lambdap','lambda',True) if hit('lambdap') or not ideal else 0)
            record('vm',vopts)
        if 'ratio' in items and size:
            from solvers import currents
            a,b=currents(*[args[x] for x in ('vm','vdd','vtn','vtp','sn','sp','kn','kp','ln','lp')])[-2:]
            e=Work(locals())
            e.eq(r'(W/L)_p=(W/L)_n\frac{J_n}{J_p}',r'@size\times\frac{@a}{@b}',size*a/b)
            extend(items['ratio'],f'(W/L)p=(W/L)n × 比值={size:g} × {a/b:.7g} ≈ {size*a/b:.7g}。',e.body())
    if hit(r'tphl|下拉等效电阻|reqn|高到低传播'):
        target=part(s,'tphl|下拉等效电阻|reqn|高到低传播')
        w=n('wn','um');l=n(r'(?<!/)ln','um',scope=re.sub(r'/\s+','/',s))
        if w and l:size=w/l
        record('tphl',dict(vdd=vdd,vt=vtn,vsat=sn,k=kn,size=size,lam=0 if re.search(ignore,target) else ln,cl=cl))
        if 'tphl' in items:
            e=Work(locals())
            if None not in loads and cl==sum(loads):
                e.eq(r'C_L=C_{dp}+C_{dn}+C_{gn}+C_{gp}+C_W','+'.join(f'{x:g}' for x in loads),cl,'fF')
            if w and l:e.eq(r'S_n=W_n/L_n',r'@w/@l',size)
            if e.parts:extend(items['tphl'],f'下拉管宽长比 {size:g}，总负载 {cl:g} fF。',e.body(),before=True)
    if hit('电阻率|总线|平行.*线') and hit('厚|边缘|线宽|电阻率'):
        bare=hit(r'裸线|不计驱动|忽略驱动|仅导线')
        if hit('总线|平行.*线') and hit('elmore|一阶矩') and not hit('负载|驱动电阻|源电阻|末端|终端|输出电阻|阻抗'):
            bare=True
        rs=n('rs|驱动电阻','ohm')
        record('wire_geom',dict(w=n('w|线宽','um'),s=n('s|间距','um'),h=n('h|离地高度','um'),t=n('t|线厚','um'),
              er=n('epsr|相对介电常数'),rho=n('rho|电阻率','rho'),length=n('l|线长','um'),
              rs=0 if bare and rs is None else rs,cl=0 if bare and cl is None else cl),
              '裸线一阶矩不计外部驱动电阻和末端负载。' if bare else '')
    if hit(r'反相器链|级反相器|最佳级数|最优级数'):
        count=one([int(i) for i in re.findall(r'(\d+)\s*级',s)])
        if count is None and (m:=re.search(r'([一二三四五六七八九]|[1-9]\d?)\s*(?:级|个)\s*反相器',s)):
            count=int(m[1]) if m[1].isdigit() else '零一二三四五六七八九'.index(m[1])
        ci=n('ci|cin|输入电容','ff');f=n('f|总扇出')
        if ci and cl:f=cl/ci
        gamma=n('gamma');tp1=n('tp1|有载单级延时','ps');tp0=n('tp0|本征延时','ps')
        parity=2 if hit('同相|偶数级|偶数个') else 1 if hit('反相输出|奇数级|奇数个') else 0
        if tp1 or tp0:
            record('chain',dict(f=f,gamma=gamma,tp0=tp0 or 0,tp1=tp1 or 0,n=count,parity=parity),
                   f'总扇出 F=CL/Ci={cl:g}/{ci:g}={f:g}。' if ci and cl else '')
            if ci and cl and 'chain' in items:
                e=Work(locals());e.eq(r'F=C_L/C_i',r'\frac{@cl}{@ci}',f)
                items['chain']['latex']=e.body()+'\n\n'+items['chain']['latex']
    if hit('电荷分[享配]|电荷共享|电荷再分布'):
        limit=n('判决界|判决阈值|vm','v')
        record('share',dict(vdd=vdd,cl=cl,cx=n('cx|内部节点电容','ff'),vx=n('vx|初始电压','v'),vt=vtn,limit=limit or 0))
        if limit is None and 'share' in items:
            x=items['share'];x['steps']=x['steps'].split('，相对所填判决界')[0]+'。';x['params'].pop('limit')
            x['latex']=x['latex'].split('$$M=V_{out}')[0].rstrip()
    if hit('计数器|循环计数') and not hit('格雷|gray|减一|递减|随机'):
        mod=n('模');ci=n('cin|输入电容','ff');co=n('cout|输出电容','ff')
        if mod is None and hit(r'\+\s*1|加一') and (maximum:=n('最大计数(?:值)?')) is not None:mod=maximum+1
        if ci is None:ci=n(r'in\[[\d:]+\][^，,。;\n]{0,20}?负载电容','ff')
        if co is None:co=n(r'out\[[\d:]+\][^，,。;\n]{0,20}?负载电容','ff')
        if ci is None:ci=n(r'输入[^，,。;]{0,25}?(?:电容|负载)','ff')
        if co is None:co=n(r'输出[^，,。;]{0,25}?(?:电容|负载)','ff')
        record('counter',dict(mod=mod,cin=ci,cout=co,vdd=vdd,mhz=mhz))
    if hit('反馈|反向逻辑|双向'):
        fwd=re.search(r'(?:正向|前向|去程)(.*?)(?=反向|返回|回程|$)',s)
        rev=re.search(r'(?:反向|回程|返回)(.*?)(?=[;。]|寄存器|$)',s)
        def delay(m,key):return n(key,'ns',scope=m[1]) if m else None
        args=dict(fmax=delay(fwd,'tmax|最大延时'),fmin=delay(fwd,'tmin|最小延时'),
                  rmax=delay(rev,'tmax|最大延时'),rmin=delay(rev,'tmin|最小延时'),
                  qmax=n(r'tc[- ]?q\s*,?\s*max','ns'),qmin=n(r'tc[- ]?q\s*,?\s*min','ns'),
                  setup=n('tsetup|tsu|建立时间','ns'),hold=n('thold|th|保持时间','ns'))
        if None not in args.values():
            base=args['qmax']+max(args['fmax'],args['rmax'])+args['setup']
            period=n('周期|tclk|t','ns')
            if base>0 and (period or hit(r'(?:无|没有|零|不考虑|忽略)(?:时钟)?(?:偏差|偏移|偏斜|skew)')):
                text=(f'零偏差时 Tmin=tcq,max+max(正向最大,反向最大)+tsetup={base:g} ns，fmax={1000/base:.7g} MHz。'
                    if args['qmin']+min(args['fmin'],args['rmin'])>=args['hold'] else '零偏差时保持违例，单靠降频不能修复。')
                margin=args['qmin']+min(args['fmin'],args['rmin'])-args['hold']
                if margin>=0:text+=f'仅限保持时间，两种方向取较小容限，最大偏差幅值 {margin:g} ns。'
                record('feedback',dict(args,period=period or base),text)
                if not period and 'feedback' in items:
                    items['feedback']['latex']=items['feedback']['latex'].replace('指定周期','零偏差最短周期')
    if hit('booth|重编码') and hit('基\\s*4|radix[- ]?4|改进.*booth'):
        b=re.findall(r'(?<![\d.])[01]{3,64}(?!\d)',s)
        if len(b)==1 and hit('补码|有符号|无符号'):
            record('booth',dict(bits=b[0],signed=int(not hit('无符号')),x=n('x|被乘数|乘以')))
    if hit('扩散电容|结电容|阻挡层'):
        w=n('w','um');ls=n(r'ls\s*=\s*ld|ld\s*=\s*ls|ls|ld','um')
        xj=n('xj','um');xd=n('xd','um');tox=n('tox','nm')
        nd=n('nd');na=n(r'na(?!\+)');nap=n(r'na\+')
        eps_ox=n('epsox','eps') or 3.5e-11
        ni=n('ni') or 1.5e10
        vds=[]
        for m in re.finditer(r'(?<![a-z])vd\s*(?:=|:|为)\s*('+NUM+r')\s*v?(?:\s*(?:和|与|及|、|,)\s*(?:vd\s*(?:=|:|为)\s*)?('+NUM+r')\s*v?)?',s):
            vds.append(abs(float(m[1])))
            if m[2]:vds.append(abs(float(m[2])))
        vds=list(dict.fromkeys(vds))
        if None not in (w,ls,xj,xd,tox,nd,na,nap) and vds and min(w,ls,tox,nd,na,nap,eps_ox,ni)>0 and min(xj,xd)>=0:
            q_e=1.6e-19;er_si=11.7;phi_t=0.0259
            phi_b=phi_t*math.log(na*nd/ni**2);phi_s=phi_t*math.log(nap*nd/ni**2)
            cj0_b=math.sqrt(er_si*8.854e-12*q_e/2*(na*1e6*nd*1e6/(na*1e6+nd*1e6))/phi_b)
            cj0_s=math.sqrt(er_si*8.854e-12*q_e/2*(nap*1e6*nd*1e6/(nap*1e6+nd*1e6))/phi_s)
            ab=w*ls;asw=xj*(w+2*ls)
            e=Work(locals())
            junction_geometry(e,w,ls,xj,ni,phi_t,er_si,q_e)
            sides=[junction_side(e,'b',phi_b,na,nd,ni,phi_t,q_e,er_si),
                   junction_side(e,'s',phi_s,nap,nd,ni,phi_t,q_e,er_si)]
            lines=[f'① 300 K 硅突变结。底板 WLs={ab:g} μm²，侧墙 xj(W+2Ls)={asw:g} μm²。ND={nd:g}，NA={na:g}，侧壁 NA+={nap:g} cm⁻³，φ₀={phi_b:.4g} V，φ₀+={phi_s:.4g} V。']
            for vr in vds:
                cb=cj0_b/math.sqrt(1+vr/phi_b)*ab*1e3
                cs=cj0_s/math.sqrt(1+vr/phi_s)*asw*1e3
                junction_bias(e,vr,sides,[ab,asw],[cb,cs])
                lines.append(f'VD={vr:g} V 时，底板 {cb:.5g} fF + 侧墙 {cs:.5g} fF = Cdiff={cb+cs:.6g} fF。')
            cox=eps_ox/(tox*1e-9);cgd=cox*w*xd*1e3
            overlap(e,eps_ox,tox*1e-9,w,xd)
            lines.append(f'② Cox=εox/tox={cox:.5g} F/m²，单侧栅漏覆盖电容 CGD=Cox·W·xd={cgd:.6g} fF。')
            items['junction']=dict(tool='junction',title='突变结漏区扩散与栅漏重叠电容',origin='自动复算',ref='2.31-35',
                                   params={},steps='\n'.join(lines),latex=e.body(),covers=2)
    if hit('存储|译码|列选|物理阵列|地址'):
        cap=re.search(r'(\d+)\s*(k?)\s*(?:字|words?)?\s*[×x*]\s*(\d+)\s*(?:位|bits?)?',s)
        rows=one([int(k) for k in re.findall(r'(\d+)\s*行',s)])
        if cap:
            record('memory',dict(words=int(cap[1])*(1024 if cap[2] else 1),bits=int(cap[3]),rows=rows))
    return items
