"""将题型拆成可逐步复算的有向计算，输入均来自题面或明示的课程约定。"""
import math,re
from formula_tools import TABLE,calculate,UNITS
from solvers import solve

SINGLE={'isat':'sat_ratio','inv':'not','body':'body','fan':'ladder','delay':'average','miller':'miller','series':'linear','power':'power'}


def latch_controls(s):
    """两级带反馈的 NMOS 传输管。按当前文字的栅极极性判断透明相位。"""
    matches = re.findall(r'第\s*([一二12])\s*级\s*nmos\s*传输管栅(?:接|极=)\s*([!~¬]?)\s*clk\b', s, re.I)
    if len(matches) != 2 or s.count('反馈') < 2:
        return
    levels = {1 if stage in '一1' else 2: int(not inv) for stage, inv in matches}
    if len(levels) == 2:
        return levels[1], levels[2]


def target_for(key,s):
    ask=re.split(r'反求|求出|求解|求|计算|确定|试问|请问',s)
    tail=ask[-1] if len(ask)>1 else re.split('[,。;？?]',s.rstrip(' 。?？'))[-1]
    tail=re.split('[,。;？?]',tail)[0]
    if re.search(r'[=为是]\s*[-+.\d]',tail):return ''
    for goal,pattern in {
        'rc':[('r','电阻|独立r'),('c','电容|独立c'),('tau','时间常数|tau'),('dt','时间|用时|间隔|δt')],
        'power':[('cl','负载|独立cl'),('alpha','概率|活动|翻转|α'),('vdd','电压|vdd'),('freq','频率|独立f'),('power','功耗|功率')],
        'margin':[(k,k) for k in ('vih','vil','voh','vol','nmh','nml')],
        'junction':[('tox','厚度|tox'),('xd','重叠长度|xd'),('width','管宽|独立w'),('eps','介电常数'),('cgd','覆盖|cgd'),('cdiff','结电容|扩散电容')],
        'gain':[('mu','迁移率'),('size','宽长比|w/l'),('tox','厚度|tox'),('cox','面密度|单位面积'),('beta','增益|beta')],
        'inverter':[('ratio','wp/wn|宽度比'),('tphl','tphl|下拉延时'),('nmh','nmh'),('nml','nml'),('vm','开关阈值|vm')],
        'timing':[('skew','时钟偏差'),('freq','频率'),('period','周期')],
        'effort':[('h','门努力|级努力'),('H','路径努力')],
        'length':[('ld','设计|独立ld'),('xd','扩散距离|独立xd'),('leff','有效|实际')],
    }.get(key,[]):
        if re.search(re.sub('独立([a-z]+)',r'(?<![a-z])\1(?![a-z])',pattern),tail):return goal
    return ''

