"""本机复算的双输出。steps 保留紧凑的模型上下文，latex 使用同一次计算的中间量。"""
from math import isfinite
import re

V='V'
UA=r'\mu A'
FF='fF'
PS='ps'
NS='ns'
UM=r'\mu m'
UA2=r'\mu A/V^2'
KOHM=r'k\Omega'
PFM='pF/m'
FFM=r'fF/\mu m'
RUM=r'\Omega/\mu m'

def number(x,digits=7):
    if type(x) is int:return str(x)
    if not isfinite(x):raise ValueError('数值超出范围，请检查参数')
    if x==0:return '0'
    s=format(x,f'.{digits}g')
    if 'e' not in s:return s
    a,b=s.split('e')
    return ('' if a=='1' else a+r'\times ')+r'10^{'+str(int(b))+'}'

def factor(x):
    s=number(x,10)
    return '('+s+')' if x<0 else s

def unit(u):
    return r'\,\mathrm{'+u+'}' if u else ''

def join_nums(seq,op=r'\times '):
    return op.join(factor(x) for x in seq)

class Steps(str):
    """直接调用工具仍可将返回值当作普通文本处理。"""
    latex:str

class Work:
    """@参数名只取求解器已经校验过的数字，不执行表达式、不插入原题字符串。"""
    def __init__(self,values=None):
        self.values={k:x for k,x in (values or {}).items() if type(x) in (int,float)}
        self.parts=[]

    def fill(self,s,**extra):
        values=self.values|extra
        return re.sub(r'@([a-zA-Z_][a-zA-Z_0-9]*)',lambda m:factor(values[m[1]]),s)

    def text(self,s):
        self.parts.append(s)

    def math(self,s,**extra):
        self.parts.append('$$'+self.fill(s,**extra)+'$$')

    def eq(self,formula,sub='',value=None,units='',*,exact=False,digits=7,split=False,**extra):
        """长式在等号处换行，避免把嵌套分式挤成一行。"""
        main=self.fill(formula,**extra)
        tail='='+self.fill(sub,**extra) if sub else ''
        if value is not None:
            tail+=('=' if exact else r'\approx ')+number(value,digits)+unit(units)
        if tail and len(main)>6 and (split or len(main+tail)>87):
            self.math(main)
            self.math(r'\quad '+tail)
        else:self.math(main+tail)

    def table(self,headers,rows):
        line=lambda row:'|'+ '|'.join(map(str,row))+'|'
        self.text('\n'.join([line(headers),line(['---']*len(headers)),*map(line,rows)]))

    def body(self):
        return '\n\n'.join(self.parts)

    def done(self,plain):
        result=Steps(plain)
        result.latex=self.body()
        return result

def extend(result,plain,latex=None,*,before=False):
    for field,t in [('steps',plain),('latex',plain if latex is None else latex)]:
        if field not in result or not t:continue
        existing=result[field]
        result[field]=('\n' if field=='steps' else '\n\n').join([t,existing] if before else [existing,t])

def input_cap(wn,wp,cg):
    e=Work(locals())
    e.eq(r'C_{in}=(W_n+W_p)C_g',r'(@wn+@wp)\times @cg',(wn+wp)*cg,FF)
    return e.body()

def junction_geometry(e,w,ls,xj,ni,thermal,er,charge):
    e.text(r'**① 底面和侧墙**　按 300 K 硅突变结。这里用 $L_s$ 表示扩散区长度，侧墙只计远离沟道的三条边。')
    e.eq(r'A_b=WL_s',r'@w\times @ls',w*ls,r'\mu m^2',exact=True)
    e.eq(r'A_s=x_j(W+2L_s)',r'@xj(@w+2\times @ls)',xj*(w+2*ls),r'\mu m^2',exact=True)
    e.math(r'n_i=@ni\,\mathrm{cm^{-3}},\quad V_{\mathrm{th}}=\frac{k_BT}{q}=@thermal\,\mathrm{V}',ni=ni,thermal=thermal)
    e.math(r'q=@charge\,\mathrm C,\quad\varepsilon_{Si}=\varepsilon_r\varepsilon_0=@er\times8.854\times10^{-12}\,\mathrm{F/m}',charge=charge,er=er)
    e.text(r'浓度由 $\mathrm{cm^{-3}}$ 换成 $\mathrm{m^{-3}}$ 要乘 $10^6$。先求内建电势和零偏单位面积结电容。')
    e.math(r'\phi=V_{\mathrm{th}}\ln\frac{N_A N_D}{n_i^2},\qquad N_{\mathrm{eff}}=\frac{N_A N_D}{N_A+N_D}')
    e.math(r'c_{j0}=\sqrt{\frac{q\varepsilon_{Si}N_{\mathrm{eff}}}{2\phi}}')

