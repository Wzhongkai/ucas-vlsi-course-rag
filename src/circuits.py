"""网页和便携服务共用一个纯 JS 画图器。只执行包内脚本，题干通过函数参数传递。"""
from pathlib import Path
import json,re
from symbols import logic_marks
import quickjs
SOURCE=(Path(__file__).resolve().parents[1]/'web'/'practice.js').read_text('utf8')
ENGINE=SOURCE[SOURCE.index('const Circuit ='):] + r"""
function describe(input){
 const m=Circuit.detect(input);
 if(!m?.plan)return '';
 const {plan,requested}=m;
 const diagrams=requested.map(mode=>{
 const c=plan.reduced[mode];
 const lines=Circuit.notes(plan,c);
 if(!/欧拉|栅序|扩散|拓扑|Euler|版图/i.test(input)){
   const i=lines.findIndex(s=>/欧拉/.test(s));if(i>=0)lines.splice(i);
 }
 const desc=[Circuit.modes[mode]+'　'+plan.formula,...lines,
             '按原式核对 '+plan.rows.length+' 组输入，逻辑一致。'];
 return {formula:plan.formula,latex:plan.name+'='+Circuit.latex(plan.tree),expr:m.s,mode,rows:plan.rows.length,count:c?.count,
      steps:desc.join('\n'),svg:Circuit.svg(plan,mode)}
 });
 return JSON.stringify({...diagrams[0],modes:requested,steps:diagrams.map(x=>x.steps).join('\n\n'),
      ...(diagrams.length>1?{alternatives:diagrams.slice(1)}:{})})
}
"""
def circuit(q):
    q=logic_marks(q)
    if not re.search(r"[a-zA-Z].*[=＝+·*!~⊕⊙'^]|[!~¬(]|[画绘]|^[a-dA-D]{2,4}$",q,re.S):return None
    try:
        ctx=quickjs.Context()
        ctx.set_memory_limit(32*1024**2)
        ctx.set_max_stack_size(1024*1024)
        ctx.set_time_limit(.8)
        ctx.eval(ENGINE)
        out=ctx.get('describe')(q)
        if out:return json.loads(out)
    except (quickjs.JSException,ValueError,OverflowError,UnicodeError):
        return None
    return None
