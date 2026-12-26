"""课程手算模型。表单、JSON 工具、离线变式使用同一套计算。"""
import inspect,math,re,itertools,json
from math import log,sqrt,pi,prod,ceil,log2
from equations import (Work,number,factor,join_nums,noise,V,UA,FF,PS,NS,UM,UA2,KOHM,FFM,RUM)
from equations import junction_geometry,junction_side,junction_bias,overlap
TOOLS={}
def tool(id,title,ref,labels):
    def attach(fn):
        params=inspect.signature(fn).parameters
        parts=labels.split()
        assert len(parts)==len(params),(id,parts,params)
        TOOLS[id]=dict(title=title,ref=ref,fields=[dict(name=k,label=l,default=p.default) for l,(k,p) in zip(parts,params.items())],run=fn)
        return fn
    return attach
def schema():
    return {k:{q:v for q,v in val.items() if q!='run'} for k,val in TOOLS.items()}
def check(ok,msg='请检查输入范围、单位和正负号'):
    if not ok: raise ValueError(msg)
def pos(*v):check(min(v)>0,'尺寸、时间常数和比例须大于 0')
def nums(s):
    a=[float(i) for i in re.split('[,，、\\s]+',s.strip()) if i]
    check(0<len(a)<=100 and all(math.isfinite(i) and abs(i)<=1e10 for i in a),'请输入逗号分隔的有限数字')
    return a
def solve(id,values=None):
    check(id in TOOLS,'未知计算工具')
    spec=TOOLS[id]
    v=values or {}
    check(isinstance(v,dict) and not set(v).difference(i['name'] for i in spec['fields']),'参数名错误')
    kw={}
    for f in spec['fields']:
        k=f['name']; d=f['default']; x=v.get(k,d)
        if isinstance(d,str):
            check(isinstance(x,str) and len(x)<1000,'请输入简短文本')
            kw[k]=x.strip()
        else:
            x=float(x)
            check(math.isfinite(x) and abs(x)<=1e12)
            if isinstance(d,int):
                check(x==int(x),'位数、级数、模式等字段请填整数')
                x=int(x)
            kw[k]=x
    steps=spec['run'](**kw)
    check(not re.search(r'\b(?:nan|inf)\b',steps,re.I),'结果超出范围，检查参数')
    return dict(tool=id,title=spec['title'],ref=spec['ref'],params=kw,steps=str(steps),latex=steps.latex)

@tool('die','裸片良率与单件成本','1.14-16','晶圆成本 毛片数 面积mm² 缺陷数/cm² 聚集参数α 单片测试封装费 终测良率 固定投入 产量')
def die(wafer=3000.,gross=500,area=100.,density=.2,alpha=3.,pack=2.,final_yield=.95,nre=100000.,volume=100000):
    pos(wafer,gross,area,alpha,final_yield,volume);check(final_yield<=1 and min(density,pack,nre)>=0)
    a=area/100;y=(1+density*a/alpha)**(-alpha);d=wafer/(gross*y)
    e=Work(locals())
    e.text('面积先换为平方厘米。各项费用采用输入时的同一货币单位。')
    e.eq(r'A=\frac{A_{\rm mm^2}}{100}',r'\frac{@area}{100}',a,'cm^2',exact=True)
    e.eq(r'Y=\left(1+\frac{D A}{\alpha}\right)^{-\alpha}',r'\left(1+\frac{@density\times @a}{@alpha}\right)^{-@alpha}',y)
    e.eq(r'N_{\rm good}=N_{\rm gross}Y',r'@gross\times @y',gross*y)
    e.eq(r'C_{\rm die}=\frac{C_{\rm wafer}}{N_{\rm gross}Y}',r'\frac{@wafer}{@gross\times @y}',d)
    e.eq(r'C_{\rm unit}=\frac{C_{\rm die}+C_{\rm pack}}{Y_{\rm final}}+\frac{\mathrm{NRE}}{N}',
         r'\frac{@d+@pack}{@final_yield}+\frac{@nre}{@volume}',(d+pack)/final_yield+nre/volume)
    return e.done(f'A={a:g} cm²。Y=(1+D·A/α)^(−α)={y:.6g}，每片晶圆预计有 {gross*y:.6g} 颗合格裸片。\n裸片成本={wafer:g}/({gross}×{y:.6g})={d:.6g}。含测试封装后除以终测良率，再加 NRE/产量={nre/volume:g}，每件合计 {(d+pack)/final_yield+nre/volume:.6g}。')
@tool('rc','一阶 RC 任意两电平间隔','1.28-29','电阻kΩ 电容fF 起点占比0~1 终点占比0~1')
def rc(r=10.,c=5.,a=.2,b=.8):
    pos(r,c);check(0<=a<=1 and 0<=b<=1 and a!=b,'请填两个不同的电平占比')
    check(b not in (0,1),'指数响应只在无穷远达到目标电源轨')
    ratio=(1-a)/(1-b) if a<b else a/b
    eq='(1−a)/(1−b)' if a<b else 'a/b'
    e=Work(locals())
    e.text(r'令 $x=V_{out}/V_{DD}$，起点为 $a$，终点为 $b$。$\mathrm{k\Omega}\cdot\mathrm{fF}=\mathrm{ps}$。')
    e.eq(r'\tau=RC',r'@r\times @c',r*c,PS,exact=True)
    if a<b:
        e.text('上升阶跃，解出到达任一电平的时间。')
        e.math(r'x=1-e^{-t/\tau}\quad\Rightarrow\quad t(x)=-\tau\ln(1-x)')
        e.math(r'\Delta t=t(b)-t(a)=RC\ln\frac{1-a}{1-b}=RC\ln\frac{1-@a}{1-@b}')
    else:
        e.text('下降阶跃，解出到达任一电平的时间。')
        e.math(r'x=e^{-t/\tau}\quad\Rightarrow\quad t(x)=-\tau\ln x')
        e.math(r'\Delta t=t(b)-t(a)=RC\ln\frac{a}{b}=RC\ln\frac{@a}{@b}')
    e.math(r'\Delta t=RC\ln(@ratio)\approx @coef\,RC',coef=log(ratio))
    e.eq(r'\Delta t',r'@r\times @c\times\ln(@ratio)',r*c*log(ratio),PS)
    e.text('另算完整阶跃到达半幅的时间。')
    e.eq(r't_{50\%}=RC\ln 2',r'@r\times @c\times\ln2',r*c*log(2),PS)
    return e.done(f'输出{"上升" if a<b else "下降"}，取距终值的差之比。Δt=RC ln({eq})=RC ln({ratio:.7g})≈{log(ratio):.7g}RC。\nτ=RC={r*c:.7g} ps，kΩ×fF=ps。代入 Δt={r*c*log(ratio):.7g} ps。完整阶跃的半幅时间为 {r*c*log(2):.7g} ps。')
@tool('margin','噪声容限与最小摆幅','1.19-24','VOH伏 VOL伏 VIH伏 VIL伏 固定噪声V 比例噪声系数')
def margin(voh=2.5,vol=.1,vih=1.6,vil=.7,fixed=.1,g=.2):
    check(voh>vol and vih>=vil and min(fixed,g)>=0)
    h=voh-vih;l=vil-vol;n=fixed+g*(voh-vol)
    m=(f'Vsw≥2F/(1−2g)={2*fixed/(1-2*g):.6g} V' if g<.5 else '没有可行的正摆幅' if g>.5 or fixed>0 else '恰好取等，无余量')
    e=Work(locals())
    e.eq(r'NM_H=V_{OH}-V_{IH}','@voh-@vih',h,V,exact=True)
    e.eq(r'NM_L=V_{IL}-V_{OL}','@vil-@vol',l,V,exact=True)
    e.eq(r'V_{\rm noise}=F+g(V_{OH}-V_{OL})','@fixed+@g(@voh-@vol)',n,V)
    e.eq(r'M=\min(NM_H,NM_L)-V_{\rm noise}',r'\min(@h,@l)-@n',min(h,l)-n,V)
    e.text('再假设理想对称门，两侧各能容忍半个摆幅。')
    e.math(r'\frac{V_{sw}}2\ge F+gV_{sw}\quad\Rightarrow\quad(1/2-@g)V_{sw}\ge @fixed')
    if g<.5:e.eq(r'V_{sw}\ge\frac{2F}{1-2g}',r'\frac{2\times @fixed}{1-2\times @g}',2*fixed/(1-2*g),V)
    else:e.text(m+'。')
    return e.done(f'NMH=VOH−VIH={h:.5g} V，NML=VIL−VOL={l:.5g} V。最薄弱侧减去噪声 {n:.5g} V 后余量 {min(h,l)-n:.6g} V。\n另假设理想对称门、两侧各能容忍半摆幅，则 (1/2−g)Vsw≥F，{m}。')
def branch(u,v,s):
    if u<=0:return '截止',0.,0.
    m=min(u,v,s)
    return ('线性区' if v<min(s,u) else '速度饱和' if s<u else '夹断饱和'),m,(u-.5*m)*m