def compute(key,params,s='',goal='',part=0):
    p=dict(params);rows=[];outputs={};missing=[];notes=[];issues=[]
    goal=goal or target_for(key,s)
    def has(names):return all(k in p for k in names.split())
    def need(names):
        m=[k for k in names.split() if k not in p];missing.extend(m);return not m
    def emit(name,v,u=None):
        outputs[name]=dict(value=v,unit=u or UNITS.get(name,'1'));return v
    def step(f,target=None,show=False,**kw):
        form=TABLE[f];t=target or form['output']
        if t not in form['trees']:raise ValueError('所求量不支持该公式反解')
        values={k:kw.get(k,p.get(k)) for k in form['units'] if k!=t}
        bad=[k for k,v in values.items() if v is None]
        if bad:missing.extend(bad);return
        result=calculate(f,values,t);rows.append(result)
        p[t]=result['value']
        if show:emit(t,p[t])
        return p[t]
    def simple(f):
        form=TABLE[f];target=goal if goal in form['trees'] else form['output']
        absent=[k for k in form['units'] if k not in p]
        if (not goal or goal in p) and len(absent)==1 and absent[0] in form['trees']:target=absent[0]
        return step(f,target,True)
    def solve_all():
        if (key=='series' and set(p)=={'n'} and p['n']>=2 and int(p['n'])==p['n']
                and re.search('等效|验证|证明|推导|电流比|比较',s) and '饱和区' not in s):
            n=int(p['n'])
            notes.extend(['假设各管同宽同长、同栅压，均在线性区，忽略体效应与沟道长度调制。令 $V_0=0$，$V_n=V_{DS}$，各段电流相同。',
                r'$$I=\beta\left[(V_{GS}-V_T)(V_i-V_{i-1})-\frac{V_i^2-V_{i-1}^2}{2}\right]$$',
                '将各段相加，中间节点电位逐项抵消。',
                r'$$I=\frac{\beta}{'+str(n)+r'}\left[(V_{GS}-V_T)V_{DS}-\frac{V_{DS}^2}{2}\right],\quad \beta=\mu_n C_{ox}\frac{W}{L}$$',
                '所以串联支路与宽度为 $W$、长度为 $'+str(n)+'L$ 的单管电流相等。'])
            emit('等效沟长',str(n)+'L')
            return
        if (key=='miller' and not {'dv1','dv2'}&p.keys() and
                re.search(r'(?:上升|升高)\s*δv\b',s) and re.search(r'(?:下降|降低)\s*δv\b',s)):
            notes.extend(['同一跨接电容的两个端点等幅反向变化。由观察端提供的电荷变化为',
                          r'$$\Delta Q=C(\Delta V_1-\Delta V_2),\qquad \Delta V_2=-\Delta V_1$$',
                          r'$$C_{\rm eq}=\frac{\Delta Q}{\Delta V_1}=C\left(1-\frac{\Delta V_2}{\Delta V_1}\right)=2C$$'])
            emit('密勒系数',2)
            if 'cc' in p:emit('ceq',2*p['cc'])
            return
        if key in SINGLE:
            if key=='power' and re.search('双向翻转|双向活动|两种跳变|双边翻转',s) and 'alpha' in p:
                p['alpha']/=2;notes.append('稳态下双向翻转率除以 2 得到充电概率。')
            return simple(SINGLE[key])
        if key=='length':
            if 'xs' not in p:
                if not re.search('对称|两端相同|各|相等|相同',s):return need('xs')
                return simple('symmetric')
            return simple('length')
        if key=='scale':
            for f in ('scale_r','iscale','cscale'):step(f,show=True)
        if key=='rc':
            if not has('tau') and has('r c'):step('rc_tau',show=goal=='tau' or not has('a b'))
            if goal=='tau' and has('tau'):return
            if has('a b'):
                mode='rise' if p['a']<p['b'] else 'fall'
                if (mode=='rise' and re.search('放电|下降沿',s)) or (mode=='fall' and re.search('充电|上升沿',s)):raise ValueError('电平变化方向与阶跃条件冲突')
                coef=step('coef_'+mode)
                if 'dt' in p and 'tau' not in p:step('rc_'+mode,'tau',goal not in ('r','c'))
                elif 'tau' in p:step('rc_'+mode,show=True)
                else:
                    emit('coef',coef)
                    notes.append(r'时间为上述系数乘以 $\tau=RC$。没有给出时间常数时保留符号。')
                    if goal=='dt' and ('r' in p or 'c' in p):need('r c')
            elif not has('tau'):need('a b')
            if goal in ('r','c') or ('tau' in p and ('r' in p)!=('c' in p)):
                step('rc_tau',goal if goal in ('r','c') else ('c' if 'r' in p else 'r'),True)
        if key=='margin':
            if has('vih vil') and p['vih']<p['vil']:raise ValueError('VIH 应不小于 VIL')
            for k in ('nmh','nml'):
                if set(TABLE[k]['units'])&p.keys() or goal in TABLE[k]['units']:simple(k)
        if key=='gain':
            if has('width len') and 'size' not in p:step('size')
            if goal=='tox' and has('beta size mu'):
                step('beta','kp0');step('gain','cox');return step('cox','tox',True)
            if 'cox' not in p and step('cox',show=True) is None:return
            if goal=='cox':return
            if goal=='mu' and has('beta size'):
                step('beta','kp0');return step('gain','mu',True)
            if step('gain',show=True) is not None:simple('beta')
        if key=='inverter':
            notes.append('采用作业的双速度饱和近似，P 管参数取幅值。各小问的尺寸分别使用。')
            if 'vm' in p and part in (0,1):
                if need('kn kp sn sp vdd vtn vtp'):
                    if p['vm']-p['vtn']<p['sn'] or p['vdd']-p['vm']-p['vtp']<p['sp']:
                        notes.append('存在过驱动小于速度饱和电压的管子。此处按作业近似作答，严格分区模型会给出不同结果。')
                    step('jn');step('jp');ratio=step('ratio',show=True)
                    if has('lenn lenp'):
                        if min(p['lenn'],p['lenp'])<=0:raise ValueError('沟长必须为正')
                        emit('Wp/Wn',ratio*p['lenp']/p['lenn'])
                        notes.append(r'$W_p/W_n=(S_p/S_n)(L_p/L_n)$。')
            if part in (0,2) and has('wnratio wpratio'):
                if need('kn kp sn sp vdd vtn vtp'):
                    step('stage');step('trip',show=True)
                    if has('ln lp') or re.search('噪声|nmh|nml',s):
                        if need('ln lp'):
                            step('jn');step('current');step('slope');step('vih');step('vil')
                            step('nmh',voh=p['vdd'],show=True);step('nml',vol=0,show=True)
            if part in (0,3) and ('cl' in p or any(a in p for a in ('cdp','cgn','cw')) or goal=='tphl'):
                if 'cl' not in p and step('load') is None:return
                if has('wn lenn'):
                    p['wnratio']=step('size',width=p['wn'],len=p['lenn'])
                step('tphl',show=True)
            if not outputs and not missing:need('vdd kn kp sn sp vtn vtp '+('wnratio wpratio' if goal=='vm' else 'vm'))
        if key=='junction':
            if part in (0,1) and (part==1 or re.search('结电容|扩散电容|侧壁|底板',s) or (not s and 'na' in p)):
                if need('width drain xj na nd nap vr temp'):
                    if p['temp']!=300 and not has('ni'):raise ValueError('非 300 K 请提供对应温度的本征浓度 ni')
                    if p['temp']<=0:raise ValueError('温度必须大于零')
                    p.setdefault('ni',1.5e10);p.setdefault('q',1.6e-19);p['esi']=11.7*8.854e-12
                    p['thermal']=.0259*p['temp']/300
                    notes.append('采用硅突变结和三面侧壁。未指定时按体端接地处理，300 K 取 ni=1.5×10¹⁰ cm⁻³，热电压 0.0259 V。')
                    step('base_area');step('wall_area')
                    for i,vr in enumerate(['vr','vr2']):
                        if vr not in p:continue
                        bias=p[vr]-(p.get('vb',0) if 'vd' in s or not s else 0)
                        for name,f in [('na','base_cap'),('nap','wall_cap')]:
                            step('potential',na=p[name]);step('cj',na=p[name],vr=bias);step(f)
                        emit('cdiff2' if i else 'cdiff',step('diff'),'fF')
            if part in (0,2) and (part==2 or 'cgd' in p or re.search('覆盖电容|cgd',s) or ('xd' in p and not re.search('结电容|扩散电容|侧壁|底板',s))):
                simple('overlap_cox' if 'cox' in p else 'overlap')
        if key=='chain':
            if not has('fanout') and step('fanout') is None:return
            if not need('n gamma'):return
            factor=step('factor',show=True)
            if p['n']>1000:raise ValueError('级数过大')
            emit('sizes',[factor**j for j in range(int(p['n']))])
            if 'tp0' not in p and step('stage_delay','tp0') is None:return
            step('stage_delay');step('chain',show=True)
            parity=0 if re.search('偶数|同相',s) else 1 if re.search('奇数|反相输出',s) else None
            # f(N) 的导数只有一个零点，枚举到首个转折，含奇偶级限制。
            best=float('inf')
            for n in range(1,4097):
                if parity is not None and n%2!=parity:continue
                t=n*p['tp0']*(1+p['fanout']**(1/n)/p['gamma'])
                if t>=best:break
                best=t;stages=n
            emit('stages',stages);emit('best',best)
            if stages!=p['n']:
                fac=step('factor',n=stages);t=step('stage_delay',factor=fac);step('chain',n=stages,tp1=t)
            notes.append(f'按允许的整数级数比较总延时。最佳总级数 {stages}，比原链增减 {stages-int(p["n"]):+d} 级。')

        if key=='bus':
            if has('er') or re.search('电容|延时|延迟',s):
                a=step('ground',show=True);b=step('coupling',show=True)
                if a is not None and b is not None:step('max_cap',show=True)
                notes.append('三线等幅切换。中线 B 与两邻线同向时取对地电容，反向时两侧的密勒系数均为 2。')
            if has('rho') or re.search('线阻|电阻|延时|延迟',s):step('resistance',show=True)
            if has('length') or re.search('延时|延迟',s):
                if need('rline cg cmax length'):
                    for name,c in [('min','cg'),('max','cmax')]:emit(name,step('elmore',cg=p[c]),'ps')
        if key=='logic' and 'evaluate' in p:
            from circuit_reader import domino_record
            from solvers import truth
            domino=domino_record(p['evaluate'])
            notes.extend([domino['explanation'],'求值阶段的输出函数和真值表如下。',truth(domino['expression'],'').latex])
            emit('out',domino['expression'])
        elif key=='logic' and 'select' in p:
            from circuit_reader import selector_record
            from solvers import truth
            selector=selector_record(p['select'],p['low'],p['high'])
            notes.extend([selector['explanation'],truth(selector['expression'],'').latex])
            emit('out',selector['expression'])
        elif key=='logic' and 'pdn' in p and 'pun' in p:
            from solvers import truth
            expr='!('+p['pdn']+')'
            check=truth(expr,p['pun'])
            if not check.startswith('两式在所有输入上等价'):
                raise ValueError('上拉和下拉没有互补，不能确定静态输出。')
            down=truth(p['pdn'],'').latex.split('$$')[1][2:]
            up=truth(p['pun'],'').latex.split('$$')[1][2:]
            notes.extend(['先沿电源到输出、输出到地分别找通路。串联取与，并联取或。PMOS 低电平导通，NMOS 高电平导通。',
                          r'$$P_{\rm on}='+up+r',\qquad N_{\rm on}='+down+'$$',
                          r'下拉导通时输出低电平。令 $F=\overline{N_{\rm on}}$，$G=P_{\rm on}$，逐项核对两式。',check.latex])
            emit('out',expr)
        elif key=='logic' and need('upper lower en0 en1'):
            z=solve('mux',{k:p[k] for k in ('upper','lower','en0','en1')})
            notes.append(z.get('latex') or z['steps'])
            emit('out','({en0})&!({upper})+({en1})&!({lower})'.format(**p))
        if key=='latch':
            if phases:=latch_controls(s):
                master, slave=phases
                if master==slave:
                    raise ValueError('两级 NMOS 在同一相位导通，可能发生直通。请核对时钟反号，不能认定边沿触发。')
                if part in (0,1):
                    edge='下降沿' if master else '上升沿'
                    emit('触发边沿',edge)
                    notes.extend([f'NMOS 栅极为高时导通。CLK = {master} 时前级接收输入，后级由反馈保持原值。',
                                  f'CLK 从 {master} 变为 {slave} 时，前级关断并保存数据，后级打开并向输出传送，故为{edge}触发。'
                                  '这里假设两相时钟互补、无重叠，写入管能克服反馈。'])
            if part in (0,2) and ('vdd' in p or '写' in s):
                if step('write',show=True) is not None:notes.append('传输管与上拉管的宽长比之比必须严格大于临界值，同时须满足工艺最小尺寸。')
            if part in (0,4) and ('tt' in p or 'tinv' in p):
                if (d:=step('latch_delay')) is not None:
                    emit('setup',d,'ps');emit('tcq',d,'ps');emit('hold',0,'ps')
                    notes.append('仅适用于原图无时钟重叠、瞬时关断的主从结构。')
        if key=='effort':
            if 'ci' not in p:step('cin')
            if not need('ci co g branches'):return
            if len(p['g'])!=len(p['branches']) or not 1<=len(p['g'])<=64:raise ValueError('每级均需给出逻辑努力和分支比')
            if min(p['g'])<=0 or min(p['branches'])<1:raise ValueError('逻辑努力应为正，分支比至少为 1')
            if '无旁支' not in s and '无分支' not in s and re.search('有旁支|还有分支|存在旁路',s) and max(p['branches'])==1:raise ValueError('题干有旁支，请核对分支比')
            p.update(G=math.prod(p['g']),B=math.prod(p['branches']),n=len(p['g']))
            notes.append(r'$G=\prod_i g_i='+f'{p["G"]:.7g}'+r',\quad B=\prod_i b_i='+f'{p["B"]:.7g}$')
            step('effort',show=True);step('optimal',show=True)
        if key=='counter':
            if not need('mod'):return
            m=int(p['mod']);bits=p.get('bits',(m-1).bit_length())
            if not 2<=m<=65536 or m!=p['mod'] or not 1<=bits<=32 or bits!=int(bits) or 2**bits<m:raise ValueError('模数、位宽或计数范围不合法')
            if re.search('减计数|倒计|格雷|步长(?:为|=)?[2-9]',s):raise ValueError('该模型仅适用于从零开始的自然二进制加一循环')
            hi=[];lo=[];rates=[];power=0.
            with_power=part in (0,3) and (has('ci co vdd freq') or '功耗' in s)
            if with_power:with_power=need('ci co vdd freq')
            for i in reversed(range(int(bits))):
                block=1<<i
                ones=m//(2*block)*block+max(0,m%(2*block)-block)
                rise=(m+block-1)//(2*block)
                hi.append(step('prob',ones=ones));lo.append(step('low_prob'));rates.append(step('activity',rise=rise))
                if with_power:
                    if min(p['ci'],p['co'])<0:raise ValueError('负载电容不能为负')
                    power+=step('power',cl=p['ci']+p['co'])
            emit('p1',hi);emit('p0',lo);emit('alpha',rates)
            notes.append('按最高位到最低位排列。每一位分别数高电平状态和 0→1 次数，包含末态回到 0。各位功耗相加。')
            if with_power:emit('power',power)
        if key=='timing':
            both=has('rmax') or has('rmin') or '反馈' in s or '双向' in s
            if both and not need('rmax rmin'):return
            if has('qmin qmax') and p['qmin']>p['qmax'] or has('fmin fmax') and p['fmin']>p['fmax'] or both and p['rmin']>p['rmax']:raise ValueError('最短延时超过最长延时')
            given=p.get('period')
            if has('qmin fmin hold'):
                sf=step('hold')
                sr=step('hold',fmin=p['rmin']) if both else None
                emit('skew',min(sf,sr) if both else sf)
                if outputs['skew']['value']<0:raise ValueError('零偏差已有保持违例，降低时钟频率无法修复')
            elif goal=='skew' or both:need('qmin fmin hold')
            if has('qmax fmax setup'):
                tf=step('period');tr=step('period',fmax=p['rmax']) if both else None
                period=max(tf,tr) if both else tf
                emit('period',period);step('freq',period=period,show=True)
                if 'skew' in outputs:
                    at=given if given is not None else period
                    low=step('setup_bound',period=at);high=sf
                    if both:
                        low=max(low,-sr);high=min(high,-step('setup_bound',period=at,fmax=p['rmax']))
                    if low>high:raise ValueError('给定时钟周期下建立与保持约束无交集')
                    emit('low',low,'ns');emit('high',high,'ns')
                    notes.append(f'仅按保持求偏差上限与固定周期下的可行区间分开列出。周期 {at:g} ns，偏差定义为后级时钟减前级时钟。')
            elif goal!='skew':need('qmax fmax setup')
    try:solve_all()
    except (ValueError,ArithmeticError,KeyError,TypeError) as exc:issues.append(str(exc) or '参数无效')
    return dict(rows=rows,outputs=outputs,goal=goal,missing=list(dict.fromkeys(missing)),notes=notes,issues=issues)
