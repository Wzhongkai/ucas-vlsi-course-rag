"""课程符号转换。人读形式保留大小写和极性，解析形式只送入参数提取。"""
import math,re,unicodedata

COMMANDS={
    'alpha':'α','beta':'β','mu':'μ','gamma':'γ','epsilon':'ε','varepsilon':'ε','tau':'τ',
    'phi':'φ','varphi':'φ','lambda':'λ','rho':'ρ','Delta':'Δ','delta':'δ','theta':'θ',
    'Omega':'Ω','omega':'ω','times':'×','cdot':'·','to':'→','rightarrow':'→','approx':'≈',
    'leq':'≤','geq':'≥','pm':'±','sqrt':'√','infty':'∞','prime':"'",'ln':'ln','log':'log',
}
SUPER='⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺'
SUPMAP=str.maketrans(SUPER,'0123456789-+')
GREEK={v:'\\'+k for k,v in COMMANDS.items() if k not in ('sqrt','ln','log','prime','varphi','epsilon','rightarrow')}
# 保留器件的代数符号。PMOS 只在使用幅值的计算器内取绝对值。
TEX={'VDD':'V_{DD}','VSS':'V_{SS}','VTn':'V_{Tn}','VTp':'V_{Tp}','VDSATn':'V_{DSATn}','VDSATp':'V_{DSATp}',
     'VT':'V_T','VT0':'V_{T0}','VSB':'V_{SB}','VBS':'V_{BS}','VGS':'V_{GS}','VSG':'V_{SG}','VDS':'V_{DS}',
     'VSD':'V_{SD}','VD':'V_D','VB':'V_B','VM':'V_M','Vin':'V_{in}','Vout':'V_{out}','Vov':'V_{ov}',
     'VOH':'V_{OH}','VOL':'V_{OL}','VIH':'V_{IH}','VIL':'V_{IL}','NMH':'NM_H','NML':'NM_L',
     'ID':'I_D','Isat':'I_{sat}','Cox':'C_{ox}','CL':'C_L','Ci':'C_i','Cin':'C_{in}','Cout':'C_{out}',
     'Cgd':'C_{gd}','Cgs':'C_{gs}','Cdiff':'C_{diff}','Ceq':'C_{eq}','Cc':'C_c','Cj0':'C_{j0}',
     'tox':'t_{ox}','xd':'x_d','xs':'x_s','xj':'x_j','LD':'L_D','Ld':'L_d','LS':'L_S','Leff':'L_{eff}',
     'Wn':'W_n','Wp':'W_p','Ln':'L_n','Lp':'L_p','NA':'N_A','ND':'N_D','NA+':'N_{A+}','ni':'n_i',
     'μn':'\\mu_n','μp':'\\mu_p','μnCox':'\\mu_n C_{ox}','μpCox':'\\mu_p C_{ox}',"k'n":"k'_n","k'p":"k'_p",
     'λn':'\\lambda_n','λp':'\\lambda_p','εox':'\\varepsilon_{ox}','εsi':'\\varepsilon_{si}',
     'εr':'\\varepsilon_r','φF':'\\phi_F','φ0':'\\phi_0','φT':'\\phi_T','Δt':'\\Delta t','ΔV1':'\\Delta V_1','ΔV2':'\\Delta V_2',
     'tpHL':'t_{pHL}','tpLH':'t_{pLH}','tp0':'t_{p0}','tp1':'t_{p1}','tp':'t_p','tcq,max':'t_{cq,max}',
     'tcq,min':'t_{cq,min}','tsetup':'t_{setup}','thold':'t_{hold}','tclk':'t_{clk}','fclk':'f_{clk}',
     'α01':'\\alpha_{01}','Psw':'P_{sw}','Pdyn':'P_{dyn}','RC':'RC','Req':'R_{eq}'}