@tool('mos','MOS 工作区与电流幅值','2.24-26','VGS或VSG伏 VDS或VSD伏 阈值幅值V 速度饱和电压幅值V k′幅值μA/V² W/L λ幅值1/V')
def mos(vg=1.25,vd=1.25,vt=.4,vsat=.63,k=115.,size=2.,lam=.06):
    check(min(vd,vt,lam)>=0);pos(vsat,k,size)
    u=vg-vt;reg,m,b=branch(u,vd,vsat)
    e=Work(locals())
    e.text(r'NMOS 用 $V_{GS},V_{DS}$。PMOS 改用 $V_{SG},V_{SD}$，阈值、工艺系数和调制系数均取幅值。')
    e.eq(r'U=V_{GS}-V_T','@vg-@vt',u,V)
    if u<=0:
        e.text('过驱动不为正，理想截止，忽略亚阈值漏电。')
        e.math(r'|I_D|=0\,\mathrm{\mu A}')
    else:
        e.eq(r'm=\min(U,V_{DS},V_{DSAT})',r'\min(@u,@vd,@vsat)',m,V)
        e.text('工作区为'+reg+'。')
        e.eq(r"|I_D|=k'\frac WL m\left(U-\frac m2\right)(1+\lambda V_{DS})",
             r'@k\times @size\times @m(@u-@m/2)(1+@lam\times @vd)',k*size*b*(1+lam*vd),UA,split=True)
    return e.done(f'PMOS 按 VSG、VSD 正幅值。过驱动 U={vg:g}−{vt:g}={u:.6g} V，{reg}。\n'+('理想关断，I=0。未计亚阈值漏电。' if u<=0 else f'm=min(U,VDS,VDSAT)={m:g} V。|I|=k′(W/L)m(U−m/2)(1+λVDS)={k*size*b*(1+lam*vd):.7g} μA。'))
def currents(x,vdd,vtn,vtp,sn,sp,kn,kp,ln,lp):
    rn,mn,bn=branch(x-vtn,x,sn);rp,mp,bp=branch(vdd-x-vtp,vdd-x,sp)
    return rn,rp,mn,mp,kn*bn*(1+ln*x),kp*bp*(1+lp*(vdd-x))
def switch_work(values,x,unit_size):
    e=Work(values)
    e.values['X']=x
    e.text(r'通用分段模型。$V_{in}=V_{out}=V_M$，令 $S_i=(W/L)_i$。P 管各参数取幅值，用过驱动、漏源电压及速度饱和电压中的最小值。')
    e.math(r'U_n=V_M-V_{Tn},\qquad U_p=V_{DD}-V_M-|V_{Tp}|')
    e.math(r'm_n=\min(U_n,V_M,V_{DSATn}),\quad m_p=\min(U_p,V_{DD}-V_M,|V_{DSATp}|)')
    e.math(r"J_n=k'_n m_n\left(U_n-\frac{m_n}{2}\right)(1+\lambda_n V_M)")
    e.math(r"J_p=|k'_p|m_p\left(U_p-\frac{m_p}{2}\right)(1+|\lambda_p|(V_{DD}-V_M))")
    e.math(r'I_n=S_n J_n=|I_p|=S_p J_p')
    if unit_size:
        e.text('先分别求单位宽长比的电流，再由电流相等解尺寸比。')
    else:
        e.text(r'以 $V_{Tn}$ 和 $V_{DD}-|V_{Tp}|$ 为上下边界，二分求根。若 $I_n>|I_p|$ 则减小上界，否则增大下界。')
        e.math(r'V_M\in[@vtn,@vdd-@vtp]\,\mathrm V\quad\Rightarrow\quad V_M\approx @X\,\mathrm V')
    e.eq(r'm_n',r'\min(@X-@vtn,@X,@sn)',values['m'],V)
    e.eq(r'm_p',r'\min(@vdd-@X-@vtp,@vdd-@X,@sp)',values['n'],V)
    e.text('N 管为'+values['rn']+'，P 管为'+values['rp']+'。')
    e.eq('J_n' if unit_size else 'I_n=S_nJ_n',('' if unit_size else r'@wn\times ')+
         r'@kn\times @m(@X-@vtn-@m/2)(1+@ln\times @X)',values['a'],UA,split=True)
    e.eq('J_p' if unit_size else '|I_p|=S_pJ_p',('' if unit_size else r'@wp\times ')+
         r'@kp\times @n(@vdd-@X-@vtp-@n/2)[1+@lp(@vdd-@X)]',values['b'],UA,split=True)
    return e
@tool('ratio','给定反相器 VM 求尺寸比','5.8-10','VDD伏 目标VM伏 VTn伏 |VTp|伏 VDSATn伏 |VDSATp|伏 k′nμA/V² |k′p|μA/V² λn |λp|')
def ratio(vdd=2.5,vm=1.25,vtn=.4,vtp=.4,sn=.63,sp=1.,kn=115.,kp=30.,ln=0.,lp=0.):
    pos(sn,sp,kn,kp);check(min(vtn,vtp,ln,lp)>=0 and vtn<vm<vdd-vtp,'目标点需要两管均导通')
    rn,rp,m,n,a,b=currents(vm,vdd,vtn,vtp,sn,sp,kn,kp,ln,lp)
    e=switch_work(locals(),vm,True)
    e.math(r"\frac{(W/L)_p}{(W/L)_n}=\frac{k'_n m_n (U_n-m_n/2)(1+\lambda_n V_M)}{|k'_p|m_p (U_p-m_p/2)[1+|\lambda_p|(V_{DD}-V_M)]}")
    e.math(r'=\frac{@kn\times @m(@vm-@vtn-@m/2)(1+@ln\times @vm)}{@kp\times @n(@vdd-@vm-@vtp-@n/2)[1+@lp(@vdd-@vm)]}')
    e.eq(r'=\frac{J_n}{J_p}',r'\frac{@a}{@b}',a/b)
    e.text(r'仅在 $L_n=L_p$ 时，此比值也等于 $W_p/W_n$。')
    return e.done(f'Vin=Vout=VM。NMOS {rn}，m={m:.6g} V。PMOS {rp}，m={n:.6g} V。\n单位宽长比的电流分别为 {a:.7g} 和 {b:.7g} μA。令电流幅值相等，(Wp/Lp)/(Wn/Ln)={a/b:.7g}。沟长相同时才直接等于 Wp/Wn。')
@tool('vm','求 VM、切线斜率与近似噪声容限','5.7-13','VDD伏 (W/L)n (W/L)p VTn伏 |VTp|伏 VDSATn伏 |VDSATp|伏 k′nμA/V² |k′p|μA/V² λn |λp|')
def vm(vdd=2.5,wn=2.,wp=3.,vtn=.4,vtp=.4,sn=.63,sp=1.,kn=115.,kp=30.,ln=.06,lp=.1):
    pos(sn,sp,kn,kp,wn,wp);check(min(vtn,vtp,ln,lp)>=0 and vdd>vtn+vtp,'该模型需要 VDD 大于两阈值幅值之和')
    lo=vtn;hi=vdd-vtp
    for _ in range(75):
        x=(lo+hi)/2
        rn,rp,m,n,a,b=currents(x,vdd,vtn,vtp,sn,sp,kn*wn,kp*wp,ln,lp)
        if a>b:hi=x
        else:lo=x
    msg=f'在 VTn 和 VDD−|VTp| 间二分求 In−|Ip|=0，VM={x:.7g} V，电流约 {a:.7g} μA。N 管{rn}，P 管{rp}。\n'
    den=ln*a/(1+ln*x)+lp*b/(1+lp*(vdd-x))
    e=switch_work(locals(),x,False)
    e.eq(r'g_o=\frac{\lambda_n I_n}{1+\lambda_n V_M}+\frac{|\lambda_p I_p|}{1+|\lambda_p|(V_{DD}-V_M)}',
         r'\frac{@ln\times @a}{1+@ln\times @x}+\frac{@lp\times @b}{1+@lp(@vdd-@x)}',den,r'\mu S')
    if den==0:
        note='该模型两管饱和时输出电导为零，不能用有限斜率近似 VIL 和 VIH。'
        e.text(note)
        return e.done(msg+note)
    g=-(kn*wn*m*(1+ln*x)+kp*wp*n*(1+lp*(vdd-x)))/den
    l=x+(vdd-x)/g;h=x-x/g
    gn=kn*wn*m*(1+ln*x);gp=kp*wp*n*(1+lp*(vdd-x))
    e.eq(r"g_{mn}=k'_n S_n m_n(1+\lambda_n V_M)",r'@kn\times @wn\times @m(1+@ln\times @x)',gn,r'\mu S')
    e.eq(r"g_{mp}=|k'_p|S_p m_p[1+|\lambda_p|(V_{DD}-V_M)]",r'@kp\times @wp\times @n[1+@lp(@vdd-@x)]',gp,r'\mu S')
    e.eq(r'g=-\frac{g_{mn}+g_{mp}}{g_o}',r'-\frac{@gn+@gp}{@den}',g,gn=gn,gp=gp)
    noise(e,x,g,h,l,vdd)
    e.text('这是分段直线近似，精确边界需另求斜率为 −1 的两点。')
    return e.done(msg+f'g=−(gmn+gmp)/(gon+gop)={g:.7g}。取 VOH=VDD、VOL=0，过 VM 的切线交两电源轨，VIL≈{l:.7g} V、VIH≈{h:.7g} V。\nNML≈{l:.7g} V，NMH≈{vdd-h:.7g} V。这里用分段直线近似，精确边界需另求斜率 −1 两点。')
