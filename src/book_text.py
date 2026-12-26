"""清理扫描文本的版面空白，保留数学符号，提供适用于中英文教材的术语索引。"""
from collections import Counter
import re
import unicodedata


# 同一行只合并同义词。标记用于召回，不写回原始正文。
_TERMS = """
反相器|反向器|inverter
互补金属氧化物半导体|cmos
阈值电压|阀值电压|门限电压|threshold voltage
开关阈值|开关门限|翻转阈值|switching threshold|trip point
噪声容限|噪音容限|噪声裕量|噪声裕度|noise margin
电压传输特性|电压传输曲线|vtc|voltage transfer characteristic
传播延迟|传播延时|传输延迟|propagation delay
上升时间|rise time
下降时间|fall time
时间常数|time constant
速度饱和|速率饱和|velocity saturation
沟道长度调制|沟长调制|channel length modulation
体效应|衬底效应|body effect
亚阈值|亚门限|subthreshold
栅氧化层|栅氧|gate oxide
晶体管|transistor
源极|源区|source region
漏极|漏区|drain region
扩散电容|diffusion capacitance
重叠电容|交叠电容|覆盖电容|overlap capacitance
侧壁电容|sidewall capacitance
结电容|junction capacitance
寄生电容|parasitic capacitance
负载电容|load capacitance
沟道宽度|channel width
长沟道|long channel
短沟道|short channel
迁移率|mobility
饱和电流|saturation current
传输门|transmission gate
传输晶体管|传输管|pass transistor
上拉网络|上拉电路|pull up network
下拉网络|下拉电路|pull down network
互连|布线互连|interconnect
线延迟|导线延迟|wire delay
串扰|串音|crosstalk
耦合电容|coupling capacitance
埃尔莫尔|艾尔莫|elmore
缓冲器|缓冲级|buffer
分布参数|distributed parameter
电阻电容树|rc树|rc tree
逻辑努力|逻辑功效|logical effort
扇入|fan in
扇出|fan out
路径努力|path effort
关键路径|临界路径|critical path
静态功耗|静态功率|static power
动态功耗|动态功率|开关功耗|dynamic power|switching power
短路功耗|short circuit power
漏电|泄漏|leakage
低功耗|low power
功耗|功率消耗|功率耗散|power dissipation|power consumption
开关活动性|翻转率|开关活动率|switching activity
逻辑门|logic gate
与非门|nand
或非门|nor gate
异或门|异或|xor|exclusive or
同或门|同或|xnor
三态门|三态缓冲器|tri state
动态逻辑|动态电路|dynamic logic|dynamic gate
多米诺|骨牌逻辑|domino
电荷共享|电荷分享|charge sharing
预充电|预充|precharge
多路选择器|多路复用器|数据选择器|multiplexer|mux
组合逻辑|组合电路|combinational logic|combinational network
时序逻辑|时序电路|sequential logic|sequential machine|sequential circuit
逻辑函数|布尔函数|boolean function
布尔代数|逻辑代数|boolean algebra
卡诺图|卡诺映射|karnaugh map|k map
德摩根|摩根定律|反演律|de morgan
真值表|truth table
最小项|minterm
最大项|maxterm
冒险|hazard
加法器|adder
全加器|full adder
半加器|half adder
超前进位|先行进位|carry lookahead|carry look ahead
行波进位|逐位进位|串行进位|ripple carry
进位选择|carry select
进位保留|进位保存|carry save
乘法器|multiplier
译码器|解码器|decoder
编码器|encoder
移位器|shifter
比较器|comparator
数据通路|数据路径|datapath|data path
流水线|流水化|流水作业|pipeline|pipelining
锁存器|锁存电路|latch
触发器|flip flop
寄存器|register
建立时间|设置时间|setup time|set up time
保持时间|维持时间|hold time
时钟偏差|时钟偏斜|时钟歪斜|时钟偏移|clock skew
时钟抖动|clock jitter
时钟树|clock tree
时钟分配|时钟分布|clock distribution
时钟周期|clock period
亚稳态|亚稳定性|metastability
同步器|synchronizer
状态机|有限状态机|finite state machine|fsm
计数器|counter
存储器|存储电路|memory
静态随机存取存储器|静态存储器|静态ram|sram|static ram
动态随机存取存储器|动态存储器|动态ram|dram|dynamic ram
灵敏放大器|读出放大器|感测放大器|sense amplifier
位线|bit line|bitline
字线|word line|wordline
版图|layout
棒状图|棒图|stick diagram
设计规则|design rule
布图规划|平面规划|floorplanning
布线|routing
光刻|lithography
闩锁效应|闩锁|latchup|latch up
可测试性|testability
扫描链|scan chain
片上系统|system on chip|soc
"""
GROUPS=tuple(tuple(g.split('|')) for g in _TERMS.strip().splitlines())
CJK=r'\u3400-\u9fff'
MIXED=re.compile(fr'(?<=[{CJK}]) +(?=[{CJK}])')
TOKENS=re.compile(fr'[{CJK}]+|[a-z][a-z0-9]*|\d+[a-z]+')
CHINESE=re.compile(f'[{CJK}]')
EN_WORDS=re.compile(r'[a-z0-9]+')
EN_TERMS={}
CN_TERMS={}
for i,group in enumerate(GROUPS):
    for term in group:
        if CHINESE.search(term):
            CN_TERMS[term]=i
        else:
            EN_TERMS[term]=i
