"""单题工具白名单。工具从本题的检索候选和可验证条件生成，不能指定任意函数或地址。"""
import json, re, math
from bindings import norm, number, plans, NUM
from solvers import solve, schema
from circuits import circuit
from equations import Work,extend,input_cap
from worksheet import register_parts,course_variant

VISUAL={
 'path_gates':('从原图沿目标路径读门名。不要把旁支门算为下一级。相同负载的总支路数写在分叉前驱门的位置。',
    dict(gates='逐级门名，INV、NANDn 或 NORn，英文逗号分隔，保留门输入数',branches='逐级分支比，未分叉填1，英文逗号分隔',cin='首级每输入电容 fF',cout='最终负载 fF')),
 'select_paths':('观察每个静态门的输出节点与地之间的无泡 NMOS。若两只 NMOS 左右并排且两端共线，填 parallel。若沿同一竖支路上下叠放，填 series。不要根据 PMOS 的位置填写。单个 NMOS 填 single。只抄标注，不写结果。',
    dict(upper='上路无泡下拉管栅极输入字母，用逗号隔开',upper_layout='上路接地 NMOS 排列',lower='下路无泡下拉管栅极输入字母，用逗号隔开',lower_layout='下路接地 NMOS 排列',top_enable='上路传输门不带泡 NMOS 的栅信号',bottom_enable='下路传输门不带泡 NMOS 的栅信号，带横线用 ! 前缀')),
 'clock_edge':('只读图中主从锁存器输入开关的类型与栅标签。从左到右，顶上横线和感叹号都表示 !CLK。单个传输管栅极无圆圈为 NMOS、有圆圈为 PMOS。不自行判断边沿。',
    dict(master='第一级开关类型 NMOS 或 PMOS',gate1='第一级控制标签 CLK 或 !CLK',slave='第二级开关类型 NMOS 或 PMOS',gate2='第二级控制标签 CLK 或 !CLK')),
 'tree':('按节点编号从 1 开始，逐个沿其电阻向左追溯到最近的节点，Vin 的编号为 0。四个字段都只填数字或英文逗号，不写单位。每个参数序列都包括旁支，不包含根。',
    dict(parents='各节点的直接父节点编号，逗号分隔',res='R1,R2,... 数值，单位 kΩ',caps='C1,C2,... 数值，单位 fF',node='目标节点编号')),
 'feedback_fig':('只读图中两个组合逻辑框（正向 Logic 1 和反向 Logic 2）标注的最大和最小延时数值，单位 ns，只填数字。',
    dict(fmax='正向逻辑 Logic 1 最大延时 Tmax (ns)',fmin='正向逻辑 Logic 1 最小延时 Tmin (ns)',rmax='反向逻辑 Logic 2 最大延时 Tmax (ns)',rmin='反向逻辑 Logic 2 最小延时 Tmin (ns)')),
}
TEXT_COMPLETE={'rc','gain','mos','ratio','vm','tphl','wire_geom','chain','share','counter','feedback','booth','memory','junction'}
ENUMS={'master':['NMOS','PMOS'],'slave':['NMOS','PMOS'],'gate1':['CLK','!CLK'],'gate2':['CLK','!CLK'],
       'upper_layout':['single','parallel','series'],'lower_layout':['single','parallel','series']}
def visual_fields(fields):
    props={}
    for k,v in fields.items():
        props[k]=field('integer' if k=='node' else 'number' if k in ('cin','cout','fmax','fmin','rmax','rmin') else 'string',v)
        if k in ENUMS:props[k]['enum']=ENUMS[k]
    return props
def field(kind,desc):return dict(type=kind,description=desc)
def declaration(name,description,fields):
    return {'type':'function','function':{'name':name,'description':description,'parameters':{
        'type':'object','properties':fields,'additionalProperties':False,'required':list(fields)}}}

