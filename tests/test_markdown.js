'use strict';
// node tests/test_markdown.js
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=path.join(__dirname,'..','web');
const view=fs.readFileSync(path.join(root,'viewer.js'),'utf8'),qa=fs.readFileSync(path.join(root,'qa.js'),'utf8');
const md=vm.runInNewContext(view.slice(view.indexOf('// BEGIN bundled markdown-it'))+';courseMarkdown',
  {katex:require(path.join(root,'math/katex.min.js'))});
const solver=vm.runInNewContext(qa.slice(0,qa.indexOf('// END condition matcher'))+';ExamMath');
const inverter="### 静态 CMOS 反相器\n\n- **NMOS**：$V_{Tn}=0.4\\,V$，$V_{DSATn}=0.63\\,V$，$\\mu_n C_{ox}=115\\,\\mu A/V^2$\n- **PMOS**：$V_{Tp}=-0.4\\,V$，$V_{DSATp}=-1\\,V$，$\\mu_p C_{ox}=-30\\,\\mu A/V^2$\n- $V_{DD}=2.5\\,V$，$L_n=L_p=0.25\\,\\mu m$\n\n1. 忽略沟长调制，求 $V_M=1.25\\,V$ 时的宽度比 $W_p/W_n$。";
const rc="### 一阶 RC\n\n**已知条件**\n\n| 参数 | 数值 |\n| --- | --- |\n| 电阻 | $R=5\\,\\mathrm{k}\\Omega$ |\n| 电容 | $C=3\\,\\mathrm{fF}$ |\n\n1. 求时间常数 $\\tau=RC$。\n2. 求 $V_{out}$ 从 $0.2V_{DD}$ 到 $0.8V_{DD}$ 的上升时间。";
for(const text of [inverter,rc]){
 const markup=md.render(text);
 assert.match(markup,/<h3>/);assert.match(markup,/<ol>/);assert.match(markup,/class="katex"/);
 assert.doesNotMatch(markup,/math-error/);
 const plan=solver.solve(md.query(text));
 assert.equal(plan.missing.length,0);
 assert.doesNotMatch(md.render(plan.latex),/math-error/);
}
assert.match(md.render(rc),/<table>/);
assert.match(md.render(inverter),/<strong>NMOS/);
assert.ok(Math.abs(solver.solve(md.query(inverter)).values.ratio-3.6915)<1e-8);
assert.ok(Math.abs(solver.solve(md.query(rc)).values.duration-15*Math.log(4))<1e-8);
assert.match(md.render('> 推导\n\n$$\n\\frac{W_p}{W_n}\n$$'),/katex-display/);
assert.match(md.render('**结论** \\(\\tau=RC\\)'),/class="katex"/);
assert.match(md.render('\x60\x60\x60c\nW = 2 * L;\n\x60\x60\x60'),/<pre><code/);
assert.equal(md.query('F=!(AB+AC+BC)'), 'F=!(AB+AC+BC)');
for(const s of ['上路下拉 = A&B\n下路下拉 = C\n上路使能 = !P\n下路使能 = P',
                '上拉导通 = !A&!C+!B&!C\n下拉导通 = A&B+C','tox=2×10^-8m, ND=10^20/cm³']){
  assert.equal(md.query(s),s);
}
assert.doesNotMatch(md.render('![附图](https://example.org/a.png)'),/<img/);
assert.match(md.render('![课程电路图](/solution/16-1.png)'),/img class="course-figure"/);
assert.match(md.render('![动态计算图](/diagram/0.svg)',[{svg:'<svg/>'}]),/data:image\/svg\+xml/);
assert.doesNotMatch(md.render('![附图](/diagram/0.svg)'),/<img/);
assert.doesNotMatch(md.render('![附图](file:///C:/anything.png)'),/<img/);
assert.match(md.render('### 开头\n\n'+('长答案测试\n'.repeat(2400))+'\n\n**最后一个小问**'),/<strong>最后一个小问<\/strong>/);
const s=qa.slice(qa.indexOf(' function render(job,doc)'),qa.indexOf(' async function processQueue()'));
let value;
const element=()=>({append(){},replaceChildren(){}});
const render=vm.runInNewContext(s+';render',{el:element,showBasis(){},updatePhoto(){},isGenerated:()=>true,
  courseMarkdown:{...md,view:md.render},button:(text,cb)=>{cb({currentTarget:{}})},copy:t=>{value=t}});
const markdown='### 结果\n\n**第一问** $I=2$';
render({head:element(),result:element(),query:''},{answer:markdown,provider:'deepseek',solution:[{steps:'作业原解'}],calculations:[{steps:'复算'}]});
assert.equal(value,markdown);
console.log('PASS Markdown questions, answers, math, long text, model-only copy and tool matching.');
