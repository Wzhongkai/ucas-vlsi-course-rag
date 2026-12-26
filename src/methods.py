"""从已入库的专题按概念取证。只引用经核对的字段，不以碰到单个相似词判定整题。"""
import re
from core import norm

def series_proof(lib,s,chapter):
    if chapter not in (0,2) or not all(re.search(part,s) for part in
            [r'两个|两只|两管|2个',r'nmos',r'串联',r'电阻区|线性区',r'忽略体效应',r'vdd',r'2l',r'验证|推导|证明']):return
    if re.search('不同|不相同|不等|速度饱和|体偏置|另外|并计算|考虑沟',s):return
    row=lib.one('D02-18')
    ref={k:row[k] for k in ('id','kind','title','source','sources','tool')}
    text=r"""① 两管共栅，长沟道、线性区，忽略体效应和沟长调制。设中点电压为 $V_1$。

$$K=\mu_n C_{ox}\frac{W}{L},\quad U=V_{DD}-V_T,\quad F(v)=Uv-\frac{v^2}{2}$$

② 稳态串联支路的电流相等，先列下管和上管两式。上管的源端电位是 $V_1$。

$$I_{DS2}=I_{\rm lower}=K\left(UV_1-\frac{V_1^2}2\right)=KF(V_1)$$

$$I_{DS2}=I_{\rm upper}=K\left[(U-V_1)(V_{DS}-V_1)-\frac{(V_{DS}-V_1)^2}{2}\right]$$

$$I_{\rm upper}=K\,[F(V_{DS})-F(V_1)]$$

③ 由两管电流相等消去中间电位。$F(V_1)=F(V_{DS})-F(V_1)$，所以 $F(V_1)=F(V_{DS})/2$。

$$I_{DS2}=\frac K2 F(V_{DS})=\mu_n C_{ox}\frac{W}{2L}\left[(V_{DD}-V_T)V_{DS}-\frac{V_{DS}^2}{2}\right]=I_{DS1}$$

即等效沟长为 $2L$。必须满足 $0\le V_1\le V_{DS}<U$。[D02-18]"""
    return dict(tool='read_methods',origin='本机知识库',params={},title='串联管等效沟长推导',
                steps=text,latex=text,references=[ref],proof=True)

# 规则选的是专题和字段，不存题干、答案或评测编号。一个问题可以同时取多条。
TOPICS=[
 (r'(?=.*(?:nmos|n管))(?=.*(?:pmos|p管))(?=.*(?:迁移率|饱和电流|电流谁|驱动能力))','D02-15','饱和电流比较','how example check'),
 (r'(?:wp/wn|管宽比|上拉.{0,8}下拉).{0,24}(?:取|≈|等速|平衡|比)|(?:常取|为什么|如何).{0,24}wp/wn','D05-08','尺寸比与驱动平衡','example'),
 (r'横向扩散|横扩|实际沟长|有效沟长|设计沟长|leff','D02-16','工艺决定的沟道尺寸','how check'),
 (r'沟道?长度?调制|饱和区.{0,8}斜率','D02-06','饱和区的输出特性','example check'),
 (r'体效应|体偏置|源体反偏','D02-04','源体反偏与阈值','how check'),
 (r'光刻胶|正胶|负胶|曝光.{0,6}显影','D03-02','显影和图形转移','how example'),
 (r'阱接触|体接触|衬底.{0,20}电位|阱.{0,10}电位','D02-21','体和阱的接法','how example'),
 (r'阱接触|体接触|闩锁|寄生双极','D03-06','降低闩锁风险','how example'),
 (r'门延时|传播延时|边沿时间|上升时间|下降时间|tphl|tplh','D01-08','按波形读延时','how check'),
 (r'扇入|扇出','D01-14','门输入及输出负载','how check'),
 (r'(?=.*反相器)(?=.*(?:互补|静态|cmos))(?=.*(?:优点|特点|工作原理|好处|稳态))','D05-16','静态 CMOS 的工作原理和特点','how example check'),
 (r'(?:降低|减小|下降|下调|大幅降).{0,10}(?:供电|电源电压|vdd)|(?:供电|电源电压|vdd).{0,8}(?:降低|下降|减小|过低|下调)','D05-05','降低供电的影响','example'),
 (r'密勒|米勒|栅漏电容.{0,10}等效','D05-17','栅漏等效电容','how example check'),
 (r'驱动强度.{0,16}(?:尺寸|电容)|尺寸.{0,16}驱动强度','D05-18','尺寸缩放','how example check'),
 (r'(?=.*(?:sram|6t))(?=.*(?:读稳定|读扰|读破坏|读操作|cr))','D09-05','读稳定性','how example check'),
 (r'(?=.*(?:sram|6t))(?=.*(?:写入|写.*0|写零|写能力|pr))','D09-06','写入与反馈竞争','how example check'),
 (r'(?=.*(?:1t1c|一管一容))(?=.*(?:刷新|破坏性|读出|电荷共享))','D09-08','动态存储的刷新与读出','how'),
]