def junction_side(e,idx,phi,na,nd,ni,thermal,charge,er):
    effective=na*nd*1e6/(na+nd)
    cj0=(charge*er*8.854e-12*effective/(2*phi))**.5
    e.text('底面' if idx=='b' else '侧墙')
    e.eq(r'\phi_'+idx,r'@th\ln\frac{@na\times @nd}{(@ni)^2}',phi,V,th=thermal,na=na,nd=nd,ni=ni)
    e.eq(r'N_{\mathrm{eff},'+idx+'}',r'\frac{@na\times @nd}{@na+@nd}\times 10^6',effective,'m^{-3}',na=na,nd=nd)
    e.eq('c_{j0,'+idx+'}',r'\sqrt{\frac{@charge\times @er\times 8.854\times10^{-12}\times @eff}{2\times @phi}}',cj0,'F/m^2',
         charge=charge,er=er,eff=effective,phi=phi)
    return idx,phi,cj0

def junction_bias(e,volts,sides,areas,values):
    e.math(r'V_R=@bias\,\mathrm V,\qquad C_j=A\,c_j=\frac{A\,c_{j0}}{\sqrt{1+V_R/\phi}}',bias=volts)
    e.text(r'面积用 $\mathrm{\mu m^2}$，单位面积电容用 $\mathrm{F/m^2}$，乘 $10^{-12}\times10^{15}=10^3$ 得 fF。')
    for (idx,phi,cj0),area,value in zip(sides,areas,values):
        e.eq('C_'+idx,r'\frac{@area\times @cap}{\sqrt{1+@bias/@phi}}\times10^3',value,FF,area=area,cap=cj0,bias=volts,phi=phi)
    e.eq(r'C_{\mathrm{diff}}(@bias\,\mathrm V)=C_b+C_s',join_nums(values,'+'),sum(values),FF,digits=6,bias=volts)

def overlap(e,eps,tox,w,xd):
    e.text(r'**② 单侧栅漏重叠电容**　仅计几何覆盖面积。')
    e.eq(r'C_{ox}=\frac{\varepsilon_{ox}}{t_{ox}}',r'\frac{@eps}{@thick}',eps/tox,'F/m^2',eps=eps,thick=tox)
    e.eq(r'C_{GD}=C_{ox}Wx_d',r'@cox\times @w\times @xd\times 10^3',eps/tox*w*xd*1e3,FF,cox=eps/tox)

def noise(e,x,g,ih,il,vdd,digits=7):
    e.values.update(x=x,g=g,ih=ih,il=il,vdd=vdd)
    e.text(r'令 $V_{OH}=V_{DD}$、$V_{OL}=0$。用经过 $(V_M,V_M)$ 的切线与两条电源轨求交。')
    e.math(r'V_{out}-V_M=g(V_{in}-V_M)')
    e.eq(r'V_{IH}=V_M-\frac{V_M}{g}',r'@x-\frac{@x}{@g}',ih,V,digits=digits)
    e.eq(r'V_{IL}=V_M+\frac{V_{DD}-V_M}{g}',r'@x+\frac{@vdd-@x}{@g}',il,V,digits=digits)
    e.eq(r'NM_H=V_{OH}-V_{IH}',r'@vdd-@ih',vdd-ih,V,digits=digits)
    e.eq(r'NM_L=V_{IL}-V_{OL}',r'@il-0',il,V,digits=digits)

