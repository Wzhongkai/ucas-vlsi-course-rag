'use strict';
let data,byId,chapter=0,kind='',results=[],chosen=null,request=0,serial=0,activeQuery='',toastTimer;
function bookAt(c){return data.textbooks?.find(book=>book.chapter===+c)}
function bookEntry(c,p){return byId['B'+String(c).padStart(2,'0')+'-'+String(p).padStart(4,'0')]}
function makeMenus(){
 $('chapters').replaceChildren();$('categories').replaceChildren();$('ch').replaceChildren();$('kind').replaceChildren(option('全部类型',''));
 data.names.forEach((name,i)=>{
   const book=bookAt(i);
   const label=i?name:data.textbooks?.length?'全部资料':'全部课程';
   if(book&&book===data.textbooks[0])$('chapters').append(el('div','参考教材','overline second'));
   const b=button('',()=>filter(i,kind),chapter===i?'on':'');
   const count=!i?data.entries.length:data.study?data.entries.filter(r=>r.chapter===i).length:data.pages[i];
   if(book){b.title=[book.title,book.author,book.pages+' 页'].filter(Boolean).join(' · ');b.classList.add('book-tab')}
   add(b,el('em',book?'书':i?String(i).padStart(2,'0'):'∑'),el('span',book?label.replace(/（第\d+版）$/,''):label),el('b',count));
   $('chapters').append(b);$('ch').append(option(book?'教材　'+label:(i?i+'  ':'')+label,i))
 });
 for(const [k,name] of Object.entries(data.kinds)){
   if(($('blind').checked&&k==='homework')||(data.study&&!data.counts[k]))continue;
   const scope=bookAt(chapter)&&k!=='textbook'||!bookAt(chapter)&&k==='textbook'?0:chapter;
   const count=data.entries.filter(r=>r.kind===k&&(!scope||r.chapter===scope)).length;
   const b=button(name,()=>filter(chapter,kind===k?'':k),kind===k?'on':'');b.append(el('b',count));
   $('categories').append(b);$('kind').append(option(name+'  '+count,k))
 }
 $('kind').value=kind;$('ch').value=chapter
}
function setQuery(q){
 $('query').value=q;$('query').dispatchEvent(new CustomEvent('input',{detail:{replaceQuestion:true}}))
}
function filter(c,k){
 const oldBook=bookAt(chapter),newBook=bookAt(c),changed=chapter!==c;
 if(changed&&k==='textbook'&&!newBook)k='';
 if(changed&&newBook&&k!=='textbook')k='';
 if(!changed&&((newBook&&k&&k!=='textbook')||(!newBook&&k==='textbook')))c=0;
 const keep=oldBook||newBook||k==='textbook'||kind==='textbook';
 chapter=c;kind=k;if(!keep)setQuery('');makeMenus();search()
}
$('ch').onchange=()=>filter(+$('ch').value,kind);$('kind').onchange=()=>filter(chapter,$('kind').value)
function runQuery(q){chapter=0;kind='';makeMenus();setQuery(q);search()}
$('mode').onchange=()=>search();
$('blind').onchange=()=>{if(kind==='homework')kind='';makeMenus();search()};
document.addEventListener('keydown',e=>{if(e.key==='/'&&!e.isComposing&&!$('modal').open&&!e.target.matches('input,textarea,select')){e.preventDefault();$('query').focus();$('query').select()}});
function filtered(){return data.entries.filter(r=>(!$('blind').checked||r.kind!=='homework')&&(!kind||r.kind===kind)&&(!chapter||chapter===r.chapter)).sort((a,b)=>{
  const seq=['method','homework','example','guide','page','textbook'];return seq.indexOf(a.kind)-seq.indexOf(b.kind)||(a.kind==='homework'?a.id.localeCompare(b.id):a.chapter-b.chapter||a.p1-b.p1)
})}
const records=[];
let currentRecord=null;
function showRecords(current=null){
 currentRecord=current;
 $('answers').replaceChildren();$('recent').replaceChildren();
 if(current)$('answers').append(current.tab);
 const older=records.filter(r=>r!==current&&(!$('blind').checked||r.blind)).reverse();
 if(older.length)$('recent').append(el('div','最近检索','bundle-heading'),...older.map(r=>r.tab))
}
function showMatches(rows){
 results=rows;
 $('matches').replaceChildren();$('hits').scrollTop=0;$('hits').scrollLeft=0;
 $('total').textContent=results.length+' 条资料';
 if(currentRecord&&rows.length)$('matches').append(el('div','匹配资料','bundle-heading'));
 for(const r of rows){
   const bt=button('',()=>select(r),'result');bt.dataset.id=r.id;bt.title=r.title;
   const match=r.match||((r.subquestions||[]).length?'第 '+r.subquestions.join('、')+' 问':'');
   const source=r.kind==='textbook'?data.names[r.chapter]+' · P'+r.p1:data.study?data.names[r.chapter]:r.chapter+' 讲 · P'+r.p1;
   add(bt,el('small',r.type+'　'+source+(match?' · '+match:'')),el('span',r.title));$('matches').append(bt)
 }
}
function findMatches({q,chapter,kind,mode,exclude_homework}){
 return api('search',{q,k:20,chapter,kind,mode,exclude_homework}).then(x=>x.results)
}
async function search(){
 const t=++request;activeQuery=$('query').value.trim();const all=!activeQuery&&!chapter&&!kind;
 const view=serial;
 showRecords();
 $('scope').textContent=activeQuery?'检索结果':kind?data.kinds[kind]:chapter?data.names[chapter]:'专题与例题';
 $('total').textContent='…';
 if(activeQuery){
   try{const rows=await findMatches({q:activeQuery,chapter,kind,mode:$('mode').value,exclude_homework:$('blind').checked});if(t!==request)return;results=rows}
   catch(e){if(t===request){$('total').textContent='未完成';$('matches').replaceChildren();toast(e.message)}return}
 }else{
   const highlights=['D06-21','D02-19','D06-20','D01-09','D05-03','D06-06','D07-10','D08-06','D09-05','D10-09','Q16b','Q20'].filter(id=>!$('blind').checked||!id.startsWith('Q'));
   results=all?[...highlights.map(id=>byId[id]).filter(Boolean),...filtered().filter(x=>x.kind==='method'&&!highlights.includes(x.id))]:filtered()
 }
 showMatches(results);
 if(view!==serial)return;
 if(results.length)select(results[0]);else{chosen=null;++serial;$('reader').replaceChildren(el('div','当前筛选范围没有匹配内容，试试其他章节或资料类型。','tip'))}
}
function pagePane(row){
 const box=el('section',null,'refs'),tabs=el('div',null,'row'),viewer=el('div');
 add(box,el('strong','原始资料'),tabs,viewer);
 const sources=row.sources;
 function show(index,p){
    const f=sources[index],c=f.chapter,imgurl=c!=null?'/page/'+c+'/'+p+'.png':f.image;
    if(row.kind==='textbook'&&p!==row.p1&&bookEntry(c,p))return select(bookEntry(c,p));
    const page=byId['P'+String(c).padStart(2,'0')+'-'+String(p).padStart(3,'0')];
    const title=page?page.title:c===0?'作业原题 · P'+p:f.label;
    Array.from(tabs.children).forEach((n,j)=>n.className=j===index?'on':'');
    viewer.replaceChildren();const bar=el('div',null,'pagebar');
    if(c!=null){
      const prev=button('上一页',()=>show(index,p-1)),next=button('下一页',()=>show(index,p+1));
      prev.disabled=p<=1;next.disabled=p>=data.pages[c];
      const sel=el('select');sel.setAttribute('aria-label','页码');for(let i=1;i<=data.pages[c];i++)sel.append(option(i+' / '+data.pages[c],i));
      sel.value=p;sel.onchange=()=>show(index,+sel.value);
      add(bar,prev,sel,next,link('打开 PDF ↗','/pdf/'+c+'#page='+p))
    }else bar.append(link('单独查看 ↗',imgurl));
    const im=el('img');im.alt=title;im.src=imgurl;im.loading='lazy';
    const zoom=button('',()=>large(c,p,imgurl,title),'pageview');zoom.setAttribute('aria-label','放大 '+title);zoom.title='放大查看';zoom.append(im);
    add(viewer,bar,zoom)
 }
 if(row.kind!=='textbook')sources.forEach((f,i)=>tabs.append(button(i===0?'课件 P'+row.p1+(row.p2===row.p1?'':'–'+row.p2):f.label,()=>show(i,f.page))));
 const idx=row.id.startsWith('Q16')&&row.id!=='Q16c'?sources.length-(row.id==='Q16b'?2:1):row.kind==='homework'?1:0;
 show(idx,sources[idx].page);return box
}
function large(c,p,url,title){
 const box=modal(title,true);let img=el('img',null,'figbig');img.alt=title;img.src=url;
 if(c!=null){
   let bar=el('div',null,'pagebar');
   function shift(x){const r=byId['P'+String(c).padStart(2,'0')+'-'+String(x).padStart(3,'0')];large(c,x,'/page/'+c+'/'+x+'.png',bookAt(c)?data.names[c]+' · PDF P'+x:r?r.title:'作业原题 P'+x)}
   const prev=button('上一页',()=>shift(p-1)),next=button('下一页',()=>shift(p+1));prev.disabled=p===1;next.disabled=p===data.pages[c];
   add(bar,prev,el('span',p+' / '+data.pages[c]),next,link('原尺寸 ↗',url));box.append(bar)
 }
 box.append(img)
}
async function select(r){
 const t=++serial;
 document.querySelectorAll('.result').forEach(n=>n.classList.toggle('active',n.dataset.id===r.id));
 const full=r.body&&!r.excerpt&&r.kind!=='example'?r:await api('item',{id:r.id});if(t!==serial)return;chosen=full;
 const a=$('reader');a.replaceChildren();a.scrollTop=0;
 const top=el('div',null,'item-top');
 if(currentRecord){
   const parent=currentRecord;
   top.append(button('← 返回本次检索',()=>parent.tab.click()))
 }
 add(top,el('span',full.type,'tag'),el('span',full.source),el('span',full.id,'code'));
 add(a,top,el('h1',full.title));
 if(!currentRecord&&!results.some(x=>x.id===full.id)&&results.length)a.append(button('← 返回当前列表首条',()=>select(results[0])));
 if(full.solution){a.append(link('查看整题与全部作业 ↗','/homework#q'+full.solution[0].n));showSolution(a,full.solution)}
 else if(full.latex)a.append(calculation(full));
 else if(full.question){
   add(a,el('p',full.question,'lead'),el('h2','推导与方法'),richText(full.details.how),el('h2','结果与例子'),richText(full.details.example),add(el('div',null,'check'),el('b','核对'),full.details.check))
 }else if(full.kind!=='page'&&full.kind!=='textbook')a.append(richText(full.body));
 const act=el('div',null,'actions');
 if(full.tool&&(!full.solution||Object.keys(full.params||{}).length))act.append(button('代入参数复算',()=>toolbox(full.tool,full.params),'solid'));
 act.append(button('复制条目',e=>copy('['+full.id+'] '+full.source+'\n'+full.title+'\n'+(full.latex||full.body),e.currentTarget)));
 if(full.kind==='page')act.append(button('查相关讲解',()=>{chapter=full.chapter;kind='method';makeMenus();setQuery(full.title);search()}));
 if(full.kind!=='page'&&full.kind!=='textbook')act.append(button('查同类题',()=>runQuery(full.title)));
 a.append(act);
 if(full.kind==='textbook'){
   const b=el('details');
   const name=full.method==='text'?'查看提取文字':'查看 OCR 文字，公式与接线请核对原页';
   b.append(el('summary',name),el('p',full.body||'本页没有可提取的文字。','textblock'));a.append(b)
 }
 if(full.sources?.length)a.append(pagePane(full));
 if(full.kind==='page'){
   const b=el('details');b.append(el('summary','查看可提取文字，公式与接线以原图为准'),el('p',full.body,'textblock'));a.append(b)
 }
 const related=data.entries.filter(x=>x.id!==full.id&&x.chapter===full.chapter&&['method','guide','homework'].includes(x.kind)&&x.p2>=full.p1&&x.p1<=full.p2).sort((a,b)=>Math.abs(a.p1-full.p1)-Math.abs(b.p1-full.p1));
 if(related.length){
   a.append(el('h2','同页讲解'));
   related.filter(x=>!$('blind').checked||x.kind!=='homework').slice(0,6).forEach(x=>a.append(button(x.type+'　'+x.title,()=>select(x),'related')))
 }
}
function toolbox(key='rc',prefill={}){
 const box=modal('计算工具'),sel=el('select',null,'tool-select');sel.setAttribute('aria-label','公式选择');
 if(data.rag_pipeline)box.append(add(el('div',null,'tool-shortcuts'),button('按公式计算与反求',()=>formulaPanel(),'formula-entry'),button('符号与单位转换',()=>symbolPanel(),'formula-entry')));
 sel.append(option('布尔表达式画电路图','circuit'));
 for(const [id,z] of Object.entries(data.tools))sel.append(option(z.title,id));
 sel.value=key;
 sel.onchange=()=>toolbox(sel.value);
 if(key==='circuit'){
   box.append(sel);circuitEditor(box,prefill.expr||Circuit.detect($('query').value)?.s);return
 }
 const hint=el('p','参数框内为示例值，请按题意更换。多项数据用逗号分隔。','small'),form=el('form'),grid=el('div'),out=el('div',null,'calc-result');
 grid.id='params';const submit=el('button','计算','solid');submit.type='submit';
 let source='';
 const reset=button('恢复示例',()=>toolbox(key)),act=add(el('div',null,'actions'),submit,reset,button('复制结果',e=>copy(source||out.textContent,e.currentTarget)));
 add(form,grid,act);add(box,sel,hint,form,out);
 const spec=data.tools[key];spec.fields.forEach(f=>{
   const label=el('label',f.label),input=el('input');input.name=f.name;input.value=prefill[f.name]??f.default;input.autocomplete='off';input.required=f.name!=='rhs';
   if(typeof f.default==='number'){input.type='number';input.step='any'}label.append(input);grid.append(label)
 });
 let turn=0;
 form.onsubmit=async e=>{
   if(e)e.preventDefault();const tick=++turn;const values=Object.fromEntries(new FormData(form));
   try{const z=await api('solve',{tool:key,params:values});if(tick!==turn)return;out.className='calc-result';source=calculationText(z);out.replaceChildren(calculation(z))}
   catch(ex){if(tick!==turn)return;source='';out.className='calc-result err';out.textContent='检查参数　'+ex.message}
 };
 form.oninput=()=>{++turn;source='';out.textContent='已修改参数，请点击计算。'};form.onsubmit()
}
$('toolbox').onclick=()=>toolbox(chosen?.tool||'rc',chosen?.params||{});
async function init(){
 data=await api('catalog');byId=Object.fromEntries(data.entries.map(r=>[r.id,r]));
 $('state').textContent=(data.study?'自编笔记':'本地资料')+' · '+data.entries.length+' 条';
 if(data.study){
   $('blind').parentElement.hidden=true;
   const note=document.querySelector('.endnote');
   if(note)note.textContent='公开笔记版不含课件原页和老师答案。请粘贴题干或附图检索。'
 }
 for(const [label,q] of [['反相器阈值','开关阈值 VM 和噪声容限如何计算'],['时钟偏差','有反馈时如何求允许的最大时钟偏差'],['作业第 16 题','作业第16题'],['电荷分享','动态门电荷分享']]){
   if(data.study&&label.includes('作业'))continue;
   $('suggestions').append(button(label,()=>runQuery(q)))
 }
 makeMenus();search();
 const openDiagram=()=>{if(location.hash==='#circuit')toolbox('circuit')};
 window.addEventListener('hashchange',openDiagram);openDiagram()
}
const libraryReady=init();
libraryReady.catch(e=>{$('state').textContent='载入失败';$('reader').textContent=e.message})
