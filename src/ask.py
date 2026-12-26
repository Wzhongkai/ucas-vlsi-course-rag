"""生成模型与复算。未指定 --model 时只打印消息。云端另需 --allow-cloud 和相应环境变量。"""
import argparse,json,sys,re
from search import Library,solve,schema
from providers import PROVIDERS,generate
MARGIN_RULE='高电平噪声容限 NMH = VOH − VIH，低电平噪声容限 NML = VIL − VOL。VIH、VIL 是输入边界，求出边界后还要计算对应的电压差。'

def ask(messages,model,endpoint,timeout=180):
    return generate(messages,model=model,endpoint=endpoint,timeout=timeout)['answer']
def enrich(doc,calculations=None,has_image=False,strict=True):
    query=doc.get('query','')
    if (doc.get('references') and re.search(r'噪[声音]容限|NM[_ ]?[HL]|noise\s+margins?',query,re.I)
            and not re.search(r'SRAM|SNM|蝴蝶|存储单元',query,re.I)):
        doc['formula_check']=MARGIN_RULE
        doc['messages'][0]['content']+=' 反相器及数字门按以下定义作答。'+MARGIN_RULE+' 只问公式时直接写两个定义式。'
    if calculations is None:calculations=[]
    if not isinstance(calculations,list) or len(calculations)>5:
        raise ValueError('最多附加 5 组复算。')
    results=[];notes=[]
    for item in calculations:
        if not isinstance(item,dict) or not isinstance(item.get('params'),dict):
            raise ValueError('请显式传入参数，可先查看 /api/tools 的字段与示例值')
        tool=item.get('tool');params=item['params']
        spec=schema().get(tool)
        if not spec:raise ValueError('未知计算工具。')
        if strict and set(params)!={f['name'] for f in spec['fields']}:
            raise ValueError('附加复算需要逐项确认所有字段，不能遗漏。')
        r=solve(tool,params);results.append(r)
        values='，'.join(f['label']+'='+str(r['params'][f['name']]) for f in spec['fields'])
        steps=r['steps']
        if tool in ('mux','truth'):
            # 由程序显示全表，语言模型只接收表达式及穷举结论，避免它抄错某行。
            steps=steps.split('优先级从高到低')[0]+' 完整真值表由程序单独给出。只说明逻辑式和选通条件，不要另写表格。'
        notes.append('【已按指明参数重算】'+r['title']+'\n'+values+'\n'+steps)
    if results:
        if sum(map(len,notes))>6000:raise ValueError('复算文本过长，请减少附加项或拆题。')
        doc['messages'][0]['content']+=' 优先采用与题干一致的复算数据，指出参数冲突，禁止用资料中的算例替代。用户已核对的接线优先于猜测。除非用户要求，勿重抄完整真值表。'
        doc['messages'][1]['content']+='\n\n'+'\n\n'.join(notes)
        doc['calculations']=results
        if len(results)==1:doc['calculation']=results[0]
    if has_image:
        doc['messages'][0]['content']+=' 图片本身可能只有文字、表格或公式，读出各小问并直接解答。题图优先于自动转录，禁止抄用例题数值。只在确有电路图时核对接线、反相和栅泡。遵守题目指定的行数，不展开无关内容。'
        doc['messages'][0]['content']+=(
            ' 若求电路的逻辑函数，先区分数据线和控制线。静态互补门要把接地条件取反才得到输出，'
            '下拉串联为与，并联为或。传输门本身不反相，按无泡 NMOS 栅高、带泡 PMOS 栅低分别核对使能，'
            '特别检查字母上方的横线。遇到选择电路，分别代入每种选通状态，检查是否漏掉选择变量。'
            '不要套用其他电路的接线。无法确定的栅极或交点要明确指出。')
        doc['image_attached']=True
    return doc

def checked_answer(reply,doc):
    """有确定的完整表时抑制重复生成的二进制行，保留解释和独立的工具输出。"""
    if doc.get('formula_check'):
        plain=re.sub(r'[\s_{}$*]','',reply['answer']).upper().replace('−','-')
        if 'NMH=VOH-VIH' not in plain or 'NML=VIL-VOL' not in plain:
            reply['formula_check']=doc['formula_check']
    results=doc.get('calculations',[])
    reply['calculations']=results
    if not any(r['tool'] in ('mux','truth') for r in results):return reply
    rows=reply['answer'].splitlines()
    bit=re.compile(r'^[\s|│┃01,，:：→><=+\-]+$')
    def binary(line):return bit.fullmatch(line) and len(re.findall('[01]',line))>=2
    out=[];i=0
    while i<len(rows):
        if not binary(rows[i]):
            out.append(rows[i]);i+=1;continue
        j=i+1
        while j<len(rows) and (binary(rows[j]) or not rows[j].strip()):j+=1
        if sum(bool(binary(s)) for s in rows[i:j])<2:
            out.extend(rows[i:j]);i=j;continue
        while out and (not out[-1].strip() or re.search(r'^\s*(?:[*# ]*真值表[：:* ]*$|[|│┃]|[\x60]{3}|[A-Za-z](\s+[A-Za-z])+\s*[|│])',out[-1])):
            out.pop()
        if j<len(rows) and rows[j].strip()==chr(96)*3:j+=1
        out.append('真值表请看本机工具逐行枚举的结果，已省去模型重复生成的表格。')
        i=j;reply['table_from_tool']=True
    if reply.get('table_from_tool'):reply['answer']='\n'.join(out).strip()
    return reply
def prepare(lib,question,k=5,budget=4000,tool=None,params=None):
    doc=lib.context(question,k=k,budget=budget)
    return enrich(doc,[dict(tool=tool,params=params)] if tool else [],strict=False)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('q');p.add_argument('-k',type=int,default=5);p.add_argument('--budget',type=int,default=4000)
    p.add_argument('--tool');p.add_argument('--params',type=json.loads)
    p.add_argument('--model');p.add_argument('--endpoint',default='')
    p.add_argument('--provider',choices=list(PROVIDERS),default='local')
    p.add_argument('--thinking',help='根据服务选择，如 off、on、medium、high。省略时采用服务预设')
    p.add_argument('--allow-cloud',action='store_true',help='本次允许把题目和筛选后的资料发送至指定云端服务')
    a=p.parse_args()
    try:
        d=prepare(Library(),a.q,a.k,a.budget,a.tool,a.params)
        if not a.model:print(json.dumps(d['messages'],ensure_ascii=False,indent=2))
        else:
            if not d['references']:raise ValueError('未检出可靠资料，已停止生成。请补充课程关键词。')
            reply=generate(d['messages'],provider=a.provider,model=a.model,thinking=a.thinking,
                           endpoint=a.endpoint,allow_cloud=a.allow_cloud)
            if tool_result:=d.get('calculation'):print(tool_result['steps'],'\n')
            print(checked_answer(reply,d)['answer'])
            print('\n检索依据')
            for r in d['references']:print(r['id'],r['title'],r['source'])
    except (OSError,KeyError,ValueError,IndexError) as exc:
        print('接入未完成。',exc,file=sys.stderr);sys.exit(1)