def visual_tool(name,args,q):
    s=norm(q)
    args=dict(args)
    for key in ('parents','caps','res','gates','branches','upper','lower'):
        if isinstance(args.get(key),list):args[key]=','.join(map(str,args[key]))
        if key in args:args[key]=args[key].strip().strip('[]').replace('，',',')
    if name=='path_gates':
        labels=re.sub(r'\bINV(?:ERTER)?\s+[A-Z]\b','INV',args['gates'].upper())
        gates=re.split(r'[,，、\s→>-]+',labels.strip())
        b=re.split(r'[,，、\s]+',args['branches'].strip())
        same=re.search(r'(?:分支处|分叉处|驱动)\s*([两二三四五六七八九2-9])\s*个?\s*(?:相同的?)?\s*(nand[2-9]|nor[2-9]|inv)',s)
        if same and '相同' in s:
            total=int(same[1]) if same[1].isdigit() else '零一二三四五六七八九'.index(same[1].replace('两','二'))
            # 读图若列入了并行门，只有在分支比的长度、分叉位置与题干数量均能相互校验时才合并。
            if len(gates)==len(b)+total-1:
                positions=[i for i in range(1,len(b)) if gates[i:i+total]==[same[2].upper()]*total and float(b[i-1])==total]
                if len(positions)==1:
                    i=positions[0];gates=gates[:i+1]+gates[i+total:]
        if len(b)+1==len(gates) and number(s,'cout','ff') and same and any(float(x)>1 for x in b):
            b.append('1')
        if not 1<=len(gates)<=32 or len(gates)!=len(b):raise ValueError()
        g=[]
        for t in gates:
            if t in ('INV','NOT'):g.append('1');continue
            m=re.fullmatch(r'(NAND|NOR)([2-9])',t)
            if not m:raise ValueError()
            inputs=int(m[2]);g.append(f"{inputs+2 if m[1]=='NAND' else 2*inputs+1}/3")
        wn=number(s,'wn','um');wp=number(s,'wp','um');cg=number(s,'cg','ff')
        ci=number(s,'cin','ff');co=number(s,'cout','ff')
        if None not in (wn,wp,cg) and gates[0]=='INV':ci=(wn+wp)*cg
        if same and gates.count(same[2].upper())==1:
            offset=gates.index(same[2].upper())-1
            if offset>=0:
                total=int(same[1]) if same[1].isdigit() else '零一二三四五六七八九'.index(same[1].replace('两','二'))
                if sum(float(x)!=1 for x in b)<=1 and '相同' in s:b=['1']*len(gates)
                b[offset]=str(total)
        if len(b)>1 and all(float(i)==1 for i in b) and ('分支' in q or '旁路' in q):
            raise ValueError('复核分支，题干明确有旁支。')
        a=dict(g=','.join(g),b=','.join(b),cin=ci or args['cin'],cout=co or args['cout'])
        r=solve('effort',a)
        route=' → '.join(gates)
        content=route+'\n\n'+r'$$g_{INV}=1,\quad g_{NAND_n}=\frac{n+2}{3},\quad g_{NOR_n}=\frac{2n+1}{3}$$'
        if None not in (wn,wp,cg) and gates[0]=='INV':content+='\n\n'+input_cap(wn,wp,cg)
        extend(r,route+f"。g={a['g']}，b={a['b']}，Cin={a['cin']} fF，Cout={a['cout']} fF。",content,before=True)
        r['covers']=2
    elif name=='clock_edge':
        gates=[]
        for t,k in [('master','gate1'),('slave','gate2')]:
            typ=args[t].strip().upper();gate=re.sub(r'[~¬]','!',args[k].strip().upper())
            if typ not in ('NMOS','PMOS') or gate not in ('!CLK','CLK'):raise ValueError()
            gates.append(int((typ=='NMOS')^(gate=='!CLK')))
        a,b=gates
        if a==b:raise ValueError('两级同相，不能判成普通互补主从触发器。')
        steps='。'.join(f"{'主' if t=='master' else '从'}级 {args[t]} 栅接 {args[k]}，CLK={z} 时导通，{'高电平透明，是正' if z else '低电平透明，是负'}锁存器" for z,t,k in [(a,'master','gate1'),(b,'slave','gate2')])
        steps+=f"。CLK 从 {a} 变为 {b} 时主级关断保持、从级打开传出，故为{'上升' if b else '下降'}沿触发。"
        e=Work()
        e.text('NMOS 栅为高时导通，PMOS 栅为低时导通。分别代入主从两级的栅信号。')
        e.math(r'\mathrm{CLK}_{M,\rm on}='+str(a)+r',\qquad \mathrm{CLK}_{S,\rm on}='+str(b))
        e.text(steps)
        r=dict(tool=name,params=args,title='主从锁存器与触发边沿',ref='7',steps=steps,latex=e.body())
        if args['master'].upper()==args['slave'].upper()=='NMOS':
            extra=register_parts(s)
            if extra:
                extend(r,str(extra),extra.latex)
                r['covers']=4
    elif name=='select_paths':
        def net(k):
            vs=re.split(r'[,、\s]+',args[k])
            layout=args[k+'_layout']
            if not all(re.fullmatch(r'!?[A-Za-z]',v) for v in vs) or (layout=='single')!=(len(vs)==1):raise ValueError()
            return {'series':'&','parallel':'+','single':''}[layout].join(vs)
        r=solve('mux',dict(upper=net('upper'),lower=net('lower'),en0=args['top_enable'],en1=args['bottom_enable'],rhs=''))
        r['steps']=r['steps'].split('F 为工具结果')[0].strip()
        r['latex']=r['latex'].split('\n\n|')[0].replace('若提供待校验式，G 为该式。','')
    elif name=='tree':
        if target:=re.search(r'(?:node|节点)\s*(\d+)',s):args['node']=int(target[1])
        r=solve(name,args)
        a=r['params']
        extend(r,f"按节点顺序，父节点 {a['parents']}，各支路 R={a['res']} kΩ，各节点 C={a['caps']} fF。目标节点 {a['node']}。",before=True)
    elif name=='feedback_fig':
        fmax,fmin,rmax,rmin=[float(args[k]) for k in ('fmax','fmin','rmax','rmin')]
        qmax=number(s,r'tc[- ]?q\s*,?\s*max','ns');qmin=number(s,r'tc[- ]?q\s*,?\s*min','ns')
        setup=number(s,'tsetup|tsu|建立时间','ns');hold=number(s,'thold|th|保持时间','ns')
        if None in (qmax,qmin,setup,hold) or fmin>fmax or rmin>rmax or min(fmin,rmin)<0:raise ValueError()
        base=qmax+max(fmax,rmax)+setup
        r=solve('feedback',dict(fmax=fmax,fmin=fmin,rmax=rmax,rmin=rmin,qmax=qmax,qmin=qmin,setup=setup,hold=hold,period=base))
        margin=qmin+min(fmin,rmin)-hold
        prefix=f'图中读取正向逻辑 Tmax={fmax:g} ns、Tmin={fmin:g} ns，反向逻辑 Tmax={rmax:g} ns、Tmin={rmin:g} ns。'
        hdr=(f'零偏差最短周期 Tmin={base:g} ns，最高频率 fmax={1000/base:.7g} MHz。仅按保持约束两向取较小容限，最大时钟偏差 {margin:g} ns。'
             if margin>=0 else '零偏差时保持违例，单靠降频无法修复。')
        extend(r,prefix+hdr,before=True)
        r['covers']=2
    else:raise ValueError()
    r['origin']='按图中识别的参数复算'
    extend(r,'按模型读到的标注与接线计算，请对照原图。',before=True)
    return r