TEX.update(GREEK)
STD={k.lower():k for k in TEX if k not in ('LD','Ld') and len(k)>1}
TOKEN=re.compile(r"(?<![A-Za-z])(?:"+'|'.join(re.escape(t) for t in sorted(TEX,key=len,reverse=True))+r")(?![A-Za-z])",re.I)
GLOSS={
    'LD':'漏扩散区长度，用于底板面积和侧壁周长。','Ld':'设计栅长，用于求有效沟长。',
    'xd':'横向扩散或重叠长度。','xj':'结深。侧壁面积由有效周长乘结深得到。','tox':'栅氧厚度。',
    'NA+':'沟道阻挡层的受主浓度。','NA':'衬底受主浓度。','ND':'施主浓度。',
    'VTp':'保留 P 管阈值符号，只有幅值公式才取绝对值。','VDSATp':'P 管速度饱和电压，保留原始极性。',
    'VSG':'按同一器件参考点，VSG = −VGS。','VSD':'按同一器件参考点，VSD = −VDS。',
    'VBS':'VBS = −VSB，体效应公式中要核对参考方向。','τ':'一阶集总 RC 充放电时 τ = RC。',
    'CL':'负载电容。','Cox':'通常指单位面积栅氧电容，Cox = εox / tox。','α01':'每周期发生低到高跳变的概率。',
    'tpHL':'输出由高到低的传播延时。','tpLH':'输出由低到高的传播延时。',
    'NMH':'高电平噪声容限 NMH = VOH − VIH。','NML':'低电平噪声容限 NML = VIL − VOL。',
    'μnCox':"等价于工艺跨导系数 k′n，不含 W/L。",'μpCox':"对应 k′p，先核对课程的正负号约定。",
    "k'n":"k′n = μn Cox，不含 W/L。","k'p":"按幅值比较时 |k′p| = μp Cox。",
}
def logic_marks(s):
    # 预组字符 Ā 与字母后组合横线等价。不能把反号作用域从一项扩到一组。
    s=unicodedata.normalize('NFD',s)
    return unicodedata.normalize('NFC',re.sub(r'([a-zA-Z])[\u0304\u0305]',r'!\1',s))

def standardize(s):
    """手写、OCR 和 Markdown 输入共用。只规范写法，不解算、不改变符号正负号。"""
    s=logic_marks(s)
    if re.search(r'\\(?:bar|overline|neg|lnot|oplus)|[¬⊕⊙∧∨]',s):
        for _ in range(12):
            s,n=re.subn(r'\\(?:overline|bar)\s*\{([^{}]*)\}',r'!(\1)',s)
            if not n:break
        s=re.sub(r'\\(?:bar|overline|neg|lnot)\s*([a-zA-Z])',r'!\1',s)
        for a,b in [(r'\oplus','⊕'),(r'\land','&'),(r'\lor','+'),('¬','!'),('∧','&'),('∨','+')]:s=s.replace(a,b)
    s=re.sub('['+SUPER+']+',lambda m:'^'+m[0].translate(SUPMAP),s)
    s=unicodedata.normalize('NFKC',s).replace('−','-').replace('–','-').replace('′',"'").replace('’',"'").replace('∙','·')
    s=re.sub(r'\\(?:mathrm|textrm|operatorname|text|mathbf|mathit|mathsf|left|right)\b','',s)
    s=re.sub(r'\\(?:[,;! ]|quad\b|qquad\b|[()[\]])','',s).replace('$','')
    s=re.sub(r'\\([A-Za-z]+)',lambda m:COMMANDS.get(m[1],m[0]),s)
    def frac(m):
        def group(t):
            t=t.strip()
            return '('+t+')' if re.search(r'(?<!\^)[+\-·×*/]|\s+|μ[np]\s*C',t) else t
        return group(m[1])+'/'+group(m[2])
    # 标量相乘要与更长的变量名分开。保留分数的两层花括号直至拆完分子、分母。
    s=re.sub(r'_\{\{([a-zA-Z0-9,→]+)\}\}',r'_{\1}',s)
    s=re.sub(r'(_\{[a-zA-Z0-9,→]+\})(?=[a-zA-Zα-ωΔ])',r'\1·',s)
    for _ in range(4):
        old=s
        s=re.sub(r'([a-zA-Zα-ωΔ])\s*_\s*\{\s*([a-zA-Z0-9+,→\- ]+)\}',lambda m:m[1]+m[2].replace(' ',''),s)
        s=re.sub(r'\^\s*\{([+\-]?\d+|\+|\'|−)\}',r'^\1',s)
        s=re.sub(r'\\(?:d?frac|tfrac)\s*\{([^{}]*)\}\s*\{([^{}]*)\}',frac,s)
        if old==s:break
    s=re.sub(r'\{([a-zA-Zα-ωΔΩ0-9]+(?:\^[+\-]?\d+)?)\}',r'\1',s)
    s=re.sub(r'(?<=[A-Za-zα-ωΔ])_(?=[A-Za-z0-9])','',s)
    s=re.sub(r'(?<=\d)\s*[×xX·*]\s*10\s*\^?\s*([+\-]?\d+)',r'e\1',s)
    s=re.sub(r'(?<![\d.])10\s*\^\s*([+\-]?\d+)',r'1e\1',s)
    s=re.sub(r'\b[Nn][Aa]\^\+',r'NA+',s)
    s=re.sub(r'([kK])\^?\'\s*_?([npNP])',lambda m:"k'"+m[2].lower(),s)
    s=re.sub(r'([kK])([npNP])\^?\'',lambda m:"k'"+m[2].lower(),s)
    s=re.sub(r'(?i)(?<![a-z])v(?:th|t),?([np])(?![a-z])',lambda m:'VT'+m[1].lower(),s)
    s=re.sub(r'(?i)(?<![a-z])vd,?sat,?([np])',lambda m:'VDSAT'+m[1].lower(),s)
    s=re.sub(r'(?i)(?<![a-z])(?:μ|u)([np])\s*[·×*]?\s*cox',lambda m:'μ'+m[1].lower()+'Cox',s)
    s=re.sub(r'α(?:0(?:→|->)?1|0,1)',r'α01',s)
    s=re.sub(r'(?<=\d)\s*[uμ]\s*(?=[mMAFWVs](?![a-zA-Z]))','μ',s)
    s=re.sub(r'(?<=\d)\s*(?:μ|u)([AFm])\s*/\s*([Vμ])',r'μ\1/\2',s)
    s=re.sub(r'(?:δ|Δ)\s+([Vvt])',r'Δ\1',s)
    s=re.sub(r'(?i)(?<![a-z])eps(?:ilon)?(ox|si|r)(?![a-z])',lambda m:'ε'+m[1].lower(),s)
    return s

