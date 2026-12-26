"""对可由器件物理、使能真值或几何直接验证的选项做匹配，只在唯一匹配时给出字母。"""
import re
from exam_input import normalize

from fractions import Fraction

def quantity(t):
    digits='零一二三四五六七八九十'
    s=t.replace('两','二').strip('。.')
    s=re.sub(r'(?:个|级|倍|个反相器|级反相器)$','',s)
    s=re.sub('[零一二三四五六七八九十]',lambda m:str(digits.index(m[0])),s).replace('点','.')
    if '分之' in s:s='/'.join(s.split('分之')[::-1])
    if s.endswith('%'):s=s[:-1]+'/100'
    try:return float(Fraction(s))
    except (ValueError,ZeroDivisionError,OverflowError):return None

def match(s,choices):
    if not choices or re.search('不正确|错误|不成立|不符合|不可能|以下不|多选|不导通|除外',s):return None
    def unique(test,reason):
        hits=[x['letter'] for x in choices if test(re.sub(r'\s+','',normalize(x['text'])))]
        if len(hits)==1:return hits[0],reason
    if '计数器' in s and '模' in s and not re.search('减计数|倒计|格雷|步长',s):
        mod=re.search(r'模\s*([零一二三四五六七八九十两]|\d+)',s)
        bit=re.search(r'最低位|最高位|第\s*(\d+)\s*位|bit\s*(\d+)',s)
        if mod and bit and re.search('充电概率|上升概率|翻转因子|高电平概率',s):
            m=int(quantity(mod[1]))
            if not 2<=m<=65536:return
            i=0 if bit[0]=='最低位' else (m-1).bit_length()-1 if bit[0]=='最高位' else int(bit[2]) if bit[2] else int(bit[1])-1
            if not 0<=i<=31 or ('最高位' in s and re.search('位宽|位二进制',s)):return
            wave=[(x>>i)&1 for x in range(m)]
            count=sum(wave) if '高电平概率' in s else sum(a<b for a,b in zip(wave,wave[1:]+wave[:1]))
            return unique(lambda t:quantity(t) is not None and abs(quantity(t)-count/m)<1e-6,
                f'按自然二进制加一计数，最低位编号为 0。第 {i} 位每轮计数 {count} 次，分母为完整循环的 {m}，概率为 {count}/{m}。')
    if '反相器' in s and re.search('极性|相位|同相|反相输出',s) and re.search('最少|至少',s):
        if re.search('再增加|再插入|至少增加|至少插入',s) and re.search('保持|不变|改变|反转',s):
            parity=0 if re.search('保持|不变',s) else 1
            n=next(i for i in range(1,4) if i%2==parity)
            return unique(lambda t:quantity(t)==n,'每级反相一次，增加偶数级保持原极性，增加奇数级反转极性。最少正增量为 '+str(n)+' 级。')
    if re.search('时钟|寄存器',s) and re.search('建立|保持',s) and re.search('收紧|更紧|放宽|更宽松',s):
        rel=re.search(r'第([一二12])个?时钟相对第([一二12])个?(?:时钟)?(延后|推迟|提前)',s)
        if rel and ('建立' in s)!=('保持' in s):
            i,j=str(int(quantity(rel[1]))),str(int(quantity(rel[2])))
            if i==j:return
            at={i:1 if rel[3]!='提前' else -1,j:0}
            def satisfies(t):
                p=re.search(r'第([一二12])个?(?:寄存器)?(?:到|至|->)第([一二12])',t)
                if not p:return False
                delta=at[str(int(quantity(p[2])))]-at[str(int(quantity(p[1])))]
                margin=delta if '建立' in s else -delta
                return margin<0 if re.search('收紧|更紧',s) else margin>0
            return unique(satisfies,r'逐条路径取 $\delta=t_{capture}-t_{launch}$。建立余量增加 $\delta$，保持余量减少 $\delta$。将发射端和接收端交换，符号随之反转。')
    if '侧壁' in s and re.search('周长|侧壁面积',s) and re.search('尺寸|面积|乘以',s) and not re.search('单位长度|每单位周长',s):
        return unique(lambda t:re.fullmatch(r'(?:结深|结的深度|扩散结深度|xj)(?:xj)?[。.]?',t),
            r'三面侧壁面积 $A_{sw}=x_j(W+2L_D)$。结深用于从周长换算成面积。若直接给每单位长度侧壁电容，则只乘周长。')
    if '传输门' in s and '导通' in s:
        controls=[]
        for typ in ['nmos','pmos']:
            m=re.search(typ+r'\s*栅(?:极)?\s*(?:接|连接|=|为)\s*([!~]?)([a-z])\s*(的?反相|的?反码|非|\x27)?',s)
            if not m:return
            controls.append((m[2],int(typ=='nmos')^bool(m[1] or m[3])))
        if controls[0]!=controls[1]:return
        symbol,bit=controls[0]
        def enabled(t):
            val='(?:1|一|高电平|高)' if bit else '(?:0|零|低电平|低)'
            return re.fullmatch(r'(?:仅|只有|当)?'+symbol+'(?:为|等于|=|是)?'+val+'(?:时|时导通|导通)?[。.]?',t)
        return unique(enabled,'同时满足 NMOS 栅高、PMOS 栅低。逐端代入可得 $'+symbol.upper()+'='+str(bit)+'$。')
    if '总线' in s and ('耦合' in s or '密勒' in s) and re.search('最大|最小',s):
        m=re.search(r'(?:中间线|中线|观察线|受害线|信号线b|b线)\s*(上升|下降|向上|向下|↑|↓)',s)
        if not m:return
        up=m[1] in ('上升','向上','↑')
        aim=up^('最大' in s)
        def pair(t):
            if not re.search('两|都|均|同时|一起',t):return False
            rising=bool(re.search('上升|向上|↑',t));falling=bool(re.search('下降|向下|↓',t))
            return rising!=falling and rising==aim and not re.search('固定|静止|不变',t)
        return unique(pair,'中间线与两侧均反向时密勒系数各为 2，同向等幅时各为 0。目标条件下两邻线都应'+('上升' if aim else '下降')+'。')
    if re.search('上拉|下拉|驱动能力|驱动强度',s) and re.search('减弱|增强|加强|削弱',s):
        aim=1 if re.search('增强|加强',s) else -1
        if not re.search('固定|最小|不能',s):return
        def scale(t):
            if re.search('同时|且|不变|固定',t):return False
            m=re.search('(增加|增大|加宽|加长|缩短|减小|减少|减小|降低).*(宽度|沟长|沟道长度|长度)',t)
            if not m:return False
            return (1 if m[1] in ('增加','增大','加宽','加长') else -1)*(1 if m[2]=='宽度' else -1)==aim
        return unique(scale,r'相同工艺和偏置下，驱动电流近似正比于 $W/L$。宽度受限时，可改变沟长来调节驱动能力。')
