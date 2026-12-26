"""课程等式注册表。算式在程序中维护，数据库只保存说明与调用契约。
仅对单一出现、分支明确的量做代数反求。恢复原式后重新验证边界和残差。
"""
import ast, math, operator, re

UNITS={}
def units(unit,keys):
    for k in keys.split():UNITS[k]=unit
units('V','vg vd vt vtn vtp sn sp vm vdd vsb phi vt0 un up dv1 dv2 u v voh vol vih vil nmh nml vr vbi thermal d')
units('μm','ld leff xs xd width len xj drain wn wp height thick space')
units('mm','length')
units('nm','tox')
units('kΩ','r')
units('Ω','res')
units('fF','c cc cl ci co ceq cgd cdp cdn cgn cgp cw cdiff cbase cside')
units('ps','dt tau tp1 tp0 tphl tplh delay tt tinv best')
units('ns','period setup hold qmax qmin fmax fmin rmax rmin skew')
units('MHz','freq')
units('μW','power')
units('μA','id jn jp')
units('μA/V²','beta kp0 kn kp')
units('cm²/Vs','mu mun mup')
units('F/m','eps esi')
units('F/m²','cox cj')
units('cm⁻³','ni na nd nap')
units('C','q')
units('pF/m','cg coupling cmax')
units('Ωm','rho')
units('Ω/μm','rline')
units('fF/μm','cgate')
units('1/V','ln lp')
units('μm²','area sidearea')
units('1','size a b n scale factor gamma counts mod activity alpha fanout ratio wnratio wpratio snratio spratio iratio cscale rscale iscale stagegain G B F H h rise ones p1 p0 bound slope betaRatio m')
TEX=dict(vdd='V_{DD}',vtn='V_{Tn}',vtp='|V_{Tp}|',vt='V_T',vg='V_{GS}',vd='V_{DS}',vt0='V_{T0}',vsb='V_{SB}',phi=r'2|\phi_F|',gamma=r'\gamma',thermal=r'\phi_T',
         sn='V_{DSATn}',sp='|V_{DSATp}|',kn="k'_n",kp="|k'_p|",vm='V_M',ln=r'\lambda_n',lp=r'|\lambda_p|',slope='g',un='U_n',up='U_p',dv1=r'\Delta V_1',dv2=r'\Delta V_2',
         tau=r'\tau',dt=r'\Delta t',tp1='t_{p1}',tp0='t_{p0}',tphl='t_{pHL}',tplh='t_{pLH}',delay='t_p',vbi=r'\phi_0',vr='V_R',
         width='W',len='L',leff='L_{eff}',ld='L_d',xs='x_s',xd='x_d',xj='x_j',drain='L_D',size='(W/L)',wn='W_n',wp='W_p',
         snratio='S_n',spratio='S_p',wnratio='S_n',wpratio='S_p',mu=r'\mu',mun=r'\mu_n',mup=r'\mu_p',tox='t_{ox}',eps=r'\varepsilon_{ox}',esi=r'\varepsilon_{si}',beta=r'\beta',kp0="k'",cox='C_{ox}',
         vih='V_{IH}',vil='V_{IL}',voh='V_{OH}',vol='V_{OL}',nmh='NM_H',nml='NM_L',ratio='S_p/S_n',iratio='|I_n/I_p|',
         cgd='C_{GD}',cbase='C_b',cside='C_{sw}',cdiff='C_{diff}',cj="C'_j",area='A',sidearea='A_{sw}',na='N_A',nd='N_D',ni='n_i',
         cl='C_L',cc='C_c',ceq='C_{eq}',c='C',r='R',ci='C_{in}',co='C_{out}',cgate='C_g',factor='f',n='N',fanout='F',
         res='R',rline='r',rho=r'\rho',length='L',thick='T',cg='c_L',coupling='c_C',cmax='c_{max}',freq='f',power='P_{sw}',alpha=r'\alpha_{01}',mod='M',
         qmax='t_{cq,max}',qmin='t_{cq,min}',setup='t_{su}',hold='t_h',fmax='d_{max}',fmin='d_{min}',skew=r'\delta',period='T',jn='J_n',jp='J_p',id='I_D',bound=r'S_{A}/S_{B}',stagegain='r',d='V_d',scale='s',m='m')