@tool('junction','底板、侧壁与覆盖电容','2.31-35','Wμm Lsμm xjμm xdμm tox纳米 ND指数(10²⁰填20) NA指数(10¹⁶填16) 侧壁NA指数(10¹⁹填19) 反偏V ni实际值/cm³ εsi相对值')
def junction(w=10.,ls=5.,xj=.4,xd=.25,tox=20.,nd_exp=20.,na_exp=16.,side_exp=19.,vr=5.,ni=1.5e10,er=11.7):
    pos(w,ls,tox,ni,er);check(min(xj,xd,vr)>=0 and all(10<=n<=23 for n in (nd_exp,na_exp,side_exp)))
    nd=10**nd_exp
    def calc(e,area):
        na=10**e;phi=.02585*log(na*nd/ni**2);pos(phi)
        cj=sqrt(1.602e-19*er*8.854e-12*1e6*na*nd/(2*(na+nd)*(vr+phi)))
        return phi,cj*area*1e3
    p,a=calc(na_exp,w*ls);q,b=calc(side_exp,xj*(w+2*ls))
    e=Work(locals())
    junction_geometry(e,w,ls,xj,ni,.02585,er,1.602e-19)
    sides=[junction_side(e,idx,phi,10**exp,nd,ni,.02585,1.602e-19,er) for idx,phi,exp in [('b',p,na_exp),('s',q,side_exp)]]
    junction_bias(e,vr,sides,[w*ls,xj*(w+2*ls)],[a,b])
    e.math(r't_{ox}=@tox\times 10^{-9}\,\mathrm m')
    overlap(e,3.5e-11,tox*1e-9,w,xd)
    return e.done(f'300 K 突变结，浓度从 cm⁻³ 换至 m⁻³ 乘 10⁶。底板 WLs={w*ls:g} μm²，侧壁 xj(W+2Ls)={xj*(w+2*ls):g} μm²，内建电势各 {p:.5g}、{q:.5g} V。\nC=A√[qεsi·NA·ND/(2(NA+ND)(φ+VR))]。合计 {a:.5g}+{b:.5g}={a+b:.6g} fF。\n另取 εox=3.5×10⁻¹¹ F/m，单侧重叠电容 εox·W·xd/tox={35*w*xd/tox:.6g} fF。')
@tool('wire','总线耦合与分布 RC 延时','4.18-29','对地fF/μm 每侧互耦fF/μm 左邻变化/本线变化 右邻变化/本线变化 线阻Ω/μm 线长μm 驱动Ω 末端负载fF')
def wire(cg=.23416,cc=.03055,left=-1.,right=-1.,r=.1125,length=1000.,rs=0.,cl=0.):
    pos(length);check(min(cg,cc,r,rs,cl)>=0)
    c=cg+(2-left-right)*cc;pos(c)
    cw=c*length;rw=r*length
    e_value=(rs*(cw+cl)+rw*(cw/2+cl))*.001
    e=Work(locals())
    e.text('按相同时间窗内的电压变化折算两侧密勒系数。')
    e.math(r'm_i=1-\frac{\Delta V_i}{\Delta V},\qquad m_L=1-@left,\quad m_R=1-@right')
    e.eq(r'c_T=c_g+(m_L+m_R)c_c',r'@cg+[(1-@left)+(1-@right)]\times @cc',c,FFM)
    e.eq(r'R_w=rL',r'@r\times @length',rw,r'\Omega')
    e.eq(r'C_w=c_T L',r'@c\times @length',cw,FF)
    e.text(r'均匀分布线取一阶矩。$\Omega\cdot\mathrm{fF}=10^{-3}\,\mathrm{ps}$。')
    e.eq(r'\tau_E=R_s(C_w+C_L)+R_w(C_w/2+C_L)',r'[@rs(@cw+@cl)+@rw(@cw/2+@cl)]10^{-3}',e_value,PS,split=True)
    if cl==0:
        e.text('末端无外接负载，再按分布线近似计算半幅延时。')
        e.eq(r't_{50\%}\simeq(0.69 R_s+0.38 R_w)C_w',r'(0.69\times @rs+0.38\times @rw)\times @cw\times10^{-3}',(.69*rs+.38*rw)*cw*.001,PS)
    else:e.text('存在末端外接负载，不宜直接套用裸线半幅延时。')
    return e.done(f'同时间窗等效。cT=cg+[(1−左)+(1−右)]cc={c:.7g} fF/μm。Rw={rw:.7g} Ω，Cw={cw:.7g} fF。\nElmore 一阶矩=Rs(Cw+CL)+Rw(Cw/2+CL)={e_value:.7g} ps。'+(f'无末端负载的半幅延时另为 0.69RsCw+0.38RwCw≈{(.69*rs+.38*rw)*cw*.001:.7g} ps。' if cl==0 else '有末端负载，不能直接套裸线 0.38RC。'))
@tool('tree','任意 RC 树的 Elmore 延时','4.18-19','各节点父编号从根0起 各入边电阻kΩ 各节点电容fF 目标节点编号')
def tree(parents='0,1,1,3,3',res='1,2,3,4,5',caps='2,2,2,2,2',node=5):
    p,r,c=map(nums,(parents,res,caps));n=len(p)
    check(len(r)==len(c)==n and all(t.is_integer() and 0<=t<i for i,t in enumerate(p,1)) and 1<=node<=n and min(r+c)>=0,'每节点一组参数。节点从 1 起编号，父编号要小于子编号，根为 0')
    down=[0]+c[:]
    for i in range(n,0,-1):down[int(p[i-1])]+=down[i]
    eq=[];v=0;path=[]
    while node:
        path.append(node)
        eq.append(f'{r[node-1]:g}×{down[node]:g}');v+=r[node-1]*down[node];node=int(p[node-1])
    e=Work(locals())
    e.text(r'从根节点 0 追到目标节点。每条路径电阻都要驱动下游整棵子树，包含旁支。')
    e.math(r'C_{\downarrow i}=C_i+\sum_{j:\,\mathrm{parent}(j)=i}C_{\downarrow j}')
    for j in path[::-1]:
        children=[k for k in range(1,n+1) if p[k-1]==j]
        eqn=r'C_{\downarrow '+str(j)+'}=C_{'+str(j)+'}'+''.join(r'+C_{\downarrow '+str(k)+'}' for k in children)
        e.eq(eqn,join_nums([c[j-1]]+[down[k] for k in children],'+'),down[j],FF,exact=True)
    e.math(r'\tau_E=\sum_{i\in \mathrm{path}}R_i C_{\downarrow i}='+'+'.join('R_{'+str(j)+r'}C_{\downarrow '+str(j)+'}' for j in path[::-1]))
    e.eq(r'\tau_E','+'.join(join_nums([r[j-1],down[j]]) for j in path[::-1]),v,PS)
    e.text(r'换算关系为 $\mathrm{k\Omega}\cdot\mathrm{fF}=\mathrm{ps}$。')
    return e.done('仅取根到目标的电阻，每个乘整棵下游子树的电容，包含旁支。\nτE='+' + '.join(eq[::-1])+f' = {v:.7g} ps。')
@tool('chain','反相器链等比尺寸和最佳级数','5.28-32','总扇出F γ 本征空载tp0(ps) 当前级数N 允许奇偶0任意1奇2偶 已知N级优化后单级tp1(ps，非零优先)')
def chain(f=1000.,gamma=1.,tp0=70/11,n=3,parity=0,tp1=0.):
    pos(f,gamma);check(1<=n<=60 and parity in (0,1,2) and min(tp1,tp0)>=0)
    if tp1>0:
        tp0=tp1/(1+f**(1/n)/gamma)
        note=f'按有载单级 tp1={tp1:g} ps 反推，忽略本征输入框。tp0=tp1/(1+F^(1/N)/γ)={tp0:.7g} ps。\n'
    else:
        pos(tp0)
        note=f'采用本征 tp0={tp0:.7g} ps。若已知带载单级延时，请改填 tp1。\n'
    def delay(j):return j*tp0*(1+f**(1/j)/gamma)
    ns=sorted([j for j in range(1,65) if not parity or j%2==parity%2],key=delay)
    e=Work(locals())
    e.text('固定级数下，尺寸按等比递增，各级的扇出相同。')
    e.eq(r'f=F^{1/N}',r'@f^{1/@n}',f**(1/n))
    e.math(r'S_i/S_1=f^{i-1},\quad (S_i/S_1)_{i=1}^N=('+join_nums([f**(i/n) for i in range(n)],r',\,')+')')
    if tp1>0:
        e.text('使用给定的带载单级延时反推空载延时。')
        e.eq(r't_{p0}=\frac{t_{p1}}{1+f/\gamma}',r'\frac{@tp1}{1+@f^{1/@n}/@gamma}',tp0,PS)
    else:e.math(r't_{p0}=@tp0\,\mathrm{ps}')
    e.eq(r't_p(N)=N t_{p0}(1+F^{1/N}/\gamma)',r'@n\times @tp0(1+@f^{1/@n}/@gamma)',delay(n),PS)
    e.text('在 1 至 64 级中比较'+['所有','奇数','偶数'][parity]+'级数。按延时从小到大列出前三种。')
    for j in ns[:3]:
        e.eq(r't_p(@j)',r'@j\times @tp0(1+@f^{1/@j}/@gamma)',delay(j),PS,j=j)
    best=ns[0]
    e.math(r'N_{\rm opt}=@best,\quad\Delta N=N_{\rm opt}-N=@best-@n='+str(best-n),best=best)
    e.math(r'f_{\rm opt}=@f^{1/@best}\approx @h',best=best,h=f**(1/best))
    e.math(r'S_i/S_1=F^{(i-1)/N_{\rm opt}}\quad\Rightarrow\quad ('+join_nums([f**(i/best) for i in range(best)],',')+')')
    return e.done(note+f'固定 {n} 级时，每级扇出 F^(1/N)={f**(1/n):.7g}。相对尺寸 '+', '.join(f'{f**(i/n):.5g}' for i in range(n))+f'。总延时 {delay(n):.7g} ps。\n按 N·tp0·(1+F^(1/N)/γ) 比较允许的 1–64 级，前三项为 '+ '，'.join(f'{i} 级 {delay(i):.7g} ps' for i in ns[:3])+f'。最佳总级数 {ns[0]}，相对现有级数变化 {ns[0]-n:+d}。')
