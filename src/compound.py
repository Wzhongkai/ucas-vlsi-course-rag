"""跨题型建模。题目决定适用公式和数据间的物理联系，目标决定求解顺序。"""
import re,math
from backsolve import Backsolve
from exam_input import extract
from formula_tools import TABLE
from exam_models import target_for

FAMILIES={
 'length':r'有效沟长|横向扩散|(?:^|[^a-z])ld=',
 'miller':r'密勒|等效耦合电容|δv1',
 'body':r'体效应|体偏置|vsb|零体偏',
 'delay':r'平均(?:门|传播)?延时|tplh',
 'rc':r'一阶\s*rc|时间常数|放电时间|充电时间|\brc\b|(?:[kK]?Ω).{0,80}[%]',
 'margin':r'噪声容限|vih=|vil=|voh=|vol=',
 'inverter':r'下拉延时|下拉传播延时|速度饱和|开关阈值|vdsatn',
 'gain':r'器件增益|工艺增益|栅氧电容面密度|单位面积氧化层电容|迁移率|(?:^|[^a-z])u[n,p]=',
 'series':r'串联.*(?:电流|线性区)|电阻区|线性区',
 'junction':r'覆盖电容|扩散电容|结电容|cgd|漏扩散长度',
 'chain':r'反相器链|tp0=|tp1=',
 'bus':r'单位线阻|总线|elmore',
 'latch':r'锁存器|写零尺寸|tinv=',
 'effort':r'路径努力|级努力|分支比|主路径|门努力',
 'power':r'动态功耗|开关功耗|充电活动率|充电概率|α=|alpha=',
 'timing':r'时钟偏差|最高(?:工作|时钟)?频率|最短时钟周期|时钟频率上限|tcq|tsetup|fmax=',
}
TERMS=[
 ('power',r'动态功耗|开关功耗|开关功率'),('freq',r'频率|独立fclk'),('period',r'周期'),('skew',r'偏差'),
 ('iratio','电流比'),('id','串联电流|漏电流|漏极电流|电流|独立id'),('leff','有效沟长|leff'),('vt','阈值电压|独立vt'),
 ('beta','器件增益|独立β|独立beta'),('cox','单位面积氧化层电容|栅氧电容面密度|独立cox'),
 ('cgd','覆盖电容|独立cgd'),('cdiff','扩散电容|结电容'),('ceq','密勒等效电容|等效耦合电容'),
 ('dt','用时|所需时间|时间间隔|耗时|充电时间|放电时间|上升时间|下降时间|δt'),('tau','时间常数|独立tau'),
 ('H','总路径努力'),('h','级努力|门努力'),('factor','尺寸比|每级扇出'),('fanout','总扇出|总电扇出'),
 ('tp0','本征延时|空载延时|tp0'),('tp1','带载延时|单级延时|tp1'),('delay','平均.*延时|总延时|链延时|链的延时'),
 ('tphl','下拉延时|下降传播延时|tphl'),('max','最大线延时|最长互连延时'),('min','最小线延时'),
 ('nmh','nmh|高电平噪声容限'),('nml','nml|低电平噪声容限'),('tcq','传输延时|独立tcq'),
 ('cl','负载电容|末端负载|末级负载|独立cl'),('ci','输入电容|独立cin|独立ci'),('r','电阻|独立r'),('c','独立c')]
def goals_for(s):
    chunks=re.split(r'(?:^|[\s,;。])(?:\(\d\)|\d[.、)](?!\d))',s)
    if len(chunks)>1:chunks=chunks[1:]
    out=[]
    for part in chunks:
        ask=re.split(r'反求|求出|求解|求|计算|确定|请问',part)[-1]
        if ask==part and not re.search('多少|多久|如何|[?？]',part):continue
        ask=re.split(r'[,。;]',ask.strip())[0]
        if '多少' in part and not ask:ask=part.split('多少')[0][-20:]
        found=[]
        for name,pat in TERMS:
            m=re.search(re.sub('独立([a-zβ]+)',r'(?<![a-z])\1(?![a-z])',pat),ask)
            if m:found.append((m.start(),name))
        if found:
            found.sort()
            if not re.search('和|与|及|、|同时|并',ask):found=found[-1:]
            out.extend(name for _,name in found)
    return list(dict.fromkeys(out))