MAX_PHRASE=max(map(lambda s:len(s.split()),EN_TERMS))


def normalize(text):
    s=unicodedata.normalize('NFKC',text).lower()
    return MIXED.sub('',re.sub(r'\s+',' ',s)).strip()


def concepts(text):
    s=normalize(text)
    cn=s.replace(' ','')
    hits={idx for term,idx in CN_TERMS.items() if term in cn}
    for part in re.split(fr'[^a-z0-9 \t‐‑–—-]+',s):
        words=EN_WORDS.findall(part)
        for a in range(len(words)):
            for n in range(a+1,min(a+MAX_PHRASE,len(words))+1):
                name=' '.join(words[a:n])
                idx=EN_TERMS.get(name)
                if idx is None and name.endswith('s'):
                    idx=EN_TERMS.get(name[:-1])
                if idx is not None:hits.add(idx)
    return tuple(sorted(hits))


def keywords(text):
    # 仅索引汉字双字词、完整英文单词与跨语言概念。保留原文用于引用。
    s=normalize(text)
    for idx in concepts(s):
        yield 'vlsiterm'+str(idx)
    for t in TOKENS.findall(s):
        if CHINESE.match(t):
            for i in range(len(t)-1):yield t[i:i+2]
        elif len(t)>=2 and t not in ('the','of','is','an','to','or','in','and','for','are','that','by','as','on','with','can','be','it','we','this','from'):
            yield t


def labels(text,limit=7):
    return ' '.join(GROUPS[i][0] for i in concepts(text)[:limit])


def readable(lines):
    """原换行保留在页文本中，英文字母间的断行连字符仅在检索副本中处理。"""
    out=[]
    for row in lines:
        s=MIXED.sub('',re.sub(r'[ \t]+',' ',row[4])).strip()
        if s:out.append(s)
    return '\n'.join(out)


def continuous(body):
    text=re.sub(r'(?<=[a-z])-\n(?=[a-z])','',body)
    text=re.sub(fr'(?<=[{CJK}])\n(?=[{CJK}])','',text)
    return re.sub(r'\s+',' ',text).strip()


def printed_offset(records):
    votes=Counter()
    for record in records:
        candidates=set()
        for _,y0,_,y1,text,_ in record['lines']:
            if y0>.13 and y1<.88:continue
            for p in re.findall(r'^(\d{1,4})(?=\s|$)|(?:^|\s)(\d{1,4})$',text):
                number=int(p[0] or p[1])
                if number:candidates.add(record['page']-number)
        votes.update(candidates)
    best=votes.most_common(2)
    if best and best[0][1]>=max(6,len(records)*.15) and (len(best)==1 or best[0][1]>3*best[1][1]):
        return best[0][0]
    return None


def page_headings(book):
    """兼容标准目录和只用章节编号表达层级的平面目录。"""
    toc={}
    for level,title,page in book['outline']:
        title=re.sub(r'\s+',' ',title).strip()[:140]
        if not title:continue
        num=re.match(r'^([A-Z0-9]{1,2}(?:\.\d+)+)',title)
        if num:level=1+num[1].count('.')
        elif re.match(r'^(?:第.{1,5}章|附录|设计方法插入说明|[A-Z0-9]{1,2}\s)',title):level=1
        elif level==1 and re.match('^(?:训练题|参考资料|参考文献|练习题|习题|小结)',title):level=2
        toc.setdefault(page,[]).append((level,title))
    stack={}
    for p in range(1,book['pages']+1):
        current=[]
        for level,title in toc.get(p,()):
            stack={k:v for k,v in stack.items() if k<level}
            stack[level]=title
            current.append(title)
        names=list(dict.fromkeys(list(stack.values())+current))
        yield ' · '.join(names)[:230]


def segments(body,heading,enc):
    """按句子优先分块。分词长度包含标题、术语和特殊 token。"""
    rest=continuous(body)
    if len(re.findall(fr'[{CJK}A-Za-z0-9]',rest))<12:return
    prefix=heading[:110]
    while rest:
        # 先在 token 边界切，再尝试回退到最近的句号或词界。
        tokenized=enc.tok.encode(rest[:2500],add_special_tokens=False)
        n=min(2500,len(rest))
        if len(tokenized.ids)>365:
            n=max(1,tokenized.offsets[364][1])
        while True:
            end=n
            if end<len(rest):
                breaks=[m.end() for m in re.finditer(r'。|！|？|[.!?]\s+',rest[:end])]
                if breaks and breaks[-1]>=.62*end:end=breaks[-1]
                elif rest[:end].rfind(' ')>.89*end:end=rest[:end].rfind(' ')+1
            text=rest[:end].strip()
            tags=labels(prefix+' '+text)
            combined='\n'.join(x for x in (prefix,tags,text) if x)
            if enc.tokens(combined)<=505:break
            if n<2:raise ValueError('单段标题过长，无法建立嵌入。')
            n=max(1,int(n*.82))
        if text:yield text,combined
        rest=rest[end:].lstrip()
