"""只复用原卷明确给定的题型和原图。逐个量带名称绑定，只有单位及剩余条件一致时才计算。"""
import math,re
from bindings import norm,NUM,plans,number
from solvers import solve,check,pos
from equations import Work,extend,input_cap,inverter_steps,FF,PS,NS,PFM,RUM

# 只开放原题中可直接替换的量。所有数值仍从本次题干取得，单位和未开放文字逐字校验。
LABELS={9:['vout从','vdd→'],
    10:['vtn=','vdsatn=','uncox=','vtp=','vdsatp=','upcox=','vdd=','vm=','wn/ln=','wp/lp=',
        'lambdan=','lambdap=','wn=','ln=','cdp=','cdn=','cgn=','cgp=','cw='],
    11:['tox=','epsox=','un=','w/l='],
    14:['ci=','cl=','tp1为','gamma='],
    15:['w=','s=','h=','t=','epsr=','rho=','长度l='],
    18:['wn=','wp=','cg=','cout='],
    19:['的负载电容是','的负载电容是','时钟频率为','vdd='],
    20:['tc-q,min=','tc-q,max=','tsetup=','thold=']}
def clean(q):
    s=re.sub(r'^\s*(?:\d{1,2}[.、]\s*)?(?:q\s*:\s*)?','',norm(q))
    s=re.sub(r'\s+','',s).strip('。?')
    return s.replace('介电常数eps=','介电常数epsr=').replace('ls=ld=','ls=')

def compile_question(n,stem):
    s=clean(stem)
    fields=LABELS[n].copy()
    pattern='';index=0
    for label in fields:
        k=s.find(label,index)
        if k<0:return
        stop=k+len(label)
        m=re.compile(NUM).match(s,stop)
        if not m:return
        pattern+=re.escape(s[index:stop])+'('+NUM+')'
        index=m.end()
    return re.compile(pattern+re.escape(s[index:]))

def inverter(vtn,sn,kn,vtp,sp,kp,vdd,vm,wn,wp,ln,lp,w,l,cdp,cdn,cgn,cgp,cw):
    pos(vtn,sn,kn,-vtp,-sp,-kp,vdd,vm,wn,wp,w,l)
    check(min(cdp,cdn,cgn,cgp,cw,ln,-lp)>=0)
    a=kn*sn;b=kp*sp;u=vtn+sn/2;v=vdd+vtp+sp/2
    check(u<vm<v and ln-lp>0 and vdd/2>=sn)
    ratio=a*(vm-u)/(b*(v-vm))
    f=b*wp/(a*wn)
    x=(u+f*v)/(1+f);i=a*wn*(x-u)*(1+ln*x)
    pos(i)
    g=-(a*wn+b*wp)/(i*(ln-lp))
    ih=x-x/g;il=x+(vdd-x)/g
    check(0<il<ih<vdd)
    cl=cdp+cdn+cgn+cgp+cw;isat=a*w/l*(vdd-u);pos(cl,isat)
    e=inverter_steps(locals())
    return e.done((f'① 按老师两管速度饱和近似，忽略沟长调制。令上下拉电流幅值相等。\n'
        f'Wp/Wn={a:g}×({vm:g}−{u:g})/[{b:g}×({v:g}−{vm:g})]={ratio:.6g}。\n'
        f'② r={wp:g}×{b:g}/({wn:g}×{a:g})={f:.6g}，VM=({u:g}+r×{v:g})/(1+r)={x:.6g} V。\n'
        f'ID=kn·sn·(VM−{u:g})(1+λn·VM)={i:.6g} μA，g=−({a*wn:g}+{b*wp:g})/[ID(λn−λp)]={g:.6g}。\n'
        f'VIH=VM−VM/g={ih:.6g} V，VIL=VM+(VDD−VM)/g={il:.6g} V。NMH=VDD−VIH={vdd-ih:.6g} V，NML=VIL={il:.6g} V。\n'
        f'③ CL=Cdp+Cdn+Cgn+Cgp+Cw={cl:.6g} fF，Wn/Ln={w/l:.6g}，I₀={a:g}×{w/l:.6g}×({vdd:g}−{u:g})={isat:.6g} μA。\n'
        f'tpHL≈0.52 CL VDD/I₀={520*cl*vdd/isat:.6g} ps。末问沿用老师不再乘 λ 修正的近似。'))