def parser_form(s):
    s=standardize(s)
    s=re.sub(r'α01(?=\s*(?:[=:]|为|取))','α',s)
    s=re.sub(r'(?i)(?<![a-z])Pdyn(?=\s*=)','psw',s)
    s=re.sub(r'(?<=\d)\s*MΩ','megaΩ',s)
    # 同一器件反向端电压只转换显式赋值，幅值表达式与原始证据不改。
    def flip(m):
        sym={'vsg':'VGS','vsd':'VDS','vbs':'VSB'}[m[1].lower()]
        return sym+'='+('' if m[2]=='-' else '-')+m[3]
    s=re.sub(r'(?i)(?<![a-z|])(vsg|vsd|vbs)\s*(?:=|为)\s*([+-]?)(\d*\.?\d+(?:e[+-]?\d+)?)(?=\s*(?:m?v(?![a-z])|[,;。]|$))',flip,s)
    s=re.sub(r'(?<![a-zA-Z])L\s*D\s*(?=(?:=|为|取|:|≈))','漏扩散长度',s)
    return s

def unit_convert(value,source,target):
    from exam_input import convert,canon
    if isinstance(value,bool) or not isinstance(value,(str,float,int)):raise ValueError('请输入数值')
    s=standardize(str(value)).strip().replace(' ','')
    try:n=float(s)
    except ValueError:raise ValueError('请输入数值或科学计数法')
    if not math.isfinite(n):raise ValueError('数值超界')
    def unit(u):
        if not isinstance(u,str) or not u.strip():raise ValueError('请填写原单位与目标单位')
        w=standardize(u).strip().replace(' ','').replace('^','').replace('·','')
        if w in ('cm-3','m-3'):w='/'+w[:-2]+'3'
        if w.startswith('1/'):w=w[1:]
        return canon(w)
    v=convert(n,unit(source),unit(target),False)
    if not math.isfinite(v):raise ValueError('换算结果超界')
    return dict(value=v,unit=target,display=f'{n:.10g} {source} = {v:.10g} {target}')

