'use strict';
// 用同一份页面代码模拟选择、粘贴、手动编辑和异步识别，完全离线。
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=name=>fs.readFileSync(path.resolve(__dirname,'..','web',name),'utf8');
const controls={},ids={},listeners={},requests=[];
let replaceOK=false;
function el(tag,textContent='',className=''){
 return {tag,textContent,className,value:'',dataset:{},children:[],setAttribute(){},removeAttribute(k){delete this[k]},
  append(...items){this.children.push(...items);if(tag==='select'&&!this.value)this.value=items[0].value},
  replaceChildren(...items){this.children=items},addEventListener(name,cb){listeners[name]=cb}}
}
function button(text,onclick){return controls[text]=Object.assign(el('button',text),{onclick})}
class Reader{readAsDataURL(f){this.result='data:'+f.type+';base64,'+f.raw;this.onload()}}
function api(name,body){
 assert.equal(name,'ocr');assert.deepEqual(Object.keys(body),['images']);
 return new Promise((resolve,reject)=>requests.push({raw:body.images[0],resolve,reject}))
}
const panel=vm.runInNewContext(read('practice.js')+';practicePanel',{
 $:name=>(ids[name]??=el('div')),data:{tools:{mux:{title:'电路',fields:[]}}},el,button,
 add:(item,...kids)=>{item.append(...kids);return item},option:(title,value)=>({value,title}),
 FileReader:Reader,api,confirm:()=>replaceOK,createImageBitmap:async f=>({width:700,height:500,close(){}})
});
const root=el('form'),q=el('textarea'),tick=()=>new Promise(resolve=>setImmediate(resolve));
let changes=0;
const p=panel(root,q,()=>{},()=>{},()=>{changes++;p.questionChanged()});
const file=raw=>({type:'image/png',size:1234,raw});
const answer=text=>({editable:text,diagram:{kind:'text'},review:[]});
async function main(){
 p.visible(true);q.value='我输入的前缀';
 const first=p.attach(file('one'));await tick();
 assert.equal(p.pending(),true);assert.equal(requests[0].raw,'one');
 q.value+='，继续输入';
 requests[0].resolve(answer('R=13kΩ'));await first;
 assert.equal(q.value,'我输入的前缀，继续输入\n\nR=13kΩ');assert.equal(p.reading().image_input,'prefilled');
 assert.equal(p.image(),'one');assert.equal(p.pending(),false);assert.equal(p.reading().image_converted,false);
 q.value=q.value.replace('13','31');p.questionChanged();
 assert.equal(p.reading().image_input,'edited');assert.equal(p.image(),'one');
 await p.attach(file('cancel'));assert.equal(p.image(),'one');assert.equal(requests.length,1);
 replaceOK=true;
 const second=p.attach(file('two'));await tick();const next=p.attach(file('three'));await tick();
 requests[2].resolve(answer('C=19pF'));await next;requests[1].resolve(answer('过期内容'));await second;
 assert.equal(q.value,'我输入的前缀，继续输入\n\nC=19pF');assert.equal(p.image(),'three');
 controls['移除题图'].onclick();assert.equal(q.value,'我输入的前缀，继续输入');assert.equal(p.image(),'');
 q.value='';
 let prevented=false;
 listeners.paste({clipboardData:{files:[file('clipboard')]},preventDefault(){prevented=true}});
 await tick();assert.equal(prevented,true);assert.equal(requests[3].raw,'clipboard');
 requests[3].resolve(answer('上路使能 = !K'));await tick();
 assert.equal(q.value,'上路使能 = !K');q.value='上路使能 = K';p.questionChanged();
 controls['移除题图'].onclick();assert.equal(q.value,'上路使能 = K');
 q.value='';const stale=p.attach(file('late'));await tick();p.questionChanged(true);
 requests[4].resolve(answer('不应回填'));await stale;
 assert.equal(q.value,'');assert.equal(p.image(),'');
 const fail=p.attach(file('original'));await tick();requests[5].reject(Error('本机识别不可用'));await fail;
 assert.equal(p.image(),'original');assert.equal(p.pending(),false);assert.equal(changes>0,true);
 console.log('PASS OCR input, paste, original bytes, manual edits, cancellation, replacement, stale requests and error recovery')
}
main().catch(err=>{console.error(err);process.exitCode=1});