def bus(w,s,h,t,er,rho,length):
    pos(w,s,h,t,er,rho,length);check(w>=t/2 and t>=w/2 and er>=1)
    eps=8.854*er
    def c(a,b,d):return eps*((a-b/2)/d+2*math.pi/math.log10(1+2*d/b))
    cg=c(w,t,h);cc=c(t,w,s);cm=cg+4*cc;r=rho*1e6/(w*t);total=r*length*1000
    e=Work(locals())
    e.text('**① 求对地与相邻侧壁电容**　按老师的截面模型，两处边缘项均用常用对数。')
    e.eq(r'\varepsilon=\varepsilon_0\varepsilon_r',r'8.854\times @er',eps,PFM)
    e.eq(r'c_L=\varepsilon\left[\frac{W-T/2}{H}+\frac{2\pi}{\log_{10}(1+2H/T)}\right]',
         r'@eps\left[\frac{@w-@t/2}{@h}+\frac{2\pi}{\log_{10}(1+2\times @h/@t)}\right]',cg,PFM)
    e.eq(r'c_C=\varepsilon\left[\frac{T-W/2}{S}+\frac{2\pi}{\log_{10}(1+2S/W)}\right]',
         r'@eps\left[\frac{@t-@w/2}{@s}+\frac{2\pi}{\log_{10}(1+2\times @s/@w)}\right]',cc,PFM)
    e.text('**② 求耦合极值**　以 B 为观察线。最大为 A↓ B↑ C↓，两侧均反向。最小为 A↑ B↑ C↑，两侧同向。')
    e.math(r'm_i=1-\frac{\Delta V_i}{\Delta V_B},\qquad c_T=c_L+(m_A+m_C)c_C')
    e.eq(r'c_{\max}=c_L+4c_C',r'@cg+4\times @cc',cm,PFM)
    e.eq(r'c_{\min}=c_L+0c_C',r'@cg+0\times @cc',cg,PFM)
    e.text('**③ 计算线阻**　宽度和厚度以 μm 代入，电阻率用 Ω·m，线长用 mm。')
    e.eq(r'r=\frac{\rho}{WT}',r'\frac{@rho\times 10^6}{@w\times @t}',r,RUM)
    e.eq(r'R=rL',r'@r\times @length\times 10^3',total,r'\Omega')
    e.text(r'**④ 求 Elmore 延时**　裸线均匀分布。$\mathrm{pF/m}\times\mathrm{mm}=\mathrm{fF}$，$\Omega\cdot\mathrm{fF}=10^{-3}\,\mathrm{ps}$。')
    e.math(r'\tau_E=\int_0^L rc(L-x)\,dx=\frac{rcL^2}{2}=\frac{RC}{2}')
    for tag,cap in [('min',cg),('max',cm)]:
        e.eq('C_{'+tag+'}=c_{'+tag+'}L',r'@cap\times @length',cap*length,FF,cap=cap)
        e.eq(r'\tau_{'+tag+r'}=\frac{R C_{'+tag+'}}2',r'\frac{@total\times @C}2\times10^{-3}',total*cap*length/2000,PS,C=cap*length,digits=6)
    return e.done((f'① 按原题两处常用对数，ε=8.854×{er:g} pF/m，cL=ε[(W−T/2)/H+2π/log₁₀(1+2H/T)]={cg:.6g} pF/m。\n'
            f'把 W、T 对调，H 换成 S，得 cC={cc:.6g} pF/m。\n'
            f'② 最大波形 A↓ B↑ C↓，密勒系数每侧 2，cmax=cL+4cC={cm:.6g} pF/m。最小波形 A↑ B↑ C↑，每侧 0，cmin=cL={cg:.6g} pF/m。\n'
            f'③ r=ρ/(WT)={r:.6g} Ω/μm。全长 {length:g} mm，R={total:.6g} Ω。\n'
            f'④ 均匀分布裸线的一阶矩 τ=RC/2，C=c·L。最小 {total*cg*length/2000:.6g} ps，最大 {total*cm*length/2000:.6g} ps。'))