OPS={ast.Add:('+',operator.add),ast.Sub:('-',operator.sub),ast.Mult:('*',operator.mul),ast.Div:('/',operator.truediv),ast.Pow:('^',operator.pow)}
OPS_BY_NAME={n:fn for n,fn in OPS.values()}
def expression(node):
    if isinstance(node,ast.Name):return node.id
    if isinstance(node,ast.Constant):return node.value
    if isinstance(node,ast.BinOp):return OPS[type(node.op)][0],expression(node.left),expression(node.right)
    if isinstance(node,ast.Call) and node.func.id in ('log','sqrt','exp','log10') and len(node.args)==1:return node.func.id,expression(node.args[0])
    raise ValueError('无效公式')
def val(tree,p):
    if isinstance(tree,str):return p[tree]
    if not isinstance(tree,tuple):return tree
    op,a,*rest=tree
    x=val(a,p)
    if not rest:return getattr(math,op)(x)
    y=val(rest[0],p)
    if op=='^' and (abs(y)>1024 or x<0 and not float(y).is_integer()):raise ValueError('幂运算超界')
    return OPS_BY_NAME[op](x,y)
def fmt(v):
    if isinstance(v,str):return v
    s=f'{v:.8g}'
    if 'e' in s:
        a,b=s.split('e')
        return a+r'\times 10^{'+str(int(b))+'}'
    return s
def tex(t,p=None):
    if isinstance(t,str):
        if p is None:return TEX.get(t,r'\mathrm{'+t+'}')
        x=p[t];s=fmt(x)
        return '('+s+')' if x<0 else s
    if not isinstance(t,tuple):return fmt(t)
    op,a,*tail=t
    x=tex(a,p)
    if not tail:
        if op=='sqrt':return r'\sqrt{'+x+'}'
        return {'exp':r'\exp','log':r'\ln','log10':r'\log_{10}'}[op]+r'\left('+x+r'\right)'
    b=tail[0];y=tex(b,p)
    if op=='/' and a==1 and isinstance(b,tuple) and b[:2]==('/',1):return tex(b[2],p)
    if op=='/':return r'\frac{'+x+'}{'+y+'}'
    if op=='^':return r'\left('+x+r'\right)^{'+y+'}'
    if op=='*':
        if isinstance(a,tuple) and a[0] in '+-':x=r'\left('+x+r'\right)'
        if isinstance(b,tuple) and b[0] in '+-':y=r'\left('+y+r'\right)'
        return x+r'\cdot '+y
    if op=='-' and isinstance(b,tuple) and b[0] in '+-':y='('+y+')'
    return x+op+y
def names(t):
    if isinstance(t,str):return [t]
    if isinstance(t,tuple):return sum((names(c) for c in t[1:]),[])
    return []
def isolate(t,v,y):
    if t==v:return y
    op,a,*tail=t
    if not tail:
        z={'sqrt':('^',y,2),'log':('exp',y),'exp':('log',y),'log10':('^',10,y)}[op]
        return isolate(a,v,z)
    b=tail[0]
    if v in names(a):
        z={'+':('-',y,b),'-':('+',y,b),'*':('/',y,b),'/':('*',y,b),'^':('^',y,('/',1,b))}[op]
        return isolate(a,v,z)
    z={'+':('-',y,a),'-':('-',a,y),'*':('/',y,a),'/':('/',a,y),'^':('/' ,('log',y),('log',a))}[op]
    return isolate(b,v,z)

TABLE={}
def eq(q,key,title,definition,condition='',check=lambda p:True,*,forward=False):
    lhs,s=definition.split('=')
    tree=expression(ast.parse(s,mode='eval').body)
    ids=names(tree);inputs=list(dict.fromkeys(ids))
    targets={lhs:tree}
    if not forward:
        for v in inputs:
            if ids.count(v)==1:targets[v]=isolate(tree,v,lhs)
    assert all(k in UNITS for k in [lhs,*inputs]),set([lhs,*inputs])-set(UNITS)
    TABLE[key]=dict(q=q,key=key,title=title,output=lhs,units={k:UNITS[k] for k in [lhs,*inputs]},
       equations={k:tex(k)+'='+tex(t) for k,t in targets.items()},when=condition,check=check,trees=targets)

def catalog():
    return [{k:v for k,v in x.items() if k not in ('check','trees')} for x in TABLE.values()]