def explain(raw,terms=None,mode='auto'):
    if not isinstance(raw,str) or not 0<len(raw.strip())<=5000:raise ValueError('请输入 1 到 5000 字的符号、表达式或题目')
    if mode not in ('auto','logic','math'):raise ValueError('未知符号类型')
    from exam_input import normalize
    if mode=='logic' or (mode=='auto' and re.search(r'(?i)(?:布尔|逻辑|电路图|[¬⊕⊙∧∨]|\\(?:bar|overline)|(?<![a-z])(?:out|y|z|f)\s*=\s*[!A-Za-z(~])',logic_marks(raw))):
        from circuits import circuit
        z=circuit(logic_marks(raw))
        if z:
            program=z['formula'].replace('¬','!').replace('·','&').replace('⊕','^')
            return dict(raw=raw,plain=z['formula'],parser=program,markdown='$$'+z['latex']+'$$',mode='logic',
                        entries=[dict(symbol='¬、!、横线或右撇',note='逻辑非。横线覆盖的整组一起取反。'),dict(symbol='·、&、相邻变量',note='与运算。+ 表示逻辑或，⊕ 表示异或。')],
                        warnings=[],rows=z['rows'])
        if mode=='logic':raise ValueError('不能确定逻辑结构，请检查括号、反相范围和输出变量，每次转换一条布尔式')
    plain=standardize(raw);entries={};warnings=[]
    def token(m):
        s=m[0]
        if s=='ln' and re.match(r'\s*(?:\(|\d|$)',m.string[m.end():]):return r'\ln '
        key=s if s in TEX else STD.get(s.lower(),s)
        if key in GLOSS:entries[key]=GLOSS[key]
        return TEX.get(key,s)
    def line(s):
        if not s.strip():return ''
        pieces=[]
        for part in re.split(r'([\u3400-\u9fff，。；：、？！]+)',s):
            if not part:continue
            if re.match('[\u3400-\u9fff，。；：、？！]',part):pieces.append(part);continue
            if '\\' in part or any(ch in part for ch in ('#','&','{','}')):pieces.append(part);continue
            p=TOKEN.sub(token,part)
            p=re.sub(r'(?<![A-Za-z])(\d+(?:\.\d+)?)[eE]([+-]?\d+)',r'\1\\times10^{\2}',p)
            p=re.sub(r'\^([+-]?\d+)',r'^{\1}',p)
            p=re.sub(r'(?<![a-zA-Z\\{])([fpnuμmkMGT]?)(Hz|F|A|V|W|s|m|cm|Ω)(?![a-zA-Z_])',lambda m:(r'\mu ' if m[1]=='μ' else '')+r'\mathrm{'+m[0].replace('μ','').replace('Ω',r'\Omega')+'}',p)
            for k,v in GREEK.items():p=p.replace(k,v+' ')
            p=p.replace('%',r'\%')
            pieces.append(' $'+p.strip()+'$ ' if p.strip() and re.search(r'[A-Za-z0-9\\]',p) else part)
        return ''.join(pieces).strip()
    md='\n\n'.join(line(s) for s in plain.splitlines())
    if re.search(r'\\(?:d?frac|tfrac|sqrt)\b',raw) and not re.search(r'[\u3400-\u9fff\n]',raw):
        formula=raw.strip().strip('$').strip()
        if (formula.startswith(r'\(') and formula.endswith(r'\)')) or (formula.startswith(r'\[') and formula.endswith(r'\]')):
            formula=formula[2:-2]
        if '$' not in formula and formula.count('{')==formula.count('}') and not re.search(r'\\(?:html|href|url|include|def|newcommand|require)',formula):
            md='$$'+formula+'$$'
    if re.search(r'(?:N[AD]\+?|NAsw)\s*(?:=|为)\s*10(?:1\d|20|21)(?!\d)',plain,re.I):
        warnings.append('掺杂浓度疑似丢失上标。请核对原图，例如 1020 是否指 10²⁰。')
    if re.search(r'\d\s*[×xX·*]\s*10\s*[-−]\s*\d',raw):
        warnings.append('按科学计数法识别了省略指数符号的写法，请核对负号和指数。')
    if re.search(r'(?<![a-zA-Z])ld\s*=',plain) and re.search('扩散|电容',plain):
        warnings.append('小写 ld 可能丢失大小写信息。设计沟长请写 L_d，漏扩散区长度请写 L_D。')
    if '反相器链' in plain and re.search('功耗|频率',plain):
        warnings.append('F 为无量纲总扇出。频率建议写 fclk 并注明 Hz、MHz 或 GHz。')
    if re.search(r'\\(?:overline|bar)|[⊕⊙]',raw):
        warnings.append('含逻辑运算或上划线。需要逻辑转换时请单独输入输出式。')
    return dict(raw=raw,plain=plain,parser=normalize(raw,terms),markdown=md,mode='math',
        entries=[dict(symbol=k,note=v) for k,v in entries.items()],warnings=warnings)