def compute(n,a,q):
    if n in (11,14,19):return plans(q)
    if n==9:
        u,v=a;check(0<=u<v<1)
        e=Work(locals())
        e.text('上升阶跃从零开始，令 $x=V_{out}/V_{DD}$。')
        e.math(r'x=1-e^{-t/(RC)}\quad\Longrightarrow\quad t(x)=-RC\ln(1-x)')
        e.eq(r'\frac{\Delta t}{RC}=\frac{t(b)-t(a)}{RC}=\ln\frac{1-a}{1-b}',r'\ln\frac{1-@u}{1-@v}',math.log((1-u)/(1-v)))
        e.math(r'\Delta t\approx @coef\,RC',coef=math.log((1-u)/(1-v)))
        steps=f'上升响应 Vout/VDD=1−exp(−t/RC)。t(x)=−RC ln(1−x)。两时刻相减 Δt=RC ln[(1−{u:g})/(1−{v:g})]={math.log((1-u)/(1-v)):.7g} RC。'
    elif n==10:steps=inverter(*a)
    elif n==15:steps=bus(*a)
    elif n==18:
        wn,wp,cg,co=a;pos(*a)
        z=solve('effort',dict(g='1,4/3,7/3,4/3,1,5/3',b='1,3,1,4,1,1',cin=(wn+wp)*cg,cout=co))
        prefix='沿用第 18 题图，INV→NAND2→NOR3→NAND2→INV→NOR2。分支比 3、4。'
        extend(z,prefix+f'Cin=({wn:g}+{wp:g})×{cg:g}={(wn+wp)*cg:g} fF。',prefix+'\n\n'+input_cap(wn,wp,cg),before=True)
        return {'effort':dict(z,origin='原图改数复算')}
    elif n==20:
        qmin,qmax,su,hold=a;check(0<=qmin<=qmax and min(su,hold)>=0)
        base=qmax+25+su
        z=solve('feedback',dict(fmax=25,fmin=5,rmax=20,rmin=8,qmin=qmin,qmax=qmax,setup=su,hold=hold,period=base))
        margin=qmin+5-hold
        header=(f'零偏差最小时钟周期={base:g} ns，最高频率={1000/base:.7g} MHz。仅按保持时间取最坏偏差上界 {margin:g} ns。'
                if margin>=0 else '零偏差保持违例，降频无效。')
        prefix='沿用第 20 题原图，两段逻辑最小/最大为 5/25、8/20 ns。'
        e=Work(locals())
        e.text(prefix+'先检查零偏差，再按保持约束求两种方向都能容忍的偏差。')
        if margin>=0:
            e.eq(r'|\delta|_{\max,\mathrm{hold}}=t_{cq,\min}+\min(d_{12,\min},d_{21,\min})-t_h',r'@qmin+\min(5,8)-@hold',margin,NS,exact=True)
        else:e.text(header)
        extend(z,prefix+header,e.body(),before=True)
        return {'feedback':dict(z,origin='原图改数复算')}
    else:return {}
    name='worksheet_'+str(n)
    return {name:dict(tool=name,origin='按改后题设复算',title=f'沿用作业第 {n} 题模型，代入新条件',params={},steps=str(steps),latex=e.body() if n==9 else steps.latex,ref=f'Q{n:02}')}