@tool('effort','路径努力、最优门努力与倒推尺寸','6.17-20','逐级g可填分数 逐级b或统一值 首级输入fF 末端输出fF')
def effort(g='1,4/3,7/3,4/3,1,5/3',b='1,3,1,4,1,1',cin=6.,cout=200.):
    from fractions import Fraction
    a=[float(Fraction(t)) for t in re.split('[,，、\\s]+',g) if t]
    z=nums(b);n=len(a)
    if len(z)==1:z*=n
    check(1<=n<=50 and len(z)==n and min(z)>=1,'g 和 b 按路径顺序逐级填写，b 至少为 1')
    pos(cin,cout,*a)
    G=prod(a);B=prod(z);H=G*B*cout/cin;pos(H);h=H**(1/n);cs=[cout]
    for x,y in zip(a[::-1],z[::-1]):cs.append(cs[-1]*x*y/h)
    e=Work(locals())
    e.text('总路径努力采用课件符号。分支比为总负载除以路径上的负载，旁支不计入级数。')
    gr=[Fraction(t) for t in re.split('[,，、\\s]+',g) if t]
    gs=[r'\frac{'+str(t.numerator)+'}{'+str(t.denominator)+'}' if t.denominator!=1 else str(t) for t in gr]
    e.eq(r'G=\prod_{i=1}^N g_i',r'\times '.join(gs),G)
    e.eq(r'B=\prod_{i=1}^N b_i',join_nums(z),B)
    e.eq(r'F=\frac{C_{out}}{C_{in}}',r'\frac{@cout}{@cin}',cout/cin)
    e.eq(r'H=GFB',r'@G\times\frac{@cout}{@cin}\times @B',H,digits=8)
    e.text('假定尺寸连续可调、分支比固定。各级努力的乘积已定，等努力时总延时最小。')
    e.eq(r'h=H^{1/N}',r'@H^{1/@n}',h)
    e.math(r'C_{N+1}=C_{out},\qquad h=g_ib_i\frac{C_{i+1}}{C_i}\quad\Rightarrow\quad C_i=\frac{g_ib_iC_{i+1}}h')
    for i in range(n,0,-1):
        e.eq('C_{'+str(i)+'}',r'\frac{'+gs[i-1]+r'\times @branch\times @nextC}{@h}',cs[n+1-i],FF,branch=z[i-1],nextC=cs[n-i])
    e.text('最后倒推到首级的电容应与题设一致。')
    return e.done(f'按课件记号 G=∏g={G:.7g}，B=∏b={B:.7g}，F=Cout/Cin={cout/cin:.7g}。\n总路径努力 H=GFB={H:.8g}。{n} 级最优 h=H^(1/N)={h:.7g}。令各级 Cin_i=g_i·b_i·C下一端/h，沿输入到输出的门输入电容为 '+', '.join(f'{x:.6g}' for x in cs[:0:-1])+' fF。假定尺寸可连续缩放且分支比固定。')
@tool('power','逐节点翻转功耗和能量','5.33-41','电容列表fF 0到1活动率列表 VDD伏 频率MHz 总漏电μA')
def power(caps='5,5,5,5',alpha='0.1,0.1,0.2,0.5',vdd=2.5,mhz=250.,leak=0.):
    c=nums(caps);a=nums(alpha);check(len(a)==len(c) and min(a+c+[vdd,mhz,leak])>=0,'每个电容对应一个非负的每周期充电次数')
    x=sum(i*j for i,j in zip(c,a));energy=x*vdd**2;p=energy*mhz*.001
    e=Work(locals())
    e.text(r'按每周期 $0\to1$ 的充电次数计活动率。用 fF、V 和 MHz，能量单位为 fJ，功率再乘 $10^{-3}$ 得 μW。')
    e.eq(r'C_{\rm eff}=\sum_i\alpha_{01,i}C_i','+'.join(join_nums([ai,ci]) for ai,ci in zip(a,c)),x,FF)
    e.eq(r'E_{\rm cyc}=C_{\rm eff}V_{DD}^2',r'@x\times(@vdd)^2',energy,'fJ')
    e.eq(r'P_{sw}=E_{\rm cyc} f',r'@energy\times @mhz\times10^{-3}',p,r'\mu W')
    e.eq(r'P_{\rm leak}=I_{\rm leak}V_{DD}',r'@leak\times @vdd',leak*vdd,r'\mu W')
    e.eq(r'P=P_{sw}+P_{\rm leak}',r'@p+@pl',p+leak*vdd,r'\mu W',pl=leak*vdd)
    e.text('未计短路功耗。')
    return e.done(f'Σα01·C={x:.7g} fF，每周期电源供能 {energy:.7g} fJ，Psw=Σα01·C·VDD²·f={p:.7g} μW。\n漏电功率 {leak*vdd:.7g} μW，两项合计 {p+leak*vdd:.7g} μW。未计额外短路电流。')
@tool('counter','循环计数器逐位概率及功耗','6.21-24','状态总数M（0~9共10态填10） 每位输入fF 每位输出fF VDD伏 频率MHz')
def counter(mod=10,cin=5.,cout=4.,vdd=2.5,mhz=250.):
    check(2<=mod<=65536 and min(cin,cout,vdd,mhz)>=0)
    rows=[];total=0;counts=[]
    for i in reversed(range((mod-1).bit_length())):
        a=[(k>>i)&1 for k in range(mod)];n=sum(b>t for t,b in zip(a,a[1:]+a[:1]))
        rows.append(f'bit{i}  p1={sum(a)}/{mod}  p0={mod-sum(a)}/{mod}  α01={n}/{mod}')
        counts.append((i,sum(a),n))
        total+=n
    e=Work(locals())
    e.text('顺序从 0 计到 '+str(mod-1)+' 再回到 0，最后一条回绕边也要统计。输入和输出是同一序列的循环移位。')
    e.math(r'p_{1,i}=\frac{N_{1,i}}M,\quad p_{0,i}=1-p_{1,i},\quad\alpha_{01,i}=\frac{N_{0\to1,i}}M,\quad M=@mod')
    def prob(k):return rf'$\frac{{{k}}}{{{mod}}}\approx {number(k/mod,5)}$'
    e.table(['位号','$p_1$','$p_0$',r'$\alpha_{01}$'],[(i,prob(hi),prob(mod-hi),prob(rise)) for i,hi,rise in counts])
    e.eq(r'\alpha_{\Sigma}=\sum_i\alpha_{01,i}',r'\frac{'+join_nums([row[2] for row in counts],'+')+r'}{@mod}',total/mod)
    e.eq(r'C_{\rm eff}=\alpha_\Sigma(C_{in}+C_{out})',r'\frac{@total}{@mod}(@cin+@cout)',total/mod*(cin+cout),FF)
    e.eq(r'P_{\rm dyn}=\sum_i\alpha_{01,i}(C_{in}+C_{out})V_{DD}^2 f',
         r'\frac{@total}{@mod}(@cin+@cout)\times @vdd^2\times @mhz\times10^{-3}',total/mod*(cin+cout)*vdd**2*mhz*.001,r'\mu W',split=True)
    e.text('活动率已按充电次数计，无需再除以 2。未计毛刺、时钟和内部节点。')
    return e.done(f'顺序 0→…→{mod-1}→0，含回绕边。输入输出是同一序列的循环移位。\n'+'\n'.join(rows)+f'\nΣα01={total/mod:.7g}。P=Σα01·(Cin+Cout)VDD²f={total/mod*(cin+cout)*vdd**2*mhz*.001:.7g} μW。未计毛刺、时钟及内部节点。')