def build(kinds,p,origin,s,goals):
    engine=Backsolve(p,origin);add=engine.add;link=engine.connect;op=engine.derive
    if 'length' in kinds:
        add('symmetric' if 'xs' not in p and re.search('对称|相等|相同|各',s) else 'length')
        if 'gain' in kinds:link('len','leff','取有效沟长')
    if 'body' in kinds:add('body')
    if 'gain' in kinds:
        for name in ('cox','size','gain','beta'):add(name)
    if 'series' in kinds:add('linear')
    if 'miller' in kinds:add('miller')
    if 'junction' in kinds:
        if 'cox' in p or 'gain' in kinds:add('overlap_cox')
        if 'eps' in p or 'cox' not in p:add('overlap')
        if 'cdiff' in goals or 'na' in p:
            if p.get('temp')==300:
                for k,v in dict(thermal=.0259,ni=1.5e10,esi=11.7*8.854e-12,q=1.6e-19).items():
                    if k not in engine.known:engine.known[k]=v;engine.origins[k]='课程约定，300 K 硅'
            if p.get('vb',0)!=0:raise ValueError('给定体电位，请先确认结的外加反偏')
            for name in ('base_area','wall_area','potential','cj','base_cap','diff'):add(name)
            side={'vbi':'vbi_side','na':'nap','cj':'cj_side'}
            for name in ('potential','cj','wall_cap'):add(name,side)
    if 'inverter' in kinds:
        for name in ('load','tphl','stage','trip','jn','jp','ratio','current','slope','vih','vil'):add(name)
        if 'wn' in p:add('size',dict(size='wnratio',width='wn',len='lenn'))
    if 'margin' in kinds:
        add('nmh');add('nml')
        if '理想' in s and '摆幅' in s:
            link('voh','vdd','理想高电平');engine.known['vol']=0;engine.origins['vol']='理想低电平'
    if 'delay' in kinds:add('average')
    if 'chain' in kinds:
        for name in ('fanout','factor','stage_delay','chain'):add(name)
        if 'effort' in kinds and re.search('相同|同一|同样|沿用',s):link('cl','co','同一末端负载')
    if 'bus' in kinds:
        for name in ('ground','coupling','max_cap','resistance'):add(name)
        add('elmore',{'tau':'min'},['tau']);add('elmore',{'tau':'max','cg':'cmax'},['tau'])
    if 'latch' in kinds:
        add('latch_delay',{'delay':'tcq'})
        if 'timing' in kinds and re.search('理想|无重叠',s):
            link('setup','tcq','题设两级延时相同');link('qmax','tcq','固定传输延时')
            if re.search('固定|相等|相同|均取',s):link('qmin','tcq','固定传输延时')
            if 'hold' not in p:engine.known['hold']=0;engine.origins['hold']='理想无重叠锁存器'
    if 'effort' in kinds:
        for name in ('cin','effort','optimal'):add(name)
        if 'g' in p:
            if 'branches' in p and len(p['branches'])!=len(p['g']):raise ValueError('逐级努力和分支比数量不同')
            if any(x<1 for x in p.get('branches',[])):raise ValueError('每一级分支比须不小于 1')
            op('G',['g'],'1','逐级逻辑努力相乘',math.prod,r'$G=\prod_i g_i$')
            op('B',['branches'],'1','逐级分支努力相乘',math.prod,r'$B=\prod_i b_i$')
            op('n',['g'],'1','主路门数',len,'沿主路径计数')
    if 'rc' in kinds:
        add('rc_tau')
        if 'a' in p and 'b' in p:add('rc_rise' if p['a']<p['b'] else 'rc_fall')
    if 'timing' in kinds:
        for name in ('period','freq','hold'):add(name)
        if 'bus' in kinds and re.search('互连|总线|导线',s):
            link('fmax','max','最长组合路径');link('fmin','min','最短组合路径')
        elif re.search('最长|最慢|最大组合|组合路径',s):
            if 'chain' in kinds:link('fmax','delay','题设链延时为最长路径')
            elif 'rc' in kinds:link('fmax','dt','题设边沿时间为路径延时')
    if 'power' in kinds:
        add('power')
        if re.search('双向翻转|双向活动',s) and 'alpha' in p:
            engine.known['alpha']=p['alpha']/2;engine.origins['alpha']='稳态双向切换率除以 2'
    if re.search('负载|电容.*(?:用作|作为|供给)|前问|上问|同一|该电容|此电容|等效电容',s):
        choices=[]
        if 'junction' in kinds:
            if '扩散电容' in s:choices.append('cdiff')
            if '覆盖电容' in s or 'cgd' in s:choices.append('cgd')
        if 'miller' in kinds:choices.append('ceq')
        if len(choices)==1:link('cl',choices[0],'题设指定负载')
        if len(choices)>1 and re.search('并联|合计|相加|之和',s):
            op('cl',choices,'fF','并联负载求和',lambda *xs:sum(xs),' + '.join(choices))
        if 'rc' in kinds:
            if 'c' in p or ('r' in p and ('tau' in p or 'dt' in p or not choices and 'cl' not in p)):link('cl','c','同一负载电容')
            else:link('c','cl','同一负载电容')
    return engine