def register_parts(s):
    """只在图已确认是两级 NMOS 且文字给出写零模型时，补算争用与延时。"""
    parts=re.split(r'\(\s*[1-9]\s*\)|(?:^|\n)\s*[1-9][)、]',s)
    if len(parts)!=5:return
    head,edge,write,fix,timing=parts
    if not ('主从' in head and '交叉耦合' in head and '触发' in edge and '速度饱和' in write
            and re.search(r'写入|写零',write) and re.search(r'忽略.*调制',write)
            and re.search('固定|不能增|不满足',fix) and all(k in timing for k in ['tt','tinv','tsu','tcq','thold'])):return
    if re.search('写入.{0,3}1|重叠时间|时钟偏差|非理想|实际关断|体效应|驱动电阻',s):return
    vdd,vtn,vtp,sn,sp=[number(write,k,'v',True) for k in ['vdd','vtn','vtp','vdsatn','vdsatp']]
    kn=number(write,r"k'\s*n|un\s*cox",'ua',True)
    kp=number(write,r"k'\s*p|up\s*cox",'ua',True)
    if None in (vdd,vtn,vtp,sn,sp,kn,kp) or min(vdd,sn,sp,kn,kp)<=0:return
    a=vdd/2;d=vdd/4
    un=vdd-d-vtn;up=vdd-a-vtp
    jn=kn*sn*(un-sn/2);jp=kp*sp*(up-sp/2)
    if min(jn,jp)<=0:return
    bound=jp/jn
    e=Work(locals())
    e.text(r'**② 写零竞争**　传输管 A 和前驱下拉串联，反馈 PMOS B 上拉。按课程临界近似，假设两只串联 N 管尺寸相同，忽略体效应与沟长调制。')
    e.eq(r'a=V_{DD}/2','@vdd/2',a,'V')
    e.eq(r'd=a/2=V_{DD}/4','@vdd/4',d,'V')
    e.text(r'按题意用速度饱和近似，P 管取幅值。令 $S_i=(W/L)_i$，把电流除以各自宽长比。')
    e.eq(r"J_n=\frac{I_A}{S_A}=k'_n V_{DSATn}(V_{DD}-d-V_{Tn}-V_{DSATn}/2)",
         r'@kn\times @sn(@vdd-@d-@vtn-@sn/2)',jn,r'\mu A',split=True)
    e.eq(r"J_p=\frac{|I_B|}{S_B}=|k'_pV_{DSATp}|(V_{DD}-a-|V_{Tp}|-|V_{DSATp}|/2)",
         r'@kp\times @sp(@vdd-@a-@vtp-@sp/2)',jp,r'\mu A',split=True)
    e.eq(r'I_A>|I_B|\Longrightarrow\frac{S_A}{S_B}>\frac{J_p}{J_n}',r'\frac{@jp}{@jn}',bound)
    e.text('等号为临界值。需向上留裕量。该比值取决于中点电压假设。')
    if up<sp:
        e.text(r'若改按过驱动分段，P 管的过驱动小于速度饱和电压。保持上述 N 管估算，仅改用 P 管夹断式时，另一参考值为')
        e.eq(r"\frac{|k'_p|(V_{DD}-a-|V_{Tp}|)^2}{2J_n}",r'\frac{@kp(@vdd-@a-@vtp)^2}{2\times @jn}',kp*up**2/(2*jn))
    e.text(r'**③ 传输管固定时**　削弱反馈上拉。若反馈 P 管已是最小宽度，可增加其沟长 $L_B$，再核对保持稳定性和恢复时间。')
    e.math(r'\frac{W_A L_B}{L_A W_B}>\frac{J_p}{J_n}\quad\Longrightarrow\quad L_B>\frac{J_p}{J_n}\frac{L_AW_B}{W_A}')
    e.text('**④ 理想时序**　触发沿前数据经过主级传输管和一个反相器。沿后经从级传输管和一个反相器到达输出。假定两相时钟不重叠且主级立即隔离。')
    e.math(r't_{su}=t_T+t_{INV},\qquad t_{cq}=t_T+t_{INV},\qquad t_{hold}=0')
    return e.done(f'② 按课上近似，假设前驱和传输管同尺寸，a=VDD/2={a:g} V，d=VDD/4={d:g} V。'
        f'写零要求 IA>|IB|，故 (W/L)A/(W/L)B > {jp:g}/{jn:g} ≈ {bound:.6g}。'
        '\n③ 传输管固定且反馈 P 管已取最小宽度，可增加反馈 PMOS 沟长，削弱上拉。'
        '\n④ 主、从各经过一只传输管与一个反相器。理想无重叠时 tsu=tT+tINV，tcq=tT+tINV，thold=0。')