@tool('timing','寄存器建立、保持与抖动','7.40-48','tcq最大ns tcq最小ns 逻辑最大ns 逻辑最小ns 建立ns 保持ns 捕获减发射ns 单沿绝对抖动ns 周期ns')
def timing(qmax=4.,qmin=2.,dmax=25.,dmin=5.,setup=1.,hold=1.,skew=0.,jitter=0.,period=30.):
    check(qmax>=qmin>=0 and dmax>=dmin>=0 and jitter>=0);pos(period)
    t=qmax+dmax+setup-skew+2*jitter;h=qmin+dmin-hold-skew-2*jitter
    e=Work(locals())
    e.text(r'$\delta$ 为捕获减发射时钟到达时间。若两沿各有独立的 $\pm J$ 抖动，最坏相对偏移为 $2J$。')
    e.eq(r'T\ge T_{\min}=t_{cq,\max}+d_{\max}+t_{su}-\delta+2J',r'@qmax+@dmax+@setup-@skew+2\times @jitter',t,NS)
    e.eq(r'M_{su}=T-T_{\min}',r'@period-@t',period-t,NS)
    e.eq(r'M_h=t_{cq,\min}+d_{\min}-t_h-\delta-2J',r'@qmin+@dmin-@hold-@skew-2\times @jitter',h,NS)
    if h<0:e.text('保持违例，降频无法解决。')
    elif t<=0:e.text('本路径未给出正的周期下界。')
    else:e.eq(r'f_{\max}=1/T_{\min}',r'\frac{10^3}{@t}',1000/t,'MHz')
    low=qmax+dmax+setup+2*jitter-period;high=qmin+dmin-hold-2*jitter
    e.eq(r'\delta_{\min}=t_{cq,\max}+d_{\max}+t_{su}+2J-T',r'@qmax+@dmax+@setup+2\times @jitter-@period',low,NS)
    e.eq(r'\delta_{\max}=t_{cq,\min}+d_{\min}-t_h-2J',r'@qmin+@dmin-@hold-2\times @jitter',high,NS)
    if low<=high:e.math(r'\delta\in['+number(low)+','+number(high)+r']\,\mathrm{ns}')
    else:e.text('下界高于上界，给定周期下无解。')
    return e.done(f'δ=捕获−发射。各沿独立最坏抖动 ±J 时，T≥tcq,max+dmax+tsu−δ+2J={t:.7g} ns，建立余量 {period-t:.7g} ns。\n保持余量=tcq,min+dmin−thold−δ−2J={h:.7g} ns。'+(f'此路径最高频率上限约 {1000/t:.7g} MHz。' if h>=0 and t>0 else '保持违例，降频无效。' if h<0 else '本路径未给出正的周期下界。')+f'\n固定当前周期，δ 的下界为 {qmax+dmax+setup+2*jitter-period:.7g} ns，上界为 {qmin+dmin-hold-2*jitter:.7g} ns。若下界高于上界则无解。')
@tool('feedback','双向反馈的时钟偏差区间','7.41-45','正向最大ns 正向最小ns 反向最大ns 反向最小ns tcq最大ns tcq最小ns 建立ns 保持ns 指定周期ns')
def feedback(fmax=25.,fmin=5.,rmax=20.,rmin=8.,qmax=4.,qmin=2.,setup=1.,hold=1.,period=30.):
    check(fmax>=fmin>=0 and rmax>=rmin>=0 and qmax>=qmin>=0);pos(period)
    a=qmax+fmax+setup;b=qmax+rmax+setup;l=hold-qmin-rmin;h=qmin+fmin-hold
    out=f'δ=CLK2−CLK1，单位 ns。两方向建立要求 T≥max({a:g}−δ, {b:g}+δ)。保持交集为 [{l:g}, {h:g}]。\n'
    e=Work(locals())
    e.text(r'**① 建立约束**　定义 $\delta=t_{CLK2}-t_{CLK1}$。正向捕获晚 $\delta$，反向捕获早 $\delta$。')
    e.eq(r'A=t_{cq,\max}+d_{12,\max}+t_{su}','@qmax+@fmax+@setup',a,NS)
    e.eq(r'B=t_{cq,\max}+d_{21,\max}+t_{su}','@qmax+@rmax+@setup',b,NS)
    e.math(r'T\ge\max(A-\delta,B+\delta)=\max(@a-\delta,@b+\delta)')
    e.text('**② 保持约束**　两方向分别检查最早到达时间。')
    e.eq(r'\delta\le U=t_{cq,\min}+d_{12,\min}-t_h','@qmin+@fmin-@hold',h,NS)
    e.eq(r'\delta\ge L=t_h-t_{cq,\min}-d_{21,\min}','@hold-@qmin-@rmin',l,NS)
    if l>h:
        e.text('两保持条件冲突，调整周期无效。')
        return e.done(out+'两保持条件冲突，调周期无效。')
    if l<=0<=h:
        e.eq(r'T_{\min}(0)=\max(A,B)',r'\max(@a,@b)',max(a,b),NS)
        if max(a,b)>0:e.eq(r'f_{\max}(0)=1/T_{\min}(0)',r'\frac{10^3}{\max(@a,@b)}',1000/max(a,b),'MHz')
        e.text('若偏差方向未知且只考虑保持时间，取两侧容限中较小者。')
        e.eq(r'|\delta|_{\max,\rm hold}=\min(U,-L)',r'\min(@h,-@l)',min(h,-l),NS)
    else:e.text('零偏差下保持违例，降频无效。')
    x=max(l,min(h,(a-b)/2));t=max(a-x,b+x);lo=max(l,a-period);hi=min(h,period-b)
    e.text('**③ 同时检查指定周期的建立、保持约束**')
    e.eq(r'\delta_{\min}=\max(L,A-T)',r'\max(@l,@a-@period)',lo,NS)
    e.eq(r'\delta_{\max}=\min(U,T-B)',r'\min(@h,@period-@b)',hi,NS)
    if lo<=hi:e.math(r'\delta\in[@lo,@hi]\,\mathrm{ns}',lo=lo,hi=hi)
    else:e.text('下界高于上界，指定周期下无可行偏差。')
    e.text('放宽周期时，先看保持上界，再把正反两向建立约束的交点限制在保持区间内。')
    e.eq(r'T_{\min}(U)=\max(A-U,B+U)',r'\max(@a-@h,@b+@h)',max(a-h,b+h),NS)
    e.eq(r'\delta_*=\max\left(L,\min\left(U,\frac{A-B}2\right)\right)',r'\max\left(@l,\min\left(@h,\frac{@a-@b}2\right)\right)',x,NS)
    e.eq(r'T_*=\max(A-\delta_*,B+\delta_*)',r'\max(@a-@x,@b+@x)',t,NS,x=x)
    return e.done(out+(f'T={period:g} 时允许 δ∈[{lo:g}, {hi:g}]。' if lo<=hi else f'T={period:g} 时无可行 δ。')+f'放宽周期时最大正向数值为 {h:g}，此时至少需 {max(a-h,b+h):g} ns。两方向折中取 δ={x:g}，最短周期 {t:g} ns。')
@tool('share','动态门电荷分享及阈值限制','6.50-53','预充VDD伏 输出CL飞法 内部Cx飞法 初始Vx伏 通路VT伏 后级判决界V')
def share(vdd=2.5,cl=10.,cx=2.,vx=0.,vt=.5,limit=1.25):
    pos(cl,cx,vdd);check(0<=vt<vdd and 0<=vx<=vdd and 0<=limit<=vdd)
    avg=(cl*vdd+cx*vx)/(cl+cx);x=max(vx,min(avg,vdd-vt));v=vdd-cx*(x-vx)/cl
    e=Work(locals())
    e.text(r'没有到地通路，栅压取 $V_{DD}$，忽略体效应。先按总电荷守恒求完全均压的候选电压。')
    e.eq(r'V_{eq}=\frac{C_LV_{DD}+C_xV_{x0}}{C_L+C_x}',r'\frac{@cl\times @vdd+@cx\times @vx}{@cl+@cx}',avg,V)
    e.eq(r'V_{\lim}=V_{DD}-V_T','@vdd-@vt',vdd-vt,V)
    e.eq(r'V_{xf}=\max(V_{x0},\min(V_{eq},V_{\lim}))',r'\max(@vx,\min(@avg,@vdd-@vt))',x,V)
    e.eq(r'\Delta V=\frac{C_x}{C_L}(V_{xf}-V_{x0})',r'\frac{@cx}{@cl}(@x-@vx)',vdd-v,V)
    e.eq(r'V_{out}=V_{DD}-\Delta V','@vdd-@drop',v,V,drop=vdd-v)
    e.eq(r'M=V_{out}-V_{\rm decision}','@v-@limit',v-limit,V)
    return e.done(f'假定无到地通路、栅压 VDD、忽略体效应。完全均压候选 {avg:.6g} V，内部传高上限 {vdd-vt:.6g} V。\n内部最终 {x:.6g} V。CL·ΔV=Cx·(Vx末−Vx初)，输出为 {v:.6g} V，压降 {vdd-v:.6g} V，相对所填判决界余量 {v-limit:.6g} V。')
@tool('booth','基 4 Booth 重编码及部分积','8.23-25','乘数二进制串 有符号1无符号0 被乘数十进制')
def booth(bits='01111110',signed=1,x=3):
    check(re.fullmatch('[01]{1,64}',bits) and signed in (0,1),'乘数须为 1–64 位二进制串')
    v=int(bits,2)-(2**len(bits) if signed and bits[0]=='1' else 0)
    n=ceil((len(bits)+1-signed)/2);out=[];total=0;groups=[]
    for j in range(n):
        tri=(v*2>>(2*j))&7;d=(0,1,1,2,-2,-1,-1,0)[tri];term=d*(4**j)
        total+=term
        groups.append((j,f'{tri:03b}',d,term,term*x))
        out.append(f'j={j}，{tri:03b} → {d:+d}，权重项 {term}，部分积 {term*x}')
    assert total==v
    e=Work(locals())
    e.text('将乘数低位补 0，高位按'+('符号位扩展。' if signed else '零扩展。')+'每组读取三个相邻位，每次左移两位。按低组到高组列出。')
    e.math(r'd_j=-2b_{2j+1}+b_{2j}+b_{2j-1},\quad b_{-1}=0')
    e.math(r'w_j=d_j4^j,\quad P_j=Xw_j,\quad X='+str(x))
    e.table(['$j$','三位','$d_j$','$w_j$','$P_j$'],groups)
    e.eq(r'Y=\sum_j d_j4^j','+'.join(factor(t[2])+r'\times4^{'+str(t[0])+'}' for t in groups),v,exact=True)
    e.eq(r'P=\sum_jP_j=XY',r'@x\times @v',x*v,exact=True)
    e.text('保留完整乘积，未截位。')
    return e.done('低位补 0，高位按符号或零扩展。低组先列。\n'+'\n'.join(out)+f'\n复原乘数 Σdⱼ·4ʲ={v}。乘积 {x}×({v})={x*v}，未截位。')
