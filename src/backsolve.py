"""以目标量为根，向后搜索公式依赖，向前执行独立计算器。只读静态白名单。"""
from collections import defaultdict
from dataclasses import dataclass
import math
from formula_tools import TABLE,UNITS,calculate
from exam_input import convert,canon

@dataclass
class Rule:
    title:str
    args:tuple
    run:object
    key:str
    inverse:bool=False

class Backsolve:
    def __init__(self,known,origins=None):
        self.known=known.copy()
        self.origins=origins or {}
        self.rules=defaultdict(list)
        self.units=UNITS.copy()
        self.memo={};self.calls=0;self.cycles=[];self.conflicts=[];self.visits=0

    def reachable(self):
        # 这里只标记能从已知条件到达的量，不执行计算器。反求可以连续任意多步。
        known=set(self.known)
        while True:
            more={key for key,opts in self.rules.items() if key not in known
                  and any(all(x in known for x in opt.args) for opt in opts)}
            if not more:return known
            known.update(more)

    def add(self,key,rename=None,targets=None):
        f=TABLE[key];rename=rename or {}
        for k,u in f['units'].items():self.units[rename.get(k,k)]=u
        for target in f['equations']:
            if targets is not None and target not in targets:continue
            args={k:rename.get(k,k) for k in f['units'] if k!=target}
            def run(v,args=args,t=target):
                return calculate(key,{k:v[x] for k,x in args.items()},t)
            self.rules[rename.get(target,target)].append(Rule(f['title'],tuple(dict.fromkeys(args.values())),run,key,target!=f['output']))

    def derive(self,dest,parents,unit,title,op,expression):
        self.units[dest]=unit
        def run(v):
            val=op(*(v[k] for k in parents))
            if not math.isfinite(val):raise ValueError('派生量超界')
            show=lambda x:f'{x:.8g}' if isinstance(x,(int,float)) else str(x)
            return dict(formula='transfer',title=title,key=dest,value=val,unit=unit,
                        latex=expression+'　'+', '.join(f'{k}={show(v[k])}' for k in parents)+f' → {val:.8g} '+unit)
        self.rules[dest].append(Rule(title,tuple(parents),run,'transfer'))

    def connect(self,dest,source,why):
        want=self.units[dest];given=self.units[source]
        ratio=convert(1,canon(given),want)
        self.derive(dest,[source],want,why,lambda x:x*ratio,
                    f'{source} → {dest}'+(f'，{given} 转 {want} 乘 {ratio:g}' if ratio!=1 else ''))

    def solve(self,k,stack=()):
        if not stack:self.available=self.reachable()
        self.visits+=1
        if self.visits>5000 or len(stack)>30:raise ValueError('依赖过多，请明确模型与所求量')
        if k in self.known:
            return dict(kind='given',key=k,value=self.known[k],unit=self.units.get(k,'1'),source=self.origins.get(k,'题面已知'))
        if k in stack:
            path=' → '.join((*stack[stack.index(k):],k))
            if path not in self.cycles:self.cycles.append(path)
            return dict(kind='cycle',key=k,missing=[k],issue='循环依赖 '+path)
        if k in self.memo:
            x=self.memo[k]
            if 'value' not in x:return x
            return dict(kind='reuse',key=k,value=x['value'],unit=x['unit'],source='复用前面已算出的量')
        bad=[];good=[]
        for opt in sorted(self.rules[k],key=lambda e:e.inverse):
            if k in self.available and any(x not in self.available for x in opt.args):continue
            if opt.inverse and opt.args[0] not in self.available:continue
            # 一条等式不能拿本次要求的量倒推出自己。其余路径仍需比较。
            if opt.inverse and any(x in stack for x in opt.args):continue
            children=[self.solve(parent,stack+(k,)) for parent in opt.args]
            absent=list(dict.fromkeys(x for child in children for x in child.get('missing',[])))
            node=dict(kind='formula',key=k,formula=opt.key,title=opt.title,children=children,inverse=opt.inverse)
            if any('value' not in c for c in children):
                bad.append(dict(node,missing=absent,issue=next((c['issue'] for c in children if c.get('issue')),'')))
                continue
            try:
                res=opt.run({c['key']:c['value'] for c in children})
                self.calls+=1
                good.append(dict(node,value=res['value'],unit=res['unit'],latex=res['latex']))
            except (ArithmeticError,ValueError,TypeError) as e:bad.append(dict(node,missing=[],issue=str(e)))
        if not good:
            if bad:return min(bad,key=lambda b:('循环依赖' in b['issue'],len(b['missing']),b.get('inverse',False)))
            return dict(kind='missing',key=k,unit=self.units.get(k,''),missing=[k])
        selected=good[0]
        for other in good[1:]:
            if not math.isclose(selected['value'],other['value'],rel_tol=1e-5,abs_tol=1e-25):
                reason=f"{k} 的两条路径不一致，{selected['title']} 得 {selected['value']:.7g}，{other['title']} 得 {other['value']:.7g}"
                self.conflicts.append(reason)
                return dict(kind='conflict',key=k,issue=reason,children=good)
        self.memo[k]=selected
        return selected

    def evaluate(self,goals):
        if not goals or len(goals)>20:raise ValueError('请指定 1 到 20 个目标量')
        trees=[];answers={};issues=[];missing=[]
        checked={}
        def crosscheck(tree):
            # 已给的中间量也可能与其他条件矛盾。例如只问功耗，却同时给出负载与链延时。
            if tree['kind']=='given':
                k=tree['key']
                if not self.rules.get(k):return tree
                if k not in checked:
                    check=Backsolve({n:v for n,v in self.known.items() if n!=k},self.origins)
                    check.rules=self.rules;check.units=self.units
                    checked[k]=check.solve(k) if k in check.reachable() else None
                other=checked[k]
                if other and other['kind']=='conflict':return other
                if other and 'value' in other and not math.isclose(other['value'],tree['value'],rel_tol=1e-5,abs_tol=1e-24):
                    why=f"{k} 的给定值与公式计算值不一致，给定 {tree['value']:.7g}，反算 {other['value']:.7g} {tree['unit']}"
                    return dict(key=k,kind='conflict',issue=why,children=[tree,other])
                return tree
            if tree['kind']=='reuse':return tree
            if not tree.get('children') or 'value' not in tree:return tree
            children=[crosscheck(ch) for ch in tree['children']]
            conflict=next((ch for ch in children if ch.get('issue')),None)
            if conflict:
                return dict(key=tree['key'],kind='conflict',issue=conflict['issue'],children=children)
            return tree
        for g in dict.fromkeys(goals):
            tree=crosscheck(self.solve(g))
            trees.append(tree)
            if 'value' in tree:answers[g]=dict(value=tree['value'],unit=tree['unit'])
            else:
                missing.extend(tree.get('missing',[]))
                if tree.get('issue'):issues.append(tree['issue'])
        ordered=[];seen=set()
        def postorder(t):
            # 另一候选路径可能先计算了公有依赖。按所选树补齐首次出现的节点。
            if t.get('kind')=='reuse' and t['key'] not in seen and t['key'] in self.memo:t.update(self.memo[t['key']])
            for child in t.get('children',[]):postorder(child)
            if 'latex' in t and t['key'] not in seen:ordered.append(t);seen.add(t['key'])
        for t in trees:postorder(t)
        if any(t['kind']=='conflict' for t in trees):answers.clear()
        return dict(trees=trees,outputs=answers,missing=list(dict.fromkeys(missing)),issues=list(dict.fromkeys(issues)),
                    cycles=self.cycles[:10],order=[r['key'] for r in ordered],
                    rows=[{k:v for k,v in z.items() if k!='children'} for z in ordered])

def derive(params,targets,formulas):
    if not isinstance(params,dict) or not isinstance(targets,list) or not isinstance(formulas,list) or not 1<=len(formulas)<=24:
        raise ValueError('参数需要字典，目标量和公式集需要列表')
    if set(formulas)-TABLE.keys():raise ValueError('未知公式')
    allowed={k for f in formulas for k in TABLE[f]['units']}
    if (params.keys()|set(targets))-allowed:raise ValueError('变量不在所选公式内')
    if any(type(v) not in (float,int) or not math.isfinite(v) or abs(v)>1e32 for v in params.values()):raise ValueError('需按公式单位输入有限数值')
    engine=Backsolve(params)
    for name in dict.fromkeys(formulas):engine.add(name)
    return engine.evaluate(targets)