def course_variant(q):
    """改写的文字题按符号与小问绑定，不引用原题的数值或图。"""
    s=norm(q)
    def read(k,u='',t=None):return number(s if t is None else t,k,u)
    def result(tool,title,steps,count):
        return {tool:dict(tool=tool,title=title,origin='按本题数据复算',ref='',steps=str(steps),
                          latex=steps.latex,params={},covers=count)}
    if '反相器' in s and 'vdsat' in s and 'tphl' in s and '噪声' in s:
        parts=re.split(r'(?:\(\s*[1-9]\s*\)|(?:^|\n)\s*[1-9][)、])',s)
        if len(parts)!=4:return {}
        head,p1,p2,p3=parts
        if not (re.search(r'(?:忽略|不计).*调制',p1) and re.search(r'ln\s*=\s*lp|沟长相同|等沟长',head)
                and 'vm' in p1 and 'vm' in p2 and 'tphl' in p3):return {}
        if re.search('按工作区|分段|夹断|考虑沟长|计入调制|保留调制',s):return {}
        values=[read('vtn','v',head),read('vdsatn','v',head),read(r"un\s*cox|k\s*'\s*n",'ua',head),
                read('vtp','v',head),read('vdsatp','v',head),read(r"up\s*cox|k\s*'\s*p",'ua',head),
                read('vdd','v',head),read('vm','v',p1),read(r'wn\s*/\s*ln|\(w\s*/\s*l\)n','',p2),
                read(r'wp\s*/\s*lp|\(w\s*/\s*l\)p','',p2),read('lambdan','lambda',p2),read('lambdap','lambda',p2),
                read('wn','um',p3),read('ln','um',p3),*[read(k,'ff',p3) for k in ('cdp','cdn','cgn','cgp','cw')]]
        if None in values or any(abs(x)>1e12 for x in values):return {}
        return result('worksheet_10','反相器的尺寸比、噪声容限与下拉延时',inverter(*values),3)
    if ('总线' in s and re.search(r'elmore|一阶矩',s) and re.search(r'边缘|耦合电容|线间',s)
            and re.search(r'三根|3\s*bit|三条|两侧|常用对数|log10',s)
            and not re.search(r'自然对数|\bln\b|平板|负载|驱动电阻|输出电阻|末端|终端|阻抗|\brs\s*=',s)):
        args=[read(k,'um') for k in ('w|线宽','s|间距','h|离地高度','t|线厚')]
        args.extend([read('epsr|相对介电常数'),read('rho|电阻率','rho'),read('l|线长','um')])
        if None in args:return {}
        args[-1]/=1000
        z=bus(*args)
        return result('worksheet_15','三线总线的对地、耦合电容与 Elmore 延时',z,4)
    return {}

class Variations:
    def __init__(self,book,stems):
        self.patterns=[]
        for n in LABELS:
            for stem in (book.questions[n],stems[f'Q{n:02}']):
                if rx:=compile_question(n,stem):self.patterns.append((n,rx))
    def try_solve(self,q):
        if len(q)<24:return {}
        s=clean(q)
        for n,rx in self.patterns:
            if m:=rx.fullmatch(s):
                try:
                    a=list(map(float,m.groups()))
                    if any(not math.isfinite(t) or abs(t)>1e12 for t in a):return {}
                    return compute(n,a,q)
                except (ValueError,ArithmeticError,TypeError):return {}
        try:return course_variant(q)
        except (ValueError,ArithmeticError,TypeError):return {}