SIGNED=set('dv1 dv2 slope skew nmh nml a b'.split())
POS=set('r c tau tox eps esi mu mun mup gamma width len size n mod vdd cl ci co cgate nd na ni q thermal wl thickness thick rho length wnratio wpratio sn sp kn kp area fanout factor G B H F h period'.split())
def calculate(key,params,target=None):
    if not isinstance(key,str) or key not in TABLE:raise ValueError('未知公式')
    f=TABLE[key];target=target or f['output'];tree=f['trees'].get(target)
    if tree is None:raise ValueError('该项没有唯一的解析反解')
    if not isinstance(params,dict) or set(params)!=set(f['units'])-{target}:raise ValueError('请仅留所求量为空，其余量须完整')
    if any(isinstance(v,bool) for v in params.values()):raise ValueError('参数应为数值')
    def check(p):
        for k,v in p.items():
            if not math.isfinite(v) or abs(v)>1e32 or k not in SIGNED and v<0 or k in POS and v<=0:raise ValueError(f'{k} 超出物理取值范围')
            if k in ('n','ones','rise','mod') and (v>1e6 or abs(v-round(v))>1e-7):raise ValueError(f'{k} 应为整数')
            if k in ('a','b','alpha','p1','p0') and not 0<=v<=1:raise ValueError(f'{k} 需要介于 0 与 1 之间')
    if not isinstance(target,str) or any(v is None or isinstance(v,(list,dict)) for v in params.values()):raise ValueError('请填写完整的数值')
    p={k:float(v) for k,v in params.items()};check(p)
    try:
        value=val(tree,p);p[target]=value;check(p)
        if not f['check'](p):raise ValueError(f['when'])
        actual=val(f['trees'][f['output']],p)
        if not math.isclose(actual,p[f['output']],rel_tol=1e-6,abs_tol=1e-28):raise ValueError('回代不一致')
    except (ArithmeticError,TypeError,ValueError) as e:
        raise ValueError('条件不足、超出适用范围或反解不唯一。'+f['when']) from e
    unit=f['units'][target]
    latex=f['equations'][target]+'='+tex(tree,p)+r'\approx '+fmt(value)
    return dict(formula=key,key=target,value=value,unit=unit,params=params,title=f['title'],latex='$$'+latex+'$$'+('　单位 '+unit if unit!='1' else ''),checked=True)

units('1','bit out er coef')
units('V½','bodycoef')
TEX.update(bodycoef=r'\gamma',er=r'\varepsilon_r',bit='V_{in}',out='V_{out}',coef=r'\Delta t/\tau',space='S',height='H',tt='t_T',tinv='t_{INV}')
POS.update('er height space xj drain leff vbi na nd ni snratio spratio un up width length cox tp0 tp1'.split())
SIGNED.update(['vt0','vt','vsb','ceq'])
eq(1,'sat_ratio','长沟道饱和电流比','iratio=mun*snratio*un**2/(mup*spratio*up**2)','两管饱和，同栅氧，过驱动用正幅值')
eq(1,'sat_current','平方律饱和电流','id=beta*(vg-vt)**2/2','长沟道强反型饱和，忽略调制，栅压应高于阈值',lambda p:p['vg']>p['vt'])
eq(2,'length','不对称横向扩散','leff=ld-xs-xd','扩散后有效沟长必须大于零')
eq(2,'symmetric','对称横向扩散','leff=ld-2*xd','仅两端横向扩散相同')
eq(3,'not','反相器','out=1-bit','静态逻辑电平取 0 或 1',lambda p:p['bit'] in (0,1))
eq(4,'miller','密勒等效电容','ceq=cc*(1-dv2/dv1)','两端摆幅带方向，观察端摆幅非零')
eq(5,'body','体效应','vt=vt0+bodycoef*(sqrt(phi+vsb)-sqrt(phi))','NMOS，源体结不正偏，φ 是两倍费米势幅值',lambda p:p['phi']>0 and p['vsb']>=0)
eq(6,'ladder','均匀串联 RC 梯形网络','delay=r*c*n*(n+1)/2','每段 R 和每节点对地 C 相同的 Elmore 一阶矩')
eq(7,'average','平均传播延时','delay=(tphl+tplh)/2','在相同条件下取两方向传播延时的算术平均')
eq(8,'scale_r','电阻缩放','rscale=1/scale','保持长度、偏置及工艺，仅改变宽度')
for key,title in [('iscale','驱动电流'),('cscale','栅电容')]:
    eq(8,key,title+'缩放',key+'=scale','忽略固定寄生，保持长度、偏置及工艺，仅改变宽度')