def from_text(t,params,q):
    """非预绑定的工具必须给出完整参数。校验所有数字都能追溯到题干，禁止自动落到示例值。"""
    s=norm(q)
    if t in ('truth','mux'):
        logic=lambda x:re.sub(r'[\s&*·()]','',x.upper().replace('¬','!').replace('~','!').replace('⊕','^'))
        if any(not isinstance(v,str) or logic(v) not in logic(q) for v in params.values()):raise ValueError()
    else:
        tokens=re.findall(NUM,s)
        if not tokens:raise ValueError()
        values={float(v) for v in tokens}
        # 单位换算必须与字段名称一致。题设声明忽略相应项时才额外允许零值。
        fields={'tox':('tox|栅氧厚度','nm'),'w':('w|线宽','um'),'s':('s|间距','um'),
                'h':('h|离地高度','um'),'t':('t|线厚','um'),'length':('l|线长','um'),
                'ls':(r'ls\s*=\s*ld|ls','um'),'xd':('xd','um'),'xj':('xj','um'),
                'cl':('cl|负载电容','ff'),'rs':('rs|驱动电阻','ohm'),'mhz':('f|频率','mhz'),
                'vdd':('vdd','v'),'kn':(r"un\s*cox|k'\s*n",'ua'),'kp':(r"up\s*cox|k'\s*p",'ua')}
        for k,v in params.items():
            if isinstance(v,bool):raise ValueError()
            if isinstance(v,str) and t=='booth' and k=='bits':
                if v not in s:raise ValueError()
                continue
            if isinstance(v,(int,float)):
                if k in fields:
                    expected=number(s,*fields[k],absolute=k in ('kp','kn'))
                    if expected is not None:
                        if not math.isclose(float(v),expected,rel_tol=1e-7):raise ValueError()
                        continue
                if not v and k in ('ln','lp','lam') and re.search(r'(?:忽略|不计|不考虑)\s*(?:沟道?(?:长度?)?调制|lambda)',s):continue
                if not v and k in ('rs','cl') and re.search('裸线|仅导线|不计驱动和负载',s):continue
            for part in re.split(r'[,，、\s]+',str(v).strip()):
                if re.fullmatch(r'\d+/\d+',part) and part in s:continue
                if not re.fullmatch(NUM,part) or float(part) not in values:raise ValueError()
            # 标量的显式同名绑定优先，防止相同题目中数字互换。
            if len(k)>1 and isinstance(v,(float,int)):
                bound=number(s,re.escape(k))
                if bound is not None and not math.isclose(float(v),bound,rel_tol=1e-6):raise ValueError()
    r=solve(t,params)
    r['origin']='模型选参复算'
    return r