def inverter_steps(v):
    e=Work(v)
    vdd,vm,ratio,x,g,i,ih,il,cl,isat=(v[k] for k in 'vdd vm ratio x g i ih il cl isat'.split())
    e.values.update(pk=-v['kp'],ps=-v['sp'],pt=-v['vtp'],sz=v['w']/v['l'])
    e.text(r'**① 求宽度比**　按老师的两管速度饱和近似，忽略沟长调制。翻转点 $V_{in}=V_{out}=V_M$，令 $I_n=-I_p$。P 管的 $k_p^\prime,V_{Tp},V_{DSATp}$ 均取题给负值。')
    e.math(r"I_n=k'_n(W/L)_n V_{DSATn}\left(V_M-V_{Tn}-\frac{V_{DSATn}}2\right)")
    e.math(r"I_p=k'_p(W/L)_p V_{DSATp}\left(V_M-V_{DD}-V_{Tp}-\frac{V_{DSATp}}2\right)")
    e.math(r"\frac{(W/L)_p}{(W/L)_n}=\frac{k'_nV_{DSATn}\left(V_M-V_{Tn}-\frac{V_{DSATn}}2\right)}{-k'_pV_{DSATp}\left(V_M-V_{DD}-V_{Tp}-\frac{V_{DSATp}}2\right)}")
    # 代入时提取分母的负号。非对称翻转点也必须保留 VDD - VM。
    e.math(r"=\frac{@kn\times10^{-6}}{@pk\times10^{-6}}\times\frac{@sn}{@ps}\times\frac{@vm-@vtn-@sn/2}{@vdd-@vm-@pt-@ps/2}")
    short=number(ratio,2)
    e.math(r"L_n=L_p\quad\Longrightarrow\quad\frac{W_p}{W_n}=\frac{(W/L)_p}{(W/L)_n}\approx "+number(ratio,7)+(r'\approx '+short if short!=number(ratio,7) else ''))
    e.text(r'**② 重新求翻转点和噪声容限**　改用本问的宽长比。先忽略调制求 $V_M$，再计入调制估算电流与增益。')
    e.eq(r"K_n=k'_n(W/L)_n V_{DSATn}",r'@kn\times @wn\times @sn',v['a']*v['wn'],r'\mu A/V')
    e.eq(r"K_p=k'_p(W/L)_p V_{DSATp}",r'@kp\times @wp\times @sp',v['b']*v['wp'],r'\mu A/V')
    e.eq(r"r=\frac{K_p}{K_n}",r'\frac{@kp\times @wp\times @sp}{@kn\times @wn\times @sn}',v['f'],digits=6)
    e.math(r"K_n\left(V_M-V_{Tn}-\frac{V_{DSATn}}2\right)=K_p\left(V_{DD}-V_M+V_{Tp}+\frac{V_{DSATp}}2\right)")
    e.eq(r'V_M=\frac{V_{Tn}+V_{DSATn}/2+r(V_{DD}+V_{Tp}+V_{DSATp}/2)}{1+r}',
         r'\frac{@vtn+@sn/2+@f(@vdd+@vtp+@sp/2)}{1+@f}',x,V,digits=6,split=True)
    e.eq(r'I_D=K_n\left(V_M-V_{Tn}-\frac{V_{DSATn}}2\right)(1+\lambda_n V_M)',
         r'@kn\times @wn\times @sn(@x-@vtn-@sn/2)(1+@ln\times @x)',i,UA,split=True,digits=6)
    e.eq(r'g\simeq-\frac{K_n+K_p}{I_D(\lambda_n-\lambda_p)}',
         r'-\frac{@kn\times @wn\times @sn+@kp\times @wp\times @sp}{@i(@ln-@lp)}',g,digits=6,split=True)
    noise(e,x,g,ih,il,vdd,6)
    e.text(r'**③ 求高到低的传播延时**　按本问给定的尺寸和电容计算。下拉电流沿用老师的近似，不再乘沟长调制项。')
    e.eq(r'C_L=C_{dp}+C_{dn}+C_{gn}+C_{gp}+C_W',r'@cdp+@cdn+@cgn+@cgp+@cw',cl,FF,exact=True)
    e.eq(r'(W/L)_n=\frac{W_n}{L_n}',r'\frac{@w}{@l}',v['w']/v['l'])
    e.eq(r"I_0=k'_n(W/L)_nV_{DSATn}\left(V_{DD}-V_{Tn}-\frac{V_{DSATn}}2\right)",
         r'@kn\times @sz\times @sn(@vdd-@vtn-@sn/2)',isat,UA,split=True,digits=6)
    e.eq(r'R_{eq}\simeq\frac{3V_{DD}}{4I_0}',r'\frac{3\times @vdd}{4\times @isat}\times10^3',750*vdd/isat,KOHM)
    e.math(r't_{pHL}\simeq 0.69 R_{eq}C_L\simeq0.69\times\frac{3}{4}\frac{C_LV_{DD}}{I_0}')
    e.text(r'老师将 $0.69\times3/4=0.5175$ 取为 $0.52$。用 $\mathrm{fF}\cdot\mathrm{V}/\mathrm{\mu A}=\mathrm{ns}$，再乘 $10^3$ 换成 ps。')
    e.eq(r't_{pHL}\simeq0.52\frac{C_L V_{DD}}{I_0}',r'0.52\times\frac{@cl\times @vdd}{@isat}\times10^3',520*cl*vdd/isat,PS,digits=6)
    return e
