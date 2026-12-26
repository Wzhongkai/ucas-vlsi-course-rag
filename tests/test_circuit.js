'use strict';
// Optional development check: node tests/test_circuit.js. No browser, server or model needed.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const src=fs.readFileSync(path.join(__dirname,'..','web','practice.js'),'utf8');
const C=require('node:vm').runInNewContext(src+'\nCircuit');
let examples=0,rows=0;
function test(s,f,count=null){
 const p=C.build(s);
 if(count!==null)assert.equal(p.reduced.static.count,count,s);
 for(const r of p.rows){
   assert.equal(r.out,Number(f(r.v)),s+JSON.stringify(r.v));
   C.svg(p,'logic',false,r);
   for(const impl of [p.reduced,p.plain]){
     for(const m of Object.values(impl)){
       const evalState=C.simulate(m,r.v,1);
       assert.equal(evalState.out,r.out,s);
       if(m.wire)continue;
       if(m.mode==='tg'){
         assert.equal(m.count,4+2*m.invs.length);
         assert.equal(m.data.length,2);continue
       }
       assert.equal(m.count,m.devices.length+2*(m.invs.length+m.stages));
       if(m.mode==='static')assert.notEqual(evalState.low,evalState.high);
       else{
         const pre=C.simulate(m,r.v,0);
         assert.ok(pre.high&&!pre.low&&pre.x===1);
         assert.ok(!evalState.high)
       }
     }
   }
   rows++
 }
 for(const mode of Object.keys(C.modes))for(const plain of [false,true]){
   if(mode==='tg'&&!p.reduced.tg)continue;
   const pic=C.svg(p,mode,plain,p.rows[0]);
   assert.ok(pic.startsWith('<svg')&&pic.endsWith('</svg>'));
   assert.doesNotMatch(pic,/undefined|NaN|Infinity|<script|href=|onload=/);
   const impl=(plain?p.plain:p.reduced)[mode];
   if(impl?.devices)assert.equal((pic.match(/<title>[NP]MOS /g)||[]).length,impl.devices.length)
 }
 examples++;return p
}
const majority=test('F=!(AB+AC+BC)',({A,B,C})=>A+B+C<2,10);
assert.equal(majority.plain.static.count,12);
assert.equal(majority.reduced.domino.count,11);
assert.equal(majority.reduced.domino.stages,2);
assert.equal(majority.reduced.static.invs.length,0);
assert.equal(majority.reduced.static.pdn,'(A 串 (B 并 C)) 并 (B 串 C)');
assert.equal(majority.reduced.static.pun,'(A 并 (B 串 C)) 串 (B 并 C)');
test('Out=¬(AB+AC+BC)',({A,B,C})=>A+B+C<2,10);
const d=test('Y=¬[D+A(B+C)]',({A,B,C,D})=>!(D||A&&(B||C)),8);
assert.ok(C.notes(d,d.reduced.static)[0].includes('Dₙ = D +'));
const ao=test('Y=AB+C',({A,B,C})=>A*B||C,8);
assert.equal(ao.reduced.static.stages,1);
assert.equal(ao.reduced.domino.stages,1);
test('F(A,B,C) = (A·B+C)′',({A,B,C})=>!(A*B||C),6);
test('y = \\overline{a\\cdot b+c}',({A,B,C})=>!(A*B||C),6);
test('Y=(A+B)(C+D)',({A,B,C,D})=>(A||B)&&(C||D),10);
test("Y=A'B+AB'",({A,B})=>A!==B,12);
test('F=A⊕B',({A,B})=>A!==B,12);
test('F=A⊙B',({A,B})=>A===B,12);
test('F=\\bar A B+ A \\bar B',({A,B})=>A!==B,12);
test('F=A+B^CD',({A,B,C,D})=>A||(B^(C*D)));
test('Y=~(a&b)',({A,B})=>!(A&&B),4);
test('f=!(a∨b)',({A,B})=>!(A||B),4);
test('F=!(A && (B || !C))',({A,B,C})=>!(A&&(B||!C)));
test('X=AB+CD',({A,B,C,D})=>A*B||C*D,10);
test('Y=A ⊕ B ⊕ C',({A,B,C})=>A^B^C);
test('Q=!P·!(A&B)+P·!C',({A,B,C,P})=>P?!C:!(A&&B));
test('F=A+A·B',({A})=>A,0);
test("Y=AA'",()=>0,0);
test('F=1',()=>1,0);
test('F(C,B,A)=B',({B})=>B,0);
test('Y=（A＋B）×（Ｃ＋Ｄ）',({A,B,C,D})=>(A||B)&&(C||D));
test('F=!A',({A})=>!A,2);
test('Y=!(AB+CD+EF+GH)',({A,B,C,D,E,F,G,H})=>!(A*B||C*D||E*F||G*H),16);
for(const bad of ['',')','()','F=A+', 'Y=A1','F=AB+A/B','F=!F','F(A,B)=C','F(A,A)=A','F=1.2V',
  'W=ABCDEFGHI','F=A=B','Y=<img onload=alert(1)>','F=A^B^C^D^E^G^H','F='+'('.repeat(181)])assert.throws(()=>C.build(bad),bad);
for(const q of ['VDD=2.5 V','6.52','Q16a','RC','PUN 与 PDN','如何画 VTC','画 AOI21','画 np-CMOS','V=IR',
  '静态 CMOS','SRAM','求建立时间','F=A+B，Y=C+D','反相器开关阈值怎么求'])assert.equal(C.detect(q),null,q);
for(const [q,mode] of [['画出 Y=¬[D+A(B+C)] 的互补 CMOS 门电路图','static'],
  ['门级逻辑 F = A ⊕ B','logic'],['画出 NMOS 多米诺电路 Out=!(AB+AC+BC)','domino'],
  ['AB','static'],['(A+B)(C+D)','static'],["画出 (AB+CD)' 的电路图",'static'],['F=A与B','static']]){
 const m=C.detect(q);assert.equal(m?.mode,mode,q);assert.ok(m.plan);
 assert.ok(C.forModel(q,m).includes(m.plan.formula));assert.ok(C.forSearch(q,m).startsWith(q))
}
assert.ok(C.detect('F=A+').error);
assert.equal(C.forModel('VTC',null),'VTC');
// Deterministic random syntax trees with an independent per-vector oracle.
let seed=7019;
const rnd=n=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return Math.floor(seed/4294967296*n)};
function gen(depth){
 if(!depth||rnd(6)===0){const k='ABCD01'[rnd(6)];return [k,v=>Number(v[k]??k)]}
 const [x,a]=gen(depth-1),op=rnd(4);
 if(!op)return ['!('+x+')',v=>!a(v)];
 const [y,b]=gen(depth-1);
 return ['('+x+' +&^'[op]+y+')',v=>op===1?a(v)||b(v):op===2?a(v)&&b(v):Number(a(v))^Number(b(v))]
}
for(let i=0;i<180;i++){const [s,f]=gen(3);test('Y='+s,f)}
// Enumerate every three-input function, including constants and unused inputs.
for(let mask=0;mask<256;mask++){
 const terms=[];
 for(let i=0;i<8;i++)if(mask&(1<<i)){
   terms.push(['A','B','C'].map((key,j)=>(i&(4>>j)?'':'!')+key).join(''))
 }
 test('Y(A,B,C)='+(terms.join('+')||'0'),({A,B,C})=>(mask>>(4*A+2*B+C))&1)
}
console.log('PASS',examples,'expressions,',rows,'truth rows, static + domino, factored + unfactored, gate SVGs and query detection');