def summary(r):
    steps=r['steps']
    if r['tool'] in ('truth','mux'):steps=steps.split('优先级从高到低')[0]
    return r['title']+'\n'+steps[:1900]

class Session:
    def __init__(self,packet):
        self.q=packet['query']
        self.require_answer=False
        self.image=bool(packet.get('image_attached'))
        self.manual=bool(packet.get('calculations'))
        self.drawing=None if self.image else circuit(self.q)
        self.worksheet=bool(packet.get('worksheet'))
        raw_known={} if self.manual else packet.get('goals') or packet.get('worksheet') or plans(self.q)
        if self.image:
            # 贴图只是示意框图/截面图时，若文字题干已完整绑定了纯文本算具，仍保留并优先计算。
            cv={} if self.manual else course_variant(self.q)
            if 'worksheet_15' in cv:
                self.known={'worksheet_15':cv['worksheet_15']}
                self.worksheet=True
            else:
                self.known={k:v for k,v in raw_known.items() if k in TEXT_COMPLETE or k.startswith('worksheet_')}
            if not self.known and packet.get('methods') and packet['methods'].get('proof'):
                self.known={'read_methods':packet['methods']}
        else:
            self.known=raw_known
        self.tools={}
        self.trace=[]
        self.results={}
        self.count=0
        self.diagram_used=False
        self.spec=schema()
        if self.manual:return
        q=self.q
        if self.drawing:
            self.tools['draw_circuit']=declaration('draw_circuit','按原题布尔式画图、核验串并联和反相、统计管数并检查真值表。表达式已从题目读取。',{})
            if not self.known:return
        # 图像模型从题图读到的接线与题干数值分开标明；仅在纯文本算具未覆盖时才启用视觉读图工具。
        if self.image and not self.known:
            for pattern,t in [(r'主从|锁存器|触发沿','clock_edge'),
                              (r'传输门|二选一|二路选通|选择器|\bMUX\b|CMOS\s*电路.*逻辑|逻辑函数|逻辑功能','select_paths'),
                              (r'逻辑努力|路径努力|门努力','path_gates'),
                              (r'RC\s*树|(?:节点|node)\s*\d+.*Elmore|Elmore.*(?:节点|node)\s*\d+','tree'),
                              (r'反馈|双向','feedback_fig')]:
                if re.search(pattern,q,re.I):
                    if t in VISUAL:
                        desc,fields=VISUAL[t]
                        self.tools[t]=declaration(t,desc,visual_fields(fields))
                    else:self.offer(t)
                    break
            return
        if packet.get('methods') and (not packet.get('part_evidence') or self.known):
            self.known['read_methods']=packet['methods']
        for t,item in self.known.items():
            self.tools[t]=declaration(t,item['title']+'。题设量及单位已由本机绑定，直接用空对象调用。',{})
        if self.known:return
        data=norm(q)
        # 概念、题号与只有制式/器件编号的句子没有计算参数。
        quantitative=bool(re.search(r'\d\s*(?:[munpfa]?v\b|[kmg]?hz|[npfu]f\b|[mun]m\b|[nupf]s\b|[k]?ω|%|伏|欧姆|飞法)|[a-z][a-z0-9]*\s*[=:]\s*[+-]?\d|[01]{4,}|(?:[a-z]\s*)[⊕&+]\s*[a-z]',data))
        if quantitative:
            for t in packet.get('tools',[])[:6]:
                if t in self.spec:self.offer(t)
    def offer(self,t):
        z=self.spec[t]
        props={f['name']:field('string' if isinstance(f['default'],str) else 'integer' if isinstance(f['default'],int) else 'number',f['label']) for f in z['fields']}
        self.tools[t]=declaration(t,z['title']+'。参数必须来自题目，不得借用参考算例。',props)
    def reset(self):
        self.results.clear();self.trace.clear();self.count=0;self.diagram_used=False
    def execute(self,name,args):
        self.count+=1
        if self.count>6:return '已达到工具调用上限，请根据已有结果作答。'
        try:
            if name not in self.tools or not isinstance(args,dict) or len(json.dumps(args,allow_nan=False))>3500:raise ValueError()
            fields=self.tools[name]['function']['parameters']['properties']
            if name=='draw_circuit' and set(args)=={'expression'}:
                # 有些模型重复发送已经绑定的式子。仅接受与原式逐符号相同的冗余字段。
                def expr(t):
                    return re.sub(r'\s+','',t).upper().replace('XOR','^').replace('⊕','^').replace('*','&').replace('·','&').replace('¬','!')
                given=expr(args['expression']);bound=expr(self.drawing['expr'])
                if not given or given not in (bound,bound.split('=',1)[-1]):raise ValueError()
                args={}
            if set(args)!=set(fields):raise ValueError()
            if name=='draw_circuit':
                value=self.drawing['steps']; self.diagram_used=True
            else:
                if name in self.known:r=self.known[name]
                elif self.image:r=visual_tool(name,args,self.q)
                else:r=from_text(name,args,self.q)
                self.results[name]=r
                value=summary(r)
            self.trace.append(dict(name=name,ok=True))
            return value
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RecursionError,IndexError,AssertionError):
            self.trace.append(dict(name=name if isinstance(name,str) and name in self.tools else 'unknown',ok=False))
            return '调用被拒绝。请复核工具名称、字段、单位和原题数据。没有依据就说明缺项，不得补造。'
    def complete(self):
        extra=[]
        if self.drawing and not self.diagram_used:
            self.diagram_used=True
            self.trace.append(dict(name='draw_circuit',ok=True,automatic=True))
            extra.append(self.drawing['steps'])
        for name,r in self.known.items():
            if name not in self.results:
                self.trace.append(dict(name=name,ok=True,automatic=True))
                self.results[name]=r;extra.append(summary(r))
        # 依赖项的显示顺序固定为计算顺序，不采用不同模型的返回次序。
        self.results={**self.known,**self.results}
        return '\n'.join(extra)
    def backup(self):
        self.complete()
        return '\n\n'.join(([self.drawing['steps']] if self.drawing else [])+[summary(r) for r in self.results.values()])
    def closed_solution(self):
        """可直接交付的完整计算/接线题。附加论述与开放题留给生成模型。"""
        if self.require_answer:return ''
        parts=re.findall(r'\(\s*[1-9]\s*\)|(?:^|\n)\s*[1-9][)、]',norm(self.q))
        if self.known and all(r.get('by_goal') for r in self.known.values()):return self.backup()
        if self.worksheet:
            if any(r.get('covers') for r in self.known.values()) and len(parts)>sum(r.get('covers',1) for r in self.known.values()):return ''
            return self.backup()
        if len(parts)>1:
            counts={'counter':3,'chain':2,'feedback':2,'effort':2}
            capacity=sum(r.get('covers',counts.get(r['tool'],1)) for r in (self.known or self.results).values())
            if self.drawing:capacity+=len(self.drawing.get('modes',[self.drawing['mode']]))
            if len(parts)>capacity:return ''
        if self.image and 'clock_edge' in self.results:
            if self.results['clock_edge'].get('covers')==4:return self.backup()
            if re.search('写入|写零|尺寸比|建立时间|保持时间|如何|t_{0,1}(?:cq|su|hold)',self.q,re.I):return ''
        if self.image and self.results and all(r.get('covers') for r in self.results.values()) and not re.search('另外|除此之外|证明|设计步骤',self.q):return self.backup()
        if 'read_methods' in self.known:
            if self.known['read_methods'].get('proof'):return self.backup()
            if re.search('写入时间|波形图|画图|局限|设计步骤|保持裕度|计算|详述|英语|英文|分点|对比表|用表|用图|段落|一句话|字以内|优缺点|还需|改进|推广|反例|另外',self.q):return ''
            return self.backup()
        if re.search('比较|简述|论述|请评价|另外|除此之外|还需|给出建议|优缺点|解释原因|证明|改进|推广|为什么需要|有哪些',self.q):
            return ''
        if self.image and self.results:return self.backup()
        if self.drawing and not self.known and not re.search('波形|时序|功耗|噪声|延[迟时]|尺寸|版图设计',self.q):
            return self.backup()
        if self.known and not re.search('简答|概念|为什么|解释|如何|说明|波形|原理|稳定性|举例|画出|证明|刷新|设计方法|需要哪些|原因|工艺步骤',self.q):
            if any(x in self.known for x in ('share','booth','counter','chain','rc','feedback','wire_geom','effort','junction','gain','ratio','tphl','mos','memory')):
                return self.backup()
        return ''
    def attach(self,packet):
        if self.drawing:packet['diagram']=self.drawing
        if self.results:packet['calculations']=list(self.results.values())
        if self.trace:packet['tool_trace']=self.trace
        return packet