@tool('adder','分块进位选择和行波延时','8.12-17','总位数N 首级准备ps 单位进位ps 选择器ps 求和ps')
def adder(n=32,prep=20.,carry=10.,mux=15.,summ=18.):
    check(1<=n<=4096 and min(prep,carry,mux,summ)>=0)
    a=sorted((prep+n//m*carry+m*mux+summ,m,n//m) for m in range(1,n+1) if n%m==0)
    e=Work(locals())
    e.text(r'以 $M$ 表示选择级数，仅比较能等分 $N$ 位的分块。块宽 $B=N/M$。')
    e.math(r't_{\rm CS}=t_{\rm prep}+\frac NM t_{\rm carry}+M t_{\rm mux}+t_{\rm sum}')
    for t,m,b in a[:4]:
        e.eq(r't_{\rm CS}(M=@m)',r'@prep+\frac{@n}{@m}\times @carry+@m\times @mux+@summ',t,PS,m=m)
    e.text('上面按延时从小到大排列。再按行波模型计算，注意题图的起止节点。')
    e.eq(r't_{\rm RCA}=(N-1)t_{\rm carry}+t_{\rm sum}',r'(@n-1)\times @carry+@summ',(n-1)*carry+summ,PS)
    return e.done('按第 15 页 M 表示选择级数，等长块宽 N/M。t=准备+(N/M)·进位+M·选择+求和。\n'+ '，'.join(f'{m} 块×{b} 位为 {t:g} ps' for t,m,b in a[:4])+f'。按第 4 页行波的 (N−1)·进位+求和为 {(n-1)*carry+summ:g} ps。两种近似均须与题图的起止节点核对。')
@tool('memory','存储阵列地址与列复用','9.4-7','字数 字宽bit 物理行数')
def memory(words=4096,bits=16,rows=256):
    check(0<rows<=words and words%rows==0 and bits>0 and all(i&(i-1)==0 for i in (words,rows)),'按字编址，字数与行数须为 2 的幂且行数不超过字数')
    q=words//rows
    e=Work(locals())
    e.text(r'按字编址。记总字数为 $N$，字宽为 $B$，物理行数为 $R$。')
    e.eq(r'C=NB',r'@words\times @bits',words*bits,'bit',exact=True)
    e.eq(r'n_{\rm addr}=\log_2 N',r'\log_2 @words',int(log2(words)),'bit',exact=True)
    e.eq(r'n_{\rm row}=\log_2 R',r'\log_2 @rows',int(log2(rows)),'bit',exact=True)
    e.eq(r'Q=\frac{N}{R}',r'\frac{@words}{@rows}',q,exact=True)
    e.eq(r'n_{\rm col}=\log_2 Q',r'\log_2 @q',int(log2(q)),'bit',exact=True)
    e.eq(r'N_{\rm cells/row}=QB',r'@q\times @bits',q*bits,exact=True)
    e.text(f'每行 {q} 个字，需 {bits} 组 {q} 选 1 复用器。单端共 {q*bits} 列，差分结构对应 {q*bits} 对位线。')
    return e.done(f'容量 {words*bits} bit。字地址 {int(log2(words))} 位。{rows} 行需 {int(log2(rows))} 位行地址，每行 {q} 个字、{q*bits} 个单元。\n列组选择需 {int(log2(q))} 位，用 {bits} 组 {q} 选 1 读一个字。单端数据列数 {q*bits}，差分结构则对应同样数量的位线对。')
@tool('sram','6T SRAM 读扰动与写零竞争','9.22-24','VDD伏 VTn伏 |VTp|伏 VDSATn伏 |VDSATp|伏 k′nμA/V² |k′p|μA/V² 下拉W/L 访问W/L 上拉W/L 判决点V')
def sram(vdd=2.5,vtn=.43,vtp=.4,sn=.63,sp=1.,kn=115.,kp=30.,pd=2.,acc=1.,pu=1.,vm=1.1):
    pos(sn,sp,kn,kp,pd,acc,pu);check(0<=vtn<vdd and 0<=vtp<vdd and 0<vm<vdd)
    def cur(vg,vd,vt,s,k,size):return k*size*branch(vg-vt,vd,s)[2]
    lo=0;hi=vdd
    for _ in range(65):
        x=(lo+hi)/2
        if cur(vdd-x,vdd-x,vtn,sn,kn,acc)>cur(vdd,x,vtn,sn,kn,pd):lo=x
        else:hi=x
    a=cur(vdd,vm,vtn,sn,kn,acc);p=cur(vdd,vdd-vm,vtp,sp,kp,pu)
    e=Work(locals())
    e.text('冻结互补节点，忽略体效应、沟长调制及位线压降。电压取幅值，以下各管均用相同分段电流式。')
    e.math(r'U=V_{GS}-V_T,\quad m=\max(0,\min(U,V_{DS},V_{DSAT}))')
    e.math(r"I=k'(W/L)m(U-m/2)")
    def current(label,vg,vd,vt,s,k,size,val):
        u=vg-vt
        m=branch(u,vd,s)[1]
        e.math(r'U_{'+label+r'}=@vg-@vt,\qquad m_{'+label+r'}=\max(0,\min(@u,@vd,@sat))=@m',vg=vg,vt=vt,u=u,vd=vd,sat=s,m=m)
        e.eq('I_{'+label+'}',r'@kk\times @size\times @m(@u-@m/2)',val,UA,kk=k,size=size,m=m,u=u)
    e.text('**读扰动**　低节点电压为 x，访问管与下拉管电流相等。在两条电源轨之间二分求根，再代入校验。')
    e.math(r'I_A(V_{DD}-x,V_{DD}-x)=I_{PD}(V_{DD},x)')
    e.math(r'x\in[0,@vdd]\,\mathrm V\quad\Rightarrow\quad x\approx @x\,\mathrm V')
    current('A',vdd-x,vdd-x,vtn,sn,kn,acc,cur(vdd-x,vdd-x,vtn,sn,kn,acc))
    current('PD',vdd,x,vtn,sn,kn,pd,cur(vdd,x,vtn,sn,kn,pd))
    e.eq(r'M_R=V_M-x','@vm-@x',vm-x,V)
    e.text('**写零竞争**　在判决点比较访问管下拉和反馈管上拉。')
    e.math(r'I_{A0}=I_A(V_{DD},V_M),\quad I_{PU}=|I_p(V_{DD},V_{DD}-V_M)|')
    current('A0',vdd,vm,vtn,sn,kn,acc,a)
    current('PU',vdd,vdd-vm,vtp,sp,kp,pu,p)
    e.eq(r'\Delta I=I_{A0}-I_{PU}','@a-@p',a-p,UA)
    e.text(('下拉占优，支持写零。' if a>p else '下拉没有正余量。')+'仅作静态估算，未求完整蝴蝶曲线或写入时间。')
    return e.done(f'冻结互补节点，忽略体效应、沟长调制和位线压降。读时令 I访问(VDD−x,VDD−x)=I下拉(VDD,x)，低节点抬至 {x:.6g} V，距判决点 {vm-x:.6g} V。\n写低时在判决点比较，访问管下拉 {a:.6g} μA，反馈 PMOS 上拉 {p:.6g} μA，下拉余量 {a-p:.6g} μA。正值支持写入。这是单节点静态估算，未求完整蝴蝶曲线或写入时间。')
@tool('truth','布尔真值表和电路等价校验','6.8-10','式1用!&+^和括号 式2可留空')
def truth(lhs='!(A&B+A&C+B&C)',rhs='!A&!B+!A&!C+!B&!C'):
    def parse(s):
        s=re.sub(r'\s+','',s.upper()).replace('*','&').replace('~','!').replace('·','&').replace('⊕','^').replace('|','+')
        check(re.fullmatch('[A-Z01!+&^()]{1,180}',s),'请显式写 A&B。允许单字母变量、0、1、!、&、^、+ 和括号')
        it=iter(s);c=next(it,'')
        def adv():
            nonlocal c
            c=next(it,'')
        def expr(level):
            t=c;adv()
            if t=='!':node=('!',expr(4))
            elif t=='(':
                node=expr(0);check(c==')','括号不配对');adv()
            else:check(t.isalnum(),'缺少操作数');node=t
            ops={'+':1,'^':2,'&':3}
            while ops.get(c,-1)>=level:
                op=c;adv();node=(op,node,expr(ops[op]+1))
            return node
        root=expr(0);check(c=='','变量之间需显式写 &，并检查括号')
        return root
    def calc(t,d):
        if isinstance(t,str):return d[t] if t in d else int(t)
        a=calc(t[1],d)
        if t[0]=='!':return 1-a
        b=calc(t[2],d)
        return {'&':a&b,'+':a|b,'^':a^b}[t[0]]
    l=parse(lhs);r=parse(rhs) if rhs else None;vars=sorted(set(re.findall('[A-Z]',(lhs+rhs).upper())))
    check(len(vars)<=8,'至多八个不同变量')
    rows=[' '.join(vars)+'  |  F'+('  G' if r else '')];fail=[]
    for v in itertools.product([0,1],repeat=len(vars)):
        d=dict(zip(vars,v));a=calc(l,d);b=calc(r,d) if r else a
        rows.append(' '.join(map(str,v))+'  |  '+str(a)+(f'  {b}' if r else ''))
        if a!=b:fail.append(''.join(map(str,v)))
    result='不等价，首个反例 '+fail[0] if fail else '两式在所有输入上等价' if r else '真值表'
    def latex(t):
        if isinstance(t,str):return t
        if t[0]=='!':return r'\overline{'+latex(t[1])+'}'
        return '('+latex(t[1])+{'&':r'\cdot ','+':'+','^':r'\oplus '}[t[0]]+latex(t[2])+')'
    e=Work()
    e.math('F='+latex(l))
    if r:e.math('G='+latex(r))
    e.text(r'按非、与、异或、或的优先级求值。逐行枚举输入组合。')
    e.math(r'N=2^n=2^{'+str(len(vars))+'}='+str(len(rows)-1))
    if r:
        e.math(r'F\equiv G\iff \forall x,\ F(x)\oplus G(x)=0')
        e.text(result+'。')
    e.table(vars+(['F','G'] if r else ['F']),[line.replace('|',' ').split() for line in rows[1:]])
    return e.done(result+'。优先级从高到低为 !、&、^、+。\n'+'\n'.join(rows))

@tool('gain','栅氧电容与 MOS 增益系数','2.14-17','氧化层厚度tox(nm) εox绝对值(F/m) 迁移率μ(cm²/Vs) 宽长比W/L')
def gain(tox=10.,eps=3.5e-11,mu=350.,size=2.):
    pos(tox,eps,mu,size)
    check(tox>=1e-4 and eps<1e-6,'tox 用纳米，例如 10⁻⁸ m 填 10。εox 填绝对值，如 3.5e-11，不填相对介电常数。')
    c=eps/(tox*1e-9);kp=mu*1e-4*c*1e6;k=kp*size
    e=Work(locals())
    e.text('把氧化层厚度和迁移率换成 SI 单位。')
    e.eq(r't_{ox}',r'@tox\times10^{-9}',tox*1e-9,'m',exact=True)
    e.eq(r'\mu',r'@mu\times10^{-4}',mu*1e-4,r'm^2/(V\cdot s)',exact=True)
    e.eq(r'C_{ox}=\frac{\varepsilon_{ox}}{t_{ox}}',r'\frac{@eps}{@tox\times10^{-9}}',c,'F/m^2')
    e.math(r'C_{ox}=@c\times10^3=@cv\,\mathrm{fF/\mu m^2}',cv=c*1000)
    e.eq(r"k'=\mu C_{ox}",r'@mu\times10^{-4}\times @c\times10^6',kp,UA2)
    e.eq(r"\beta=k=k'\frac{W}{L}",r'@kp\times @size',k,UA2)
    e.text(r'若采用饱和平方律 $I_D=K(V_{GS}-V_T)^2$，需把系数中的二分之一计入。求跨导 $g_m$ 还需要偏置。')
    e.eq(r'K=\frac{\beta}{2}',r'\frac{@k}{2}',k/2,UA2)
    return e.done((f'tox={tox*1e-9:.7g} m，μ={mu*1e-4:.7g} m²/(V·s)。\n'
            f'Cox=εox/tox={c:.7g} F/m²={c*1000:.7g} fF/μm²。\n'
            f'k′=μCox={kp:.7g} μA/V²，k=k′(W/L)={k:.7g} μA/V²。'
            f'若写饱和平方律 I=K(VGS−VT)²，则 K=k/2={k/2:.7g} μA/V²。求 gm 还需偏置。'))

@tool('tphl','下拉等效电阻与高到低延时','2.27-29','VDD伏 VTn伏 VDSATn伏 k′n(μA/V²) 宽长比W/L λn(1/V) 总负载CL(fF)')
def tphl(vdd=2.5,vt=.4,vsat=.63,k=115.,size=3.,lam=.06,cl=5.32):
    pos(vdd,vsat,k,size,cl);check(0<=vt<vdd and lam>=0)
    u=vdd-vt;m=min(u,vsat)
    check(vdd/2>=m,'半幅时已离开饱和，不能全程用饱和电流计算，请分段积分。')
    i0=k*size*m*(u-m/2)
    z=lam*vdd
    # 对 V/[I0(1+λV)] 在半程上积分。小 λ 用级数，避免相近数相减。
    factor=.75-7*z/12+15*z*z/32 if z<1e-4 else (1-2*log((1+z)/(1+z/2))/z)/z
    r=1000*vdd/i0
    intro=(f'满幅输入阶跃，VDD/2≥m=min(VDD−VT,VDSAT)={m:.6g} V。'
           f'I₀=k′(W/L)m(VDD−VT−m/2)={i0:.7g} μA。\n')
    exact=f'保留 1+λV 的半程电阻积分平均为 {factor*r:.7g} kΩ，对应 0.69ReqCL={.69*factor*r*cl:.7g} ps。'
    e=Work(locals())
    e.text('满幅阶跃，检查到达半幅时下拉管仍处于饱和区。')
    e.eq(r'm=\min(V_{DD}-V_T,V_{DSAT})',r'\min(@vdd-@vt,@vsat)',m,V)
    e.math(r'V_{DD}/2=@vdd/2\ge @m\,\mathrm{V}')
    e.eq(r"I_0=k'_n\frac WL m\left(V_{DD}-V_T-\frac m2\right)",r'@k\times @size\times @m(@vdd-@vt-@m/2)',i0,UA)
    e.eq(r'z=\lambda_n V_{DD}',r'@lam\times @vdd',z)
    e.eq(r'R_0=\frac{V_{DD}}{I_0}',r'\frac{@vdd}{@i0}\times 10^3',r,KOHM)
    if z<=.3:
        req=.75*r*(1-7*z/9)
        e.text(r'第 2 讲的一阶近似。$\mathrm{k\Omega}\cdot\mathrm{fF}=\mathrm{ps}$。')
        e.eq(r'R_{eq}\simeq\frac34R_0\left(1-\frac79 z\right)',r'\frac34\times @r\left(1-\frac79\times @z\right)',req,KOHM)
        e.eq(r't_{pHL}\simeq0.69R_{eq}C_L',r'0.69\times @req\times @cl',.69*req*cl,PS,req=req)
    else:e.text(r'$z>0.3$，一阶展开误差可能较大，采用半程积分平均。')
    e.math(r'\bar R=\frac{2}{V_{DD}}\int_{V_{DD}/2}^{V_{DD}}\frac{V}{I_0(1+\lambda_n V)}\,dV=R_0 f(z)')
    if z<1e-4:
        e.text('调制很小，采用展开式避免相近数相减。')
        e.eq(r'f(z)\simeq\frac34-\frac{7z}{12}+\frac{15z^2}{32}',r'\frac34-\frac{7\times @z}{12}+\frac{15\times(@z)^2}{32}',factor)
    else:e.eq(r'f(z)=\frac1z\left(1-\frac2z\ln\frac{1+z}{1+z/2}\right)',r'\frac1{@z}\left(1-\frac2{@z}\ln\frac{1+@z}{1+@z/2}\right)',factor)
    e.eq(r'\bar R=R_0 f(z)',r'@r\times @factor',factor*r,KOHM)
    e.eq(r't_{pHL,\rm int}\simeq0.69\bar R C_L',r'0.69\times @rb\times @cl',.69*factor*r*cl,PS,rb=factor*r)
    if z>.3:return e.done(intro+'λVDD>0.3，一阶展开误差可能较大，改用积分平均。'+exact)
    req=.75*r*(1-7*z/9)
    return e.done(intro+(f'第2讲 P28 积分一阶近似 Req≈3VDD/(4I₀)·(1−7λVDD/9)={req:.7g} kΩ。\n'
        f'tpHL≈0.69ReqCL=0.69×{req:.7g}×{cl:g}={.69*req*cl:.7g} ps。kΩ×fF=ps。\n'+exact))

@tool('wire_geom','总线截面到耦合、电阻与 Elmore 延时','4.7-14','线宽W(μm) 线间净距S(μm) 线底离地H(μm) 金属厚度T(μm) 相对介电常数εr 电阻率ρ(Ω·m) 线长L(μm) 驱动电阻Ω 末端负载fF')
def wire_geom(w=.4,s=.6,h=.4,t=.6,er=3.45,rho=2.7e-8,length=1000.,rs=0.,cl=0.):
    pos(w,s,h,t,rho,length);check(er>=1 and min(rs,cl)>=0)
    check(w>=t/2,'W−T/2<0，超出该边缘修正模型的几何范围。请核对线厚与离地高度。')
    eps=8.8541878128e-12*er*1e9
    cg=eps*((w-t/2)/h+2*pi/math.log1p(2*h/t));cc=eps*t/s;r=rho*1e6/(w*t)
    e=Work(locals())
    e.text('通用截面采用自然对数，对地电容计边缘项，侧壁耦合按平板近似。几何尺寸用 μm。')
    e.eq(r'\varepsilon=\varepsilon_0\varepsilon_r',r'8.8541878128\times10^{-12}\times @er\times10^9',eps,FFM)
    e.eq(r'c_g=\varepsilon\left[\frac{W-T/2}{H}+\frac{2\pi}{\ln(1+2H/T)}\right]',
         r'@eps\left[\frac{@w-@t/2}{@h}+\frac{2\pi}{\ln(1+2\times @h/@t)}\right]',cg,FFM)
    e.eq(r'c_c\simeq\varepsilon\frac TS',r'@eps\times\frac{@t}{@s}',cc,FFM)
    e.eq(r'r=\frac{\rho}{WT}',r'\frac{@rho\times10^6}{@w\times @t}',r,RUM)
    upper=wire(cg,cc,-1.,-1.,r,length,rs,cl)
    lower=wire(cg,cc,1.,1.,r,length,rs,cl)
    e.text('**最大耦合　A↓ B↑ C↓**')
    e.text(upper.latex)
    e.text('**最小耦合　A↑ B↑ C↑**')
    e.text(lower.latex)
    return e.done((f'按自然对数与侧壁平板近似，ε=ε₀εr={eps:.7g} fF/μm。cL=ε[(W−T/2)/H+2π/ln(1+2H/T)]={cg:.7g} fF/μm，'
            f'每侧 cC≈εT/S={cc:.7g} fF/μm，r=ρ/(WT)={r:.7g} Ω/μm。\n'
            '最大 A↓ B↑ C↓，cL+4cC。'+upper+'\n'
            '最小 A↑ B↑ C↑，仅 cL。'+lower))

@tool('latch_write','锁存器传输管写零的强驱动与串联约束','7.11','VDD伏 节点翻转界VM伏 VTn伏 |VTp|伏 VDSATn伏 |VDSATp|伏 k′n(μA/V²) |k′p|(μA/V²) 反馈P管W/L 传输管沟长μm 最小线宽μm 前驱N管W/L(0表示理想低电平)')
def latch_write(vdd=2.5,vm=1.13,vtn=.43,vtp=.4,sn=.63,sp=1.,kn=115.,kp=30.,pu=3.,length=.25,wmin=.375,driver=0.):
    pos(vdd,sn,sp,kn,kp,pu,length,wmin)
    check(0<vm<vdd and 0<=vtn<vdd and 0<=vtp<vdd and driver>=0)
    # 争用最坏近似。反馈栅 b 保持 0，在 a=VM 时解临界电流。忽略体效应与沟长调制。
    un=vdd-vtn;pm,_,p=branch(vdd-vtp,vdd-vm,sp)
    ip=kp*pu*p
    def bound(d):
        reg,_,a=branch(un-d,vm-d,sn)
        pos(a)
        return ip/(kn*a),reg
    def describe(d):
        size,reg=bound(d);w=size*length
        return (f'D={d:.7g} V，传输管{reg}，VGS=VDD−D，VDS=VM−D。'
                f'I传>|Ip| 要求 (W/L)T>{size:.7g}，WT>{w:.7g} μm。'
                +(f'按给定工艺下限，可取 {wmin:g} μm。' if wmin>w else '需向上取可制造的宽度，等号无裕量。'))
    out=(f'在 a=VM、b≈0 冻结反馈，忽略体效应和调制。P 管{pm}，|Ip|={ip:.7g} μA。\n'
         '理想强驱动。'+describe(0.))
    e=Work(locals())
    e.text(r'在 $a=V_M,b\approx0$ 冻结反馈，忽略体效应和沟长调制。反馈 PMOS 处于'+pm+'。')
    e.eq(r'm_p=\min(V_{DD}-|V_{Tp}|,V_{DD}-V_M,|V_{DSATp}|)',r'\min(@vdd-@vtp,@vdd-@vm,@sp)',branch(vdd-vtp,vdd-vm,sp)[1],V)
    e.eq(r"|I_p|=|k'_p|S_p m_p(V_{DD}-|V_{Tp}|-m_p/2)",r'@kp\times @pu\times @mp(@vdd-@vtp-@mp/2)',ip,UA,mp=branch(vdd-vtp,vdd-vm,sp)[1])
    def constrain(voltage):
        size,reg=bound(voltage)
        m=branch(un-voltage,vm-voltage,sn)[1]
        e.text('传输管处于'+reg+'。要有正裕量，下拉电流须严格超过反馈上拉电流。')
        e.eq(r'm_n=\min(V_{DD}-D-V_{Tn},V_M-D,V_{DSATn})',r'\min(@vdd-@D-@vtn,@vm-@D,@sn)',m,V,D=voltage)
        e.eq(r"S_T>\frac{|I_p|}{k'_n m_n(V_{DD}-D-V_{Tn}-m_n/2)}",
             r'\frac{@ip}{@kn\times @m(@vdd-@D-@vtn-@m/2)}',size,D=voltage,m=m)
        e.eq(r'W_T>L_T S_{\rm crit}',r'@length\times @size',length*size,UM,size=size)
        e.text(f'给定工艺下限为 {wmin:g} μm，'+('可直接取该下限。' if wmin>length*size else '需要向上取可制造的宽度，等号无裕量。'))
    e.text(r'**理想强驱动**　$D=0$。')
    constrain(0)
    if not driver:
        e.text('若存在有限前驱，请填入前驱 N 管的宽长比重算。')
        return e.done(out+'\n前级有限时填入其 N 管宽长比重算。')
    max_i=kn*driver*branch(un,vm,sn)[2]
    e.text(r'**有限前驱**　先检查 $D\le V_M$ 内前驱能提供的最大电流。')
    m0=branch(un,vm,sn)[1]
    e.eq(r'm_0=\min(V_{DD}-V_{Tn},V_M,V_{DSATn})',r'\min(@vdd-@vtn,@vm,@sn)',m0,V)
    e.eq(r"I_{\max}=k'_n S_D m_0(V_{DD}-V_{Tn}-m_0/2)",r'@kn\times @driver\times @m0(@vdd-@vtn-@m0/2)',max_i,UA,m0=m0)
    if max_i<=ip:
        e.text('前驱无法胜过反馈，单独加宽传输管无解。')
        return e.done(out+f'\n前驱在 D≤VM 最多下拉 {max_i:.7g} μA，无法胜过反馈，单独加宽传输管无解。')
    # 临界点处的前驱在线性区。取满足 0<D<min(VM,un,sn) 的小根。
    x=ip/(kn*driver)
    d=2*x/(un+sqrt(max(0,un*un-2*x)))
    e.math(r"k'_n S_D D(U-D/2)=|I_p|,\qquad U=V_{DD}-V_{Tn}=@vdd-@vtn=@un")
    e.eq(r"X=\frac{|I_p|}{k'_n S_D}",r'\frac{@ip}{@kn\times @driver}',x,'V^2')
    e.eq(r'D=\frac{2X}{U+\sqrt{U^2-2X}}',r'\frac{2\times @x}{@un+\sqrt{@un^2-2\times @x}}',d,V,x=x)
    constrain(d)
    e.text('仅为静态估算，需另校核写入时间。')
    return e.done(out+'\n串联前驱。解 k′n·S驱·D(VDD−VTn−D/2)=|Ip|。'+describe(d)+'仅为静态估算，需另校核写入时间。')

@tool('mux','传输门二选一 · 由两路下拉网络写输出','6.41-42','上路接地条件(串&并+) 下路接地条件 上路N栅使能式 下路N栅使能式 待校验输出(可空)')
def mux(upper='A+B',lower='C&D',en0='S',en1='!S',rhs=''):
    check(all([upper,lower,en0,en1]),'请填两路接地条件与传输门的 N 栅使能式。')
    test=truth(f'({en0})^({en1})','1')
    check(test.startswith('两式在所有输入上等价'),'两路使能并非始终一开一关，存在浮空或争用。'+test.split('。')[0])
    out=f'({en0})&!({upper})+({en1})&!({lower})'
    verified=truth(out,rhs)
    def expr(s):return truth(s,'').latex.split('$$')[1][2:]
    e=Work()
    e.text('两路均为静态互补门，接地条件取反得到对应输出。传输门本身不反相。')
    e.math(r'X=\overline{'+expr(upper)+r'},\quad Y=\overline{'+expr(lower)+'}')
    e.math(r'E_0='+expr(en0)+r',\quad E_1='+expr(en1)+r',\quad E_0\oplus E_1=1')
    e.math(r'\mathrm{Out}=E_0 X+E_1 Y')
    e.text('F 为上式代入后的结果。若提供待校验式，G 为该式。')
    e.text(verified.latex)
    return e.done(f'假设两路均为静态互补门，传输门本身不取反。上路 X=!({upper})，下路 Y=!({lower})。\n'
            f'上路当 {en0} 为真时接通，下路当 {en1} 为真时接通。Out={out}。\n'
            'F 为工具结果，若提供待校验式则 G 为该式。\n'+verified)