def run(idx,doc,a,bind,format_result):
    s=doc['normalized'];goals=goals_for(s)
    if not goals or re.search(r'计数器|反馈路径|双向反馈|允许增加|最优级数|最佳级数',s):return
    kinds=[k for k,pat in FAMILIES.items() if re.search(pat,s,re.S)]
    if 'inverter' in kinds and 'junction' in kinds and not re.search('tox|氧化层|体结|结深|xd=',s):
        kinds.remove('junction')
    if 'junction' in kinds and set(kinds)<={'junction','length'} and 'leff' not in goals:return
    if len(kinds)<2 and not (kinds==['chain'] and set(goals)&{'cl','ci','tp0','fanout','tp1'}):return
    if set(kinds)<={'length','junction','gain'} and 'id' not in goals and len(goals)==1 and not re.search('面密度|作为|有效沟长|器件增益',s):return
    if set(kinds)<={'inverter','delay','margin'} and ('wn/ln' in s and 'wp/lp' in s or 'delay' not in goals):return
    if len(kinds)>8:return
    params={};origin={};issues=[];facts=[];candidates=[];fids=[];notes=[];seen=set();refs={};excerpts=[]
    for k in kinds:
        m=idx.methods[k];p,items,errs=extract(doc,m)
        for f in items:
            if not f['key'] or f.get('overridden') or f['key'] in params:continue
            f['id']=len(facts)+1;facts.append(f)
            origin[f['key']]=f['source']+' · '+f['quote'];params[f['key']]=f['value']
        issues.extend(errs)
        query=m['keywords'].split()[0]+' '+s[:2000]
        keys,v=idx.shortlist(query)
        candidates.extend(keys[:2])
        if m['q'] not in seen:
            seen.add(m['q'])
            fids.extend(x['key'] for x in idx.related(k,v))
            notes.extend(idx.expand(k,v)[:1])
            ctx=idx.lib.context(query,k=1,chapter=int(a.get('chapter',0)),kind=a.get('kind',''),budget=420,exclude_homework=True)
            for r in ctx['references']:refs[r['id']]=r
            excerpts.append(m['conditions']+'\n'+ctx['context'][:300])
    if not params:return
    viable=[x for x in goals if x in {t for id in fids for t in TABLE[id]['units']} or x in ('max','min','tcq','cl')]
    if not viable:return
    try:
        engine=build(kinds,params,origin,s,viable)
        solved=engine.evaluate(viable)
    except ValueError as e:
        solved=dict(rows=[],outputs={},trees=[],issues=[str(e)],missing=[],order=[],cycles=[])
    steps=solved['rows']
    # 单问没有跨公式依赖时交给专用模型，保留所有子模型的适用条件检查。
    if len(viable)==1 and len(steps)<2 and not solved['issues'] and not solved['missing'] and kinds!=['chain']:return
    if not steps and len(viable)==1 and len(kinds)==2 and not re.search('作为|负载|所需|最终|栅氧|串联|反求|路径|频率',s):return
    from exam_input import match_option
    issues=list(dict.fromkeys(issues+solved['issues']))
    if solved['missing']:issues.append('缺少条件　'+'、'.join(idx.fields.get(k,{}).get('label',k) for k in solved['missing']))
    results=solved['outputs'] if not issues else {}
    locked=match_option(results,doc['choices'],viable[-1],s) if results else None
    summary=format_result(results,idx.fields)
    if locked:summary='**选 '+locked+'**\n\n'+summary
    if results and doc['choices'] and not locked:issues.append('未唯一匹配原选项')
    formulas=[r['formula'] for r in steps if r['formula']!='transfer']
    # 同一个 f 常同时出现在等扇出链和功耗公式里。总扇出 F 无量纲，负载 C_L 有单位。
    labels={'fanout':'总扇出','factor':'每级尺寸比','cl':'末级负载电容','ci':'首级输入电容','tp1':'单级带载延时','tp0':'本征延时',
            'tau':'时间常数','r':'电阻','c':'电容','freq':'时钟频率','period':'时钟周期'}
    if 'chain' not in kinds:labels.update(cl='负载电容',ci='输入电容')
    def render_step(i,x):
        label=x['title']
        if x.get('inverse'):
            label='反求'+labels.get(x['key'],idx.fields.get(x['key'],{}).get('label',x['key']))
        expression=x['latex']
        if 'chain' in kinds and x['formula'] in ('power','freq'):
            expression=re.sub(r'(?<![\\A-Za-z])f(?![A-Za-z_])','f_{clk}',expression)
        return '**'+str(i+1)+'　'+label+'**\n\n'+expression
    latex='\n\n'.join(render_step(i,x) for i,x in enumerate(steps))
    if 'chain' in kinds and 'power' in kinds:
        latex=r'每级尺寸比 $f$ 与总扇出 $F=C_L/C_{in}$ 都无量纲，$C_L$ 是末级负载电容，$f_{clk}$ 是时钟频率。'+'\n\n'+latex
    calcs=[dict(tool='rag.tree',title='从已知量逐步计算',params=params,origin='题面与单位换算',steps=summary,latex=latex)] if steps else []
    trace=dict(**doc,method='compound',title='综合计算',trees=solved['trees'],cycles=solved['cycles'],
        ref=' / '.join(dict.fromkeys(idx.methods[k]['ref'] for k in kinds)),formula='',conditions='从所求量反推所需公式，遇到已知条件停止。共用量只算一次，计算结果代回检验。',
        steps=' → '.join(solved['order']),decision='按目标反推并校验单位',notes=notes,facts=facts,params=params,outputs=results,
        issues=issues,missing=solved['missing'],locked=locked,summary=summary,status='待核对' if issues else '已复算',
        candidates=list(dict.fromkeys(kinds+candidates)),executed=formulas,formula_ids=list(dict.fromkeys(fids)),source_count=len(refs),retrieval='逐项检索 BGE 向量与关键词')
    out=dict(pipeline=trace,calculations=calcs,references=list(refs.values()),tools=[],solution=[],images_md={},search_query=s[:3800])
    raw='\n'.join(x['raw'] for x in doc['chunks'])
    if doc['choices']:raw+='\n'+'\n'.join(z['letter']+'. '+z['text'] for z in doc['choices'])
    if a.get('images'):out['image_text']=raw
    return out,raw,'先写所求结论，按以下计算顺序逐步列符号公式、代入和单位。即使只问最后一个量，也要解释每个中间量是怎样从已知条件算出的。不可把反推的量写成题目已知。缺项或有矛盾时说明原因并停止给数值结论。\n'+'\n'.join(issues)+'\n'+summary+'\n'+latex[:5000]+'\n'+'\n'.join(excerpts)