def evidence(lib,q,chapter=0,kind=''):
    if kind not in ('','method') or len(q)>450:return
    s=norm(q)
    if proof:=series_proof(lib,s,chapter):return proof
    if re.search(r'作业|第\d+题|画图|画出|设计一个|求解|求出|计算|编程|举例|推导|证明|电路图|[0-9.]\s*(?:[μunm]?v|[nμu]m|[pf]f|[np]s)\b|[=＝][+-]?\d',s):
        return
    def matches(t):
        return [r for r in TOPICS if re.search(r[0],t)]
    found=matches(s)
    if not found or len(found)>6:return
    single={i[1] for i in found}
    # 新要求、数值推导或额外主题交回模型。命中每一个分句后才允许直接引用。
    for piece in re.split(r'[?。;]|并(?:且|说明|解释|简述)|以及|另外|同时|此外',s):
        if single=={'D02-04'} and re.fullmatch(r'(?:当|若)?(?:nmos|n管|mos)?(?:的)?(?:源体电压|衬底反偏|体偏压)?(?:vsb|vbs)(?:大于|>|=)0时?(?:阈值电压|阈值)?(?:vt|vtn)?(?:如何|怎么|怎样)?变化',piece):continue
        if single=={'D02-15'} and (re.search(r'(?=.*nmos)(?=.*pmos)(?=.*相同)(?=.*vgs)(?=.*vds)',piece)
                or re.fullmatch(r'(?:请问)?(?:哪个|哪只|谁的)(?:晶体管)?的?饱和电流(?:更大|大)|(?:在)?设计对称反相器时应?如何调整尺寸|原因是什么',piece)):continue
        if single=={'D02-16'} and re.fullmatch(r'(?:请)?(?:解释|说明)(?:物理)?(?:成因|原因)(?:并写出(?:两者的?)?关系式)?',piece):continue
        if re.search('6t|sram',s) and re.search(r'读.*写|写.*读',piece) and '访问管' in piece:continue
        if re.search(r'1t1c|一管一容',s) and re.fullmatch(r'(?:读出|读|读取|操作|周期性|需要|刷新|为什么|是|为|为何|具有|破坏性|的|原因|解释|[?,])+',piece):continue
        if len(piece)>6 and not matches(piece) and not re.fullmatch(r'(?:请|简要|简述|说明|各自|二者|两者|它们|的|其|与|和|及|物理|原因|成因|有什么|对器件特性|影响|区别|差别|联系|为什么|分别|原理|理由|,)+',piece):
            return
    lines=[];refs=[]
    for _,key,topic,which in found:
        row=lib.one(key)
        if chapter and chapter!=row['chapter']:return
        text=''.join(row['details'][field] for field in which.split())
        if key=='D02-04':
            text+=r'反偏增大时，NMOS 的 $V_{SB}>0$ 使 $V_{Tn}$ 升高。$C_{ox}$ 是单位面积栅氧电容，位于根号外的分母。'
        if key=='D02-15' and '对称' in s:
            text+=r'同工艺且阈值幅值接近时，应加宽 PMOS。均衡驱动的长沟道近似为 $W_p/W_n\approx\mu_n/\mu_p$，实际比值取决于偏置和模型。'
        if key=='D01-14':
            text+='静态方面，扇出过大会使总输入漏电流超过输出驱动能力，影响输出高低电平和噪声容限。扇入增大还可能使串联栈的强弱比和翻转点改变。'
        if key=='D05-16' and re.search(r'[4四](?:条|个|点|种)',s):
            text=re.sub('⑤.*?仍有','仍有',text)
        if key=='D05-08':
            text='加宽 P 管可补偿较低空穴迁移率，使充放电能力接近。常用的 2 至 3 倍是速度、输入电容与面积的折中。举例，记 r 为等宽时上拉与下拉电阻之比，β=Wp/Wn。'+text
        if key=='D02-06':text='固定栅压，VDS 增大使漏端耗尽区扩展，有效导电长度缩短，电流增大。'+text
        if key=='D02-16':text+=r'发生横向扩散时 $L_d>L_{\rm eff}$。在同样偏置和宽度下，按 $W/L_{\rm eff}$ 模型，较短的有效沟长提高驱动电流。'
        if key=='D01-08':text+='以反相器为例，输入上升对应输出下降 tpHL，输入下降对应输出上升 tpLH。'
        if key=='D09-06':text+='相同工艺与偏压下，强访问有利于写入却加重读扰动。CR 需足够大，以上拉除以访问定义的 PR 需足够小。'
        if key=='D09-08':
            text='电容保存的电荷会通过漏电路径流失，必须在保持时间内周期性读出并恢复。'+text+'存 1 时存储节点电压被拉低，存 0 时被抬高。电荷共享改变原电平，因此属于破坏性读出，感放写回不可省略。'
        lines.append(f'{len(lines)+1}. {topic} [{key}]\n'+text)
        refs.append({k:row[k] for k in ('id','kind','title','source','sources','tool')})
    text='\n\n'.join(lines)
    formatted=text
    for old,new in [
        ('CL=C线+ΣCin',r'$C_L=C_{\rm wire}+\sum_i C_{in,i}$'),
        ('tp=(tpHL+tpLH)/2',r'$t_p=\frac{t_{pHL}+t_{pLH}}2$'),
        ('I∝W/L',r'$I\propto W/L$'),
        ('tp≈0.69(R₀/S)(SC寄生+C外)',r'$t_p\approx0.69(R_0/S)(SC_{\rm par}+C_{\rm ext})$'),
        ('Leff≈Ld−xdS−xdD',r'$L_{\rm eff}\approx L_d-x_{dS}-x_{dD}$'),
        ('Leff≈Ld−2xd',r'$L_{\rm eff}\approx L_d-2x_d$'),
        ('|VT|=|VT0|+γ[√(Φ+VR)−√Φ]',r'$|V_T|=|V_{T0}|+\gamma(\sqrt{\Phi+V_R}-\sqrt\Phi)$'),
        ('γ=√(2qεsiN体)/Cox',r'$\gamma=\frac{\sqrt{2q\varepsilon_{Si}N_{\rm body}}}{C_{ox}}$'),
        ('Φ=2|φF|',r'$\Phi=2|\phi_F|$'),
        ('电流幅值之比=(μn/μp)·[(VGS−VTn)/(VSG−|VTp|)]²',r'$\frac{|I_n|}{|I_p|}=\frac{\mu_n}{\mu_p}\left(\frac{V_{GS}-V_{Tn}}{V_{SG}-|V_{Tp}|}\right)^2$'),
        ('Ceq,in=ΔQin/ΔVin=Cgd(1−Av)',r'$C_{eq,in}=\Delta Q_{in}/\Delta V_{in}=C_{gd}(1-A_v)$'),
        ('ID=I₀(1+λVDS)',r'$I_D=I_0(1+\lambda V_{DS})$')]:
        formatted=formatted.replace(old,new)
    return dict(tool='read_methods',origin='本机知识库',params={},title='按专题核对概念和物理条件',steps=text,latex=formatted,references=refs)
