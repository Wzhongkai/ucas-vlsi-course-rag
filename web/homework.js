'use strict';
function large(c,p,url,title){
 const view=modal(title,true),img=el('img',null,'figbig');
 img.src=url;img.alt=title;view.append(img)
}
const topics=['载流子与饱和电流','有效沟长','静态 CMOS 反相器','密勒效应','体偏置效应','扇入和扇出','门传播延时','尺寸与驱动强度','一阶 RC','静态反相器计算','NMOS 增益系数','串联管等效证明','漏区电容','反相器链','总线与 Elmore 延时','三种晶体管电路','主从寄存器','路径努力','计数器功耗','反馈与时钟偏差'];
async function renderBook(){
 const {parts}=await api('homework'),content=$('collection');content.replaceChildren();
 const grouped=new Map();
 for(const p of parts){if(!grouped.has(p.n))grouped.set(p.n,[]);grouped.get(p.n).push(p)}
 const index=$('toc');
 for(const [n,rows] of grouped){
   const section=el('section',null,'unit');section.id='q'+n;
   const mark=String(n).padStart(2,'0'),title=topics[n-1];
   const a=add(el('a'),el('span',mark),el('span',title));a.href='#q'+n;index.append(a);
   add(section,el('small','作业　/　'+mark),el('h2',title),el('p',rows[0].prompt,'stem'));
   showSolution(section,rows);
   content.append(section)
 }
 function focusSection(){const target=$(location.hash.slice(1));if(target?.classList.contains('unit'))target.scrollIntoView()}
 window.addEventListener('hashchange',focusSection);
 const observer=new IntersectionObserver(entries=>{for(const e of entries)if(e.isIntersecting){
   for(const l of index.children)l.classList.toggle('active',l.hash==='#'+e.target.id)
 }},{rootMargin:'-10% 0px -80% 0px'});
 for(const s of content.children)observer.observe(s);
 await Promise.all([document.fonts.ready,...Array.from(content.querySelectorAll('img'),im=>im.decode().catch(()=>{}))]);
 focusSection();
}
$('print').onclick=()=>window.print();
renderBook().catch(e=>{$('collection').textContent=e.message});