eq(9,'rc_tau','时间常数','tau=r*c','一阶 RC，kΩ 乘 fF 等于 ps')
for label,title,expr,rule in [('rise','充电','(1-a)/(1-b)',lambda p:0<=p['a']<p['b']<1),
                              ('fall','放电','a/b',lambda p:0<p['b']<p['a']<=1)]:
    desc='一阶 RC，起止电平是相对电源的比例，'+('0≤a<b<1' if label=='rise' else '0<b<a≤1')
    eq(9,'rc_'+label,title+'时间','dt=tau*log('+expr+')',desc,rule)
    eq(9,'coef_'+label,title+'系数','coef=log('+expr+')',desc,rule)
eq(10,'jn','下拉电流系数','jn=kn*sn*(vm-vtn-sn/2)','作业双速度饱和近似，VM>VTn+sn/2',lambda p:p['jn']>0)
eq(10,'jp','上拉电流系数','jp=kp*sp*(vdd-vm-vtp-sp/2)','作业双速度饱和近似，PMOS 参数取幅值，VDD−VM>|VTp|+sp/2',lambda p:p['jp']>0)
eq(10,'ratio','平衡点宽长比之比','ratio=jn/jp','忽略沟长调制，等长时才等于宽度比',lambda p:min(p['jn'],p['jp'])>0)
eq(10,'stage','上下拉强度比','stagegain=wpratio*kp*sp/(wnratio*kn*sn)','按作业双速度饱和模型，P 管参数取幅值')
eq(10,'trip','反相器开关阈值','vm=(vtn+sn/2+stagegain*(vdd-vtp-sp/2))/(1+stagegain)','作业近似，检查上下拉电流为正',lambda p:p['vtn']+p['sn']/2<p['vm']<p['vdd']-p['vtp']-p['sp']/2)
eq(10,'current','含调制的下拉电流','id=jn*wnratio*(1+ln*vm)','VDS=VM，λn 为正')
eq(10,'slope','转换区小信号增益','slope=0-(kn*sn*wnratio+kp*sp*wpratio)/(id*(ln+lp))','按作业近似，λp 取绝对值，斜率应小于 −1',lambda p:p['slope']<-1)
eq(10,'vih','输入高电平下限','vih=vm-vm/slope','假设 VOL=0，斜率小于 −1',lambda p:p['slope']<-1)
eq(10,'vil','输入低电平上限','vil=vm+(vdd-vm)/slope','假设 VOH=VDD，斜率小于 −1',lambda p:p['slope']<-1 and p['vm']<p['vdd'])
eq(10,'nmh','高电平噪声容限','nmh=voh-vih','输出高电平减接收端输入高电平下限，负值表示不兼容')
eq(10,'nml','低电平噪声容限','nml=vil-vol','接收端输入低电平上限减输出低电平')
eq(10,'load','总负载电容','cl=cdp+cdn+cgn+cgp+cw','等效电容已折算至同一输出节点')
eq(10,'tphl','下降传播延时','tphl=520*cl*vdd/(kn*wnratio*sn*(vdd-vtn-sn/2))','作业 0.52 近似，0.5VDD≥VDSATn，过驱动足够',lambda p:p['vdd']/2>=p['sn'] and p['vdd']-p['vtn']>=p['sn'])
eq(11,'cox','单位面积氧化层电容','cox=eps*1e9/tox','平板模型，厚度单位为 nm')
eq(11,'gain','工艺跨导系数','kp0=mu*100*cox','迁移率以 cm²/(V·s) 输入，结果用 μA/V²')
eq(11,'beta','器件增益系数','beta=kp0*size','器件增益为工艺参数乘宽长比')
eq(11,'size','宽长比','size=width/len','使用有效沟长')
eq(12,'linear','同尺寸串联 NMOS 电流','id=beta*vd*(vg-vt-vd/2)/n','长沟道线性区 0≤VD<VG−VT，体效应与调制忽略',lambda p:p['vd']<p['vg']-p['vt'])
eq(13,'base_area','底板面积','area=width*drain','使用漏扩散区长度 LD，区分设计栅长 Ld')
eq(13,'wall_area','三面侧壁面积','sidearea=xj*(width+2*drain)','不计沟道一侧，采用结深 xj')
eq(13,'potential','内建电势','vbi=thermal*log(na*nd/ni**2)','同温条件，三个掺杂浓度使用相同单位')
eq(13,'cj','突变结单位面积电容','cj=sqrt(q*esi*1e6*na*nd/(2*(na+nd)*(vbi+vr)))','反偏为外加电压，cm⁻³ 换为 m⁻³。侧壁处用沟阻层浓度代替 NA')
eq(13,'base_cap','底板结电容','cbase=cj*area*1000','面密度用 F/m²，面积用 μm²')
eq(13,'wall_cap','侧壁结电容','cside=cj*sidearea*1000','使用侧壁的面密度与侧壁结面积')
eq(13,'diff','漏扩散电容','cdiff=cbase+cside','同一外加反偏，分别计算底板与侧壁')
eq(13,'overlap','栅漏覆盖电容','cgd=eps*width*xd*1e12/tox','栅氧厚度用 nm，宽度与重叠长度用 μm，忽略边缘效应')
eq(13,'overlap_cox','覆盖电容的面密度形式','cgd=cox*width*xd*1000','已知栅氧单位面积电容')
eq(14,'fanout','总电扇出','fanout=cl/ci','首级输入和末级负载须用同一单位')
eq(14,'factor','每级尺寸比','factor=fanout**(1/n)','固定级数，均匀最优尺寸比')
eq(14,'stage_delay','单级带载延时','tp1=tp0*(1+factor/gamma)','反相器链作业模型，注意区分本征延时和带载延时')
eq(14,'chain','等努力链总延时','delay=n*tp1','等负载比，每一级的带载延时相同')
eq(15,'ground','单位对地电容','cg=8.854*er*((width-thick/2)/height+6.283185307179586/log10(1+2*height/thick))','按教材截面模型常用对数，W≥T/2',lambda p:p['er']>=1 and p['width']>=p['thick']/2)
eq(15,'coupling','单位侧向电容','coupling=8.854*er*((thick-width/2)/space+6.283185307179586/log10(1+2*space/width))','按教材截面模型常用对数，T≥W/2',lambda p:p['er']>=1 and p['thick']>=p['width']/2)
eq(15,'max_cap','最坏单位总电容','cmax=cg+4*coupling','两侧均反向等幅切换。均同向时只有对地电容')
eq(15,'resistance','单位线阻','rline=rho*1e6/(width*thick)','截面均匀，电阻率用 Ω·m')
eq(15,'elmore','均匀裸线 Elmore 延时','tau=rline*cg*length**2/2','忽略端接，cg 代入相应单位总电容，线长用 mm')
eq(16,'mux','互补使能二选一','out=(1-bit)*a+bit*b','bit 为选择信号，a、b 为两路逻辑值',lambda p:all(p[k] in (0,1) for k in ('bit','a','b','out')))
eq(17,'write','寄存器写零尺寸比下界','bound=kp*sp*(vdd/2-vtp-sp/2)/(kn*sn*(0.75*vdd-vtn-sn/2))','仅适用作业图的写入判据及偏置近似',lambda p:p['vdd']/2>p['vtp']+p['sp']/2 and .75*p['vdd']>p['vtn']+p['sn']/2)
eq(17,'latch_delay','一级锁存器延时','delay=tt+tinv','关键路径经过一个传输管和一个反相器')
eq(18,'cin','反相器输入电容','ci=(wn+wp)*cgate','单位宽度栅电容相同')
eq(18,'effort','总路径努力','H=G*B*co/ci','G 为沿路逻辑努力之积，B 为逐级分支比之积',lambda p:p['B']>=1)
eq(18,'optimal','最优级努力','h=H**(1/n)','给定级数，所有级等努力')
eq(19,'prob','高电平概率','p1=ones/mod','等概率遍历每个状态一次')
eq(19,'low_prob','低电平概率','p0=1-p1','二值逻辑')
eq(19,'activity','充电活动率','alpha=rise/mod','一个完整循环内仅数 0→1，包含回卷')
eq(19,'power','动态开关功耗','power=alpha*cl*vdd**2*freq/1000','α 是 0→1 概率，电容 fF，频率 MHz，不含漏电和短路功耗')
eq(20,'period','零偏差最短周期','period=qmax+fmax+setup','单条路径建立约束，多条路径取最大值')
eq(20,'freq','时钟频率','freq=1000/period','周期以 ns 表示')
eq(20,'hold','保持偏差上界','skew=qmin+fmin-hold','偏差定义为接收时钟减发射时钟，负值表示零偏差违例')
eq(20,'setup_bound','固定周期偏差下界','skew=qmax+fmax+setup-period','固定周期建立约束，反向路径需改变偏差符号')
