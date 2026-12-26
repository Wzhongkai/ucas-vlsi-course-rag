'use strict';
function pictureEvidence(box,full,scan){
 const d=scan.diagram||{},panels=d.panels||[d],refs=d.references||[];
 const geometry=panels.map(p=>p.geometry).filter(Boolean);
 const related=d.related||[];
 if(!refs.length&&!geometry.length&&!related.length)return;
 const actions=el('div',null,'ocr-actions');
 if(geometry.length&&scan.width&&scan.height){
   const canvas=el('canvas',null,'ocr-picture');canvas.hidden=true;
   canvas.setAttribute('aria-label','图中插图范围、可见线段与几何交点');
   const toggle=button('标出线段与交点',async()=>{
     if(!canvas.hidden){
       canvas.hidden=true;full.hidden=false;toggle.textContent='标出线段与交点';return
     }
     if(!full.complete)await full.decode();
     canvas.width=scan.width;canvas.height=scan.height;
     const ctx=canvas.getContext('2d'),px=Math.max(1,canvas.width/920);
     ctx.drawImage(full,0,0,canvas.width,canvas.height);
     for(const ref of refs){
       const [x,y,r,b]=ref.bounds;
       ctx.strokeStyle='#038366';ctx.lineWidth=2*px;ctx.setLineDash([5*px,4*px]);
       ctx.strokeRect(x,y,r-x,b-y);
     }
     ctx.setLineDash([]);
     for(const g of geometry){
       ctx.strokeStyle='#0875cb99';ctx.lineWidth=2.4*px;
       for(const [a,b,c,e] of [...g.horizontal,...g.vertical]){
         ctx.beginPath();ctx.moveTo(a,b);ctx.lineTo(c,e);ctx.stroke()
       }
       for(const [x,y,k] of g.junctions){
         ctx.fillStyle=k==='cross'?'#e17c05':'#14895e';
         ctx.beginPath();ctx.arc(x,y,3.5*px,0,Math.PI*2);ctx.fill()
       }
       ctx.strokeStyle='#a02887';ctx.lineWidth=1.8*px;
       for(const [x,y] of g.rings||[]){
         ctx.beginPath();ctx.arc(x,y,7*px,0,Math.PI*2);ctx.stroke()
       }
       for(const gate of g.gates||[]){
         const [x,y,r,b]=gate.box;
         ctx.strokeRect(x,y,r-x,b-y);
         ctx.font='bold '+Math.round(12*px)+'px sans-serif';
         ctx.fillStyle='#762767';
         ctx.fillText(gate.id,x,Math.max(12*px,y-3*px))
       }
     }
     canvas.hidden=false;full.hidden=true;toggle.textContent='查看原图'
   });
   actions.append(toggle,el('span','蓝线为线段，绿点为 T 形或疑似实点，橙点为待确认的交叉。紫圈与紫框标出候选反相端和逻辑门。','small'));
   const view=el('div',null,'ocr-view');
   const zoom=button('放大核对',()=>{
     const enlarged=view.classList.toggle('enlarged');
     zoom.textContent=enlarged?'适应宽度':'放大核对';
     zoom.setAttribute('aria-pressed',String(enlarged))
   });
   zoom.setAttribute('aria-pressed','false');
   actions.insertBefore(zoom,toggle.nextSibling);
   box.append(actions,view);
   view.append(full,canvas)
 }
 if(!refs.length&&!related.length)return;
 box.append(el('h3',related.length?'相似插图 · 仅供核对':'图像匹配依据'));
 for(const ref of [...refs,...related]){
   const line=el('div',null,'ocr-ref');
   line.append(el('strong',[ref.number,ref.title].filter(Boolean).join('　')));
   const page=Number(ref.page),ch=Number(ref.chapter);
   const url=ref.source==='exercise'?'/solutions.pdf':(Number.isInteger(ch)&&ch>0&&ch<=99?'/pdf/'+ch:'');
   const title=(ref.heading||'作业配图')+' · PDF 第 '+page+' 页';
   if(url&&Number.isInteger(page)&&page>0&&!(data.study&&ref.source==='exercise')){
     const a=el('a',title+' ↗');a.href=url+'#page='+page;a.target='_blank';a.rel='noopener';
     line.append(a)
   }else line.append(el('span',title,'small'));
   if(ref.source==='book'){
     line.append(el('span',ref.different?'局部有差异 · 仅供定位':ref.reviewed?'已核对的结构标注':'图注与图形特征','small'));
     for(const alt of ref.also||[]){
       if(!Number.isInteger(alt.chapter)||!Number.isInteger(alt.page))continue;
       if(alt.page===ref.page&&alt.chapter===ref.chapter)continue;
       const a=el('a','同图也见 '+alt.heading+' · PDF 第 '+alt.page+' 页 ↗');
       a.href='/pdf/'+alt.chapter+'#page='+alt.page;a.target='_blank';a.rel='noopener';line.append(a)
     }
   }
   box.append(line)
 }
}

// 上传后只调用同源离线识别。识别完成前的键入、换图和撤销都不能被旧任务覆盖。
function practicePanel(root,q,refresh,showTools,filled){
 const wrap=el('div',null,'practice');
 const pick=el('input');pick.type='file';pick.accept='image/png,image/jpeg,image/webp';pick.hidden=true;
 const upload=$('add-image'),img=el('img'),caption=el('span',null,'small');
 const originalPlaceholder=q.placeholder;
 upload.onclick=()=>pick.click();
 img.alt='当前题图';
 let image='',visible=false,preparing=false,revision=0,scan=null,prefill='',userPrefix='',encoded='原图';
 const report=button('查看原图与识别记录',()=>{
   if(!image)return;
   const box=modal('原图与识别记录',true),full=el('img');
   full.src=img.src;full.alt='题目原图';full.className='ocr-picture';
   box.append(full);
   if(!scan)return;
   pictureEvidence(box,full,scan);
   box.append(el('h3','OCR 原文'),el('p',scan.raw||'未识别到文字','textblock'));
   if(scan.figure)box.append(el('h3','图中信息'),el('p',scan.figure,'textblock'));
   if(scan.diagram?.explanation)box.append(el('p',scan.diagram.explanation,'textblock'));
   if(scan.diagram?.expression)box.append(el('p','Out = '+scan.diagram.expression,'textblock'));
   if(scan.corrections?.length){
     box.append(el('h3','自动修正'));
     for(const item of scan.corrections)box.append(el('p',item.before+' → '+item.after+'　'+item.reason,'small'))
   }
   for(const msg of scan.review||[])box.append(el('p',msg,'qa-hint cloud'));
   box.append(el('p','这里显示首次识别记录。检索使用输入框中的最新内容。','small'))
 });
 const clear=button('移除题图',()=>remove(true));
 const guide=button('核对传输门',()=>{
   manual=true;sourceParams={};chooser.value='mux';populate();
   for(const n of grid.querySelectorAll('input')){n.placeholder=n.value;n.value=''}
   showTools();panel.open=true;grid.querySelector('input').focus()
 });
 const picture=add(el('div',null,'qa-photo'),img,caption,report,guide,clear);picture.hidden=true;
 const error=el('div',null,'qa-warn');error.setAttribute('role','status');
 $('attachments').append(pick,error,picture);
 function remove(refreshNow,restore=true,replacing=false){
   let reset=restore&&prefill&&q.value===prefill;
   if(!reset&&replacing&&prefill&&q.value){
     // 换图时不能把上一张的已修改参数带入新题。用户可取消以保留编辑。
     if(!confirm('当前题图的识别内容已修改。换图将替换这部分内容，继续吗？'))return false;
     reset=true
   }
   if(reset)q.value=userPrefix;
   scan=null;prefill='';userPrefix='';
   ++revision;image='';preparing=false;img.removeAttribute('src');picture.hidden=true;error.textContent='';pick.value='';
   q.placeholder=originalPlaceholder;
   if(reset)filled();
   if(refreshNow)refresh();
   return true
 }
 async function attach(file){
   if(!visible||!file)return;
   if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>15*1024*1024){
     error.textContent='请选一张 15 MiB 以内的 PNG、JPG 或 WebP。';pick.value='';return
   }
   if(!remove(false,true,true)){pick.value='';return}
   preparing=true;const turn=revision;
   error.textContent='正在本机处理题图…';refresh();
   try{
     const bitmap=await createImageBitmap(file);
     if(revision!==turn){bitmap.close();return}
     const scale=Math.min(1,2400/Math.max(bitmap.width,bitmap.height),Math.sqrt(4500000/(bitmap.width*bitmap.height)));
     const w=Math.max(1,Math.floor(bitmap.width*scale)),h=Math.max(1,Math.floor(bitmap.height*scale));
     const original=scale===1&&file.size<=3*1024*1024&&['image/png','image/jpeg'].includes(file.type);
     let src;
     try{
       if(original){
         src=await new Promise((resolve,reject)=>{
           const reader=new FileReader();reader.onload=()=>resolve(reader.result);
           reader.onerror=()=>reject(Error('无法读取原图'));reader.readAsDataURL(file)
         })
       }else{
         const canvas=el('canvas');canvas.width=w;canvas.height=h;
         const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);
         ctx.drawImage(bitmap,0,0,w,h);src=canvas.toDataURL('image/png');
         if(src.length>4000000)src=canvas.toDataURL('image/jpeg',.92)
       }
     }finally{bitmap.close()}
     if(revision!==turn)return;
     const payload=src.split(',')[1];
     if(payload.length>4194304)throw Error('图片过大，请裁剪电路或表格区域。');
     encoded=original?'原图':scale<1?'已缩放':'已转码';
     image=payload;img.src=src;picture.hidden=false;error.textContent='';
     caption.dataset.size=w+' × '+h+' · '+encoded;
     if(!q.value.trim()){
       q.placeholder='题图已添加，直接点“检索”即可。也可以输入补充条件。';
       if(items.length){items.length=0;manual=false;reset();updateList()}
     }
     refresh();
     error.textContent='正在本机识别题干和电路连线…';
     const read=await api('ocr',{images:[image]});
     if(revision!==turn)return;
     scan=read;
     const generated=read.editable?.trim();
     if(generated){
       userPrefix=q.value;
       prefill=[userPrefix.trimEnd(),generated].filter(Boolean).join('\n\n');
       q.value=prefill;filled();q.scrollTop=0;
       error.textContent=(read.review||[]).join('　')
     }else error.textContent='未读出题干。可手动输入，或让支持图片的模型读原图。'
   }catch(e){if(revision===turn)error.textContent=e.message||'无法读取截图，请重试。'}
   finally{if(revision===turn){preparing=false;refresh()}}
 }
 pick.onchange=()=>attach(pick.files[0]);
 root.addEventListener('paste',e=>{
   const file=Array.from(e.clipboardData?.files||[]).find(f=>f.type.startsWith('image/'));
   if(!file)return;
   e.preventDefault();
   if(visible)attach(file);
   else error.textContent='请安装本机 OCR 或配置可读图的服务。'
 });
 const panel=el('details',null,'qa-math'),summary=el('summary','代入参数复算'),chooser=el('select');
 chooser.setAttribute('aria-label','选择复算工具');
 for(const [id,spec] of Object.entries(data.tools))chooser.append(option(spec.title,id));
 const instructions=el('div','预填为示例，请按题干替换并核对单位。修改后需重新计算并附加。','small');
 const grid=el('div',null,'qa-grid'),form=el('form'),preview=el('div',null,'calc-result');
 const calc=el('button','计算');calc.type='submit';
 const kept=el('div',null,'qa-kept'),items=[];
 let candidate=null,seq=0,manual=false,sourceParams={};
 const keep=button('核对后附到本题',()=>{
   if(!candidate||items.length>=5)return;
   items.push(candidate);candidate=null;keep.disabled=true;
   updateList();refresh();panel.open=false
 },'solid');
 function updateList(){
   kept.replaceChildren();
   items.forEach((r,i)=>{
     const box=el('details'),head=el('summary','已附 '+(i+1)+'　'+r.title);
     add(box,head,add(el('div',null,'calc-result'),calculation(r)),button('移除此项',()=>{
       items.splice(i,1);updateList();refresh()
     }));kept.append(box)
   });
   keep.disabled=!candidate||items.length>=5;
   summary.textContent=items.length?'继续复算 · 已附 '+items.length+'/5 组':'代入参数复算';
 }
 function reset(){
   ++seq;candidate=null;keep.disabled=true;preview.textContent='';preview.hidden=true
 }
 function populate(){
   reset();grid.replaceChildren();
   const spec=data.tools[chooser.value];
   for(const f of spec.fields){
     const input=el('input');input.name=f.name;input.value=sourceParams[f.name]??f.default;input.autocomplete='off';
     input.required=f.name!=='rhs';
     if(typeof f.default==='number'){input.type='number';input.step='any'}
     grid.append(add(el('label',null,'qa-field'),el('span',f.label),input));
   }
 }
 chooser.onchange=()=>{manual=true;sourceParams={};populate()};
 form.oninput=()=>{manual=true;reset()};
 form.onsubmit=async e=>{
   e.preventDefault();
   manual=true;reset();const turn=seq;
   try{
     const r=await api('solve',{tool:chooser.value,params:Object.fromEntries(new FormData(form))});
     if(turn!==seq)return;
     candidate=r;preview.replaceChildren(calculation(r));preview.className='calc-result';preview.hidden=false;
     keep.disabled=items.length>=5
   }catch(e){if(turn===seq){preview.textContent=e.message;preview.hidden=false;preview.className='calc-result err'}}
 };
 add(form,grid,add(el('div',null,'actions'),calc,keep),preview);
 add(panel,summary,chooser,instructions,form);populate();
 add(wrap,panel,kept);
 return {
   wrap,attach,
   reading(){
     if(!image)return {};
     return {image_input:q.value===prefill?'prefilled':'edited',
             image_partial:scan?.diagram?.kind==='partial',image_converted:encoded!=='原图'}
   },
   calculations:()=>items.map(({tool,params})=>({tool,params})),
   image:()=>image,pending:()=>preparing,
   destination(route){
     if(!image)return;
     const target=route?.cloud?'提交时发送图片和文字给 '+(route.cli||route.config.model):'仅本机';
     caption.textContent=caption.dataset.size+' · '+target+(prefill?' · '+(q.value===prefill?'已填入，可编辑':'已编辑'):'')
     guide.hidden=!!scan&&scan.diagram?.kind!=='mux'&&scan.diagram?.kind!=='partial'
   },
   questionChanged(clearImage=false){
     if(clearImage&&(image||preparing))remove(false,false);
     if(items.length||manual||Object.keys(sourceParams).length){
       items.length=0;manual=false;sourceParams={};populate();updateList()
     }
   },
   visible(allowed){
     visible=allowed;pick.disabled=!allowed;upload.hidden=!allowed;
     if(!allowed&&(image||preparing))remove(true);
     if(allowed)error.textContent=''
   },
   suggest(ids,prefill){if(!manual&&ids?.length&&data.tools[ids[0]]){chooser.value=ids[0];sourceParams=prefill||{};populate()}}
 }
}

// 从原式构建门电路和互补开关网络。此模块不调用模型或网络，可用 Node 单独验证。
const Circuit = (()=>{
 const modes={static:'静态 CMOS',logic:'门级逻辑',domino:'多米诺',tg:'传输门'};
 const prec={'+':1,'^':2,'&':3,'!':4};
 const sym={'+':' + ','^':' ⊕ ','&':'·'};
 const dual=op=>op==='&'?'+':'&';
 const node=(op,...xs)=>({op,xs});
 const atom=n=>typeof n==='string';
 const constant=n=>n==='0'||n==='1';
 const unique=xs=>[...new Set(xs)];
 const leaves=n=>atom(n)?[n]:n.xs.flatMap(leaves);
 const join=(op,xs)=>xs.length===1?xs[0]:node(op,...xs);
 const fail=m=>{throw new Error(m)};
 function notation(s){
   return s.normalize('NFD').replace(/([A-Za-z])[\u0305\u0304]/g,"!$1").normalize('NFKC').replace(/\\(?:left|right)\s*/g,'').replace(/\\[,;! ]/g,'')
     .replace(/\\(?:overline|bar)\s*(?=\{)/g,'!').replace(/\\(?:overline|bar)\s+([a-zA-Z])/g,'!$1')
     .replace(/\\(?:cdot|times|land|wedge)\b/g,'&')
     .replace(/\\(?:lor|vee)\b/g,'+').replace(/\\(?:neg|lnot)\b/g,'!').replace(/\\oplus\b/g,'^')
     .replace(/\\(?:\(|\)|\[|\])|\$/g,'').replace(/([A-Za-z])[\u0305\u0304]/g,"$1'")
     .replace(/\bAND\b/gi,'&').replace(/\bOR\b/gi,'+').replace(/\bNOT\b/gi,'!').replace(/\bXOR\b/gi,'^')
     .replace(/\\odot\b|\bXNOR\b/gi,'⊙')
     .replace(/[~¬！]/g,'!').replace(/&&|[.*·×∧⋅•]/g,'&').replace(/\|\||[|∨]/g,'+')
     .replace(/⊕/g,'^').replace(/[’‘′]/g,"'").replace(/[{[]/g,'(').replace(/[}\]]/g,')').trim()
 }
 function format(n,outer=0){
   if(atom(n))return n.replace("'","′");
   const p=prec[n.op];
   const s=n.op==='!'?'¬'+format(n.xs[0],p):n.xs.map(x=>format(x,p)).join(sym[n.op]);
   return p<outer?'('+s+')':s
 }
 function latex(n,outer=0){
   if(atom(n))return n.endsWith("'")?'\\overline{'+n.slice(0,-1)+'}':n;
   if(n.op==='!')return '\\overline{'+latex(n.xs[0])+'}';
   const level=prec[n.op],op={'&':'\\cdot ','+':'+','^':'\\oplus '}[n.op];
   const expr=n.xs.map(x=>latex(x,level)).join(op);
   return level<outer?'('+expr+')':expr
 }
 function parse(input){
   let s=notation(input).toUpperCase().replace(/\s+/g,'');
   if(!s||s.length>180)fail('请输入一条不超过 180 个符号的布尔表达式。');
   const match=s.match(/^(OUT|[A-Z])(?:\(([A-Z](?:,[A-Z])*)\))?=/);
   if(match)s=s.slice(match[0].length);
   if(s.includes('='))fail('每次画一个输出，等号左边可写 F、Y、Out 或 F(A,B,C)。');
   if(/[2-9]|[A-Z][01]|[01][A-Z01]/.test(s))fail('输入用单个字母表示。0、1 作为常量时请写明运算符。');
   let pos=0;
   function take(t){
     if(s[pos]!==t)return false;
     pos++;return true
   }
   function primary(){
     if(take('!'))return node('!',primary());
     let n;
     if(take('(')){
       n=or();
       if(!take(')'))fail('请检查括号是否成对，或补上缺少的运算符。')
     }else if(/[A-Z01]/.test(s[pos]||''))n=s[pos++];
     else fail('第 '+(pos+1)+' 个符号处缺少输入或括号，请用 A、B 等字母表示变量。');
     while(take("'"))n=node('!',n);
     return n
   }
   function and(){
     let n=primary();
     while(take('&')||/[A-Z!(]/.test(s[pos]||''))n=node('&',n,primary());
     return n
   }
   function xor(){
     let n=and();
     while(s[pos]==='^'||s[pos]==='⊙'){
       const invert=s[pos++]==='⊙';
       n=node('^',n,and());
       if(invert)n=node('!',n)
     }
     return n
   }
   function or(){
     let n=xor();
     while(take('+'))n=node('+',n,xor());
     return n
   }
   const tree=or();
   if(pos!==s.length)fail('第 '+(pos+1)+' 个符号无法解析，请检查括号和运算符。');
   const mentioned=unique(leaves(tree).filter(x=>!constant(x))).sort();
   const vars=match?.[2]?.split(',')||mentioned;
   if(unique(vars).length!==vars.length)fail('函数的参数表中有重复的输入。');
   if(vars.length>8)fail('一次最多支持 8 个不同的输入，请拆成几个子式。');
   if(leaves(tree).length>40)fail('原式超过 40 项输入，请分段画图。');
   if(mentioned.some(v=>!vars.includes(v)))fail('等号右侧有未在函数参数中列出的变量。');
   const name=match?.[1]||['F','Y','Z','OUT'].find(v=>!vars.includes(v));
   if(vars.includes(name))fail('输入和输出重名，请换一个输出名。这里只画组合逻辑。');
   return {tree,vars,name,formula:name+' = '+format(tree)}
 }
 // 只提取一个完整的式子，避免把单位、参数列表和多小问题干截断成逻辑表达式。
 function detect(q){
   const mode=/传输门|transmission\s*gate|\bTG\b/i.test(q)?'tg':/多米诺|domino|骨牌/i.test(q)?'domino':/互补|静态|CMOS|晶体管/i.test(q)?'static':/门级|逻辑门|门电路|与非门|或非门/i.test(q)?'logic':'static';
   const intent=/画|绘|电路图|门级|逻辑函数|布尔|实现|多米诺|domino/i.test(q);
   const seq=notation(q).replace(/\bCLK\s*=\s*[01]/gi,'时钟').replace(/\(\s*(?=即|注意|其中|最外|假设|已知|要求|提示|仅|只提供|输入为)/g,'。')
     .replace(/[,，。:：\s]\s*\(\s*[1-9]\s*\)\s*(?=[\u3400-\u9fff])/g,'。')
     .replace(/(?:静态|动态|互补)?\s*(?:CMOS|NMOS|PMOS|DOMINO)(?=\s|[\u3400-\u9fff]|$)/gi,' 电路 ')
     .replace(/([A-Za-z)'])\s*(异或|同或|与|或)\s*(?=[A-Za-z(!])/g,(_,v,op)=>v+({'与':'&','或':'+','异或':'^','同或':'⊙'})[op])
     .replace(/([+&^(=!])\s*非\s*(?=[A-Za-z(])/g,'$1!').replace(/([+&^(=!])\s*\n\s*/g,'$1');
   const parts=seq.split(/[\u3400-\u9fff。；;:、？?\n]+/).map(x=>x.trim().replace(/^,+|,+$/g,'').trim()).filter(Boolean);
   const lhs=/^(?:out|[a-z])\s*(?:\(\s*[a-z](?:\s*,\s*[a-z])*\s*\))?\s*=/i;
   const candidates=parts.filter(p=>lhs.test(p));
   const canon=x=>x.replace(/[\s*·&]/g,'').toUpperCase();
   const uniqueCands=[...new Map(candidates.map(p=>[canon(p),p])).values()];
   const otherEq=parts.filter(p=>!lhs.test(p)&&p.includes('='));
   if(uniqueCands.length>1||otherEq.length>0||uniqueCands.some(p=>p.indexOf('=')!==p.lastIndexOf('=')))return null;
   if(!uniqueCands.length&&(seq.match(/=/g)||[]).length>1)return null;
   const explicit=uniqueCands.length===1;
   const s=explicit?uniqueCands[0]:parts.length===1?parts[0]:'';
   if(!s||s.length>380||!/[a-z]/i.test(s)||/(?:^|[^A-Z])(?:PUN|PDN|VTC|VDD|GND|CLK|SRAM|DRAM|NAND|NOR|CMOS|NMOS|PMOS|MUX|MOSFET|VSS)(?:$|[^A-Z])/i.test(s))return null;
   if(!explicit){
     if(!intent&&parts[0]!==seq)return null;
     if(!/^[A-Z01\s()&!+'^⊙]+$/i.test(s))return null;
     if(!/[()&!+'^⊙]/.test(s)&&!/^A[B-D][A-D]{0,2}$/i.test(s)&&!(intent&&/^[A-Z]$/i.test(s)))return null;
     if(/[A-Z][01]|[01][A-Z]/i.test(s))return null
   }
   if(explicit&&parts.some(other=>other!==s&&/^[+&^⊙]/.test(other)))return null;
   if(!intent&&(/[2-9]|[0-9]&[0-9]|[A-Z]\d/i.test(s)||/^[A-Z]\s*=\s*[a-z]{5,}$/i.test(s)))return null;
   if(!intent&&/^[VIPRCE]\s*=\s*[A-Z0-1]+$/i.test(s))return null;
   try{
     const plan=build(s);
     const use=mode==='tg'&&!plan.reduced.tg?'static':mode;
     const both=/静态|互补/i.test(q)&&/多米诺|domino|骨牌/i.test(q)&&!/不要|无需|不用|禁止/.test(q);
     const requested=both?(q.search(/静态|互补/)<q.search(/多米诺|domino|骨牌/i)?['static','domino']:['domino','static']):[use];
     return {plan,mode:requested[0],requested,s}
   }
   catch(e){return intent||explicit?{error:e.message,s}:null}
 }
 function evaluate(n,v){
   if(atom(n))return constant(n)?Number(n):v[n];
   const [a,b]=n.xs;
   if(n.op==='!')return 1-evaluate(a,v);
   if(n.op==='^')return evaluate(a,v)^evaluate(b,v);
   if(n.op==='&')return evaluate(a,v)&evaluate(b,v);
   return evaluate(a,v)|evaluate(b,v)
 }
 // 德摩根展开。限制展开后的规模，避免长异或链导致指数级绘图。
 function expand(tree,invert){
   let budget=128;
   function visit(n,neg){
     if(atom(n)){
       if(--budget<0)fail('异或展开后支路太多，请拆成几个子式。');
       return constant(n)?String(Number(n)^Number(neg)):n+(neg?"'":'')
     }
     const [a,b]=n.xs;
     if(n.op==='!')return visit(a,!neg);
     if(n.op==='^')return node('+',node('&',visit(a,false),visit(b,!neg)),node('&',visit(a,true),visit(b,neg)));
     return node(neg?dual(n.op):n.op,visit(a,neg),visit(b,neg))
   }
   return visit(tree,invert)
 }
 // 合并同一层的串并联，折叠常量、重复项、互补项和吸收项，再提取公共因子。
 function simplify(n,factor){
   if(atom(n))return n;
   const op=n.op,other=dual(op),zero=op==='&'?'0':'1',one=op==='&'?'1':'0';
   const flat=n.xs.map(x=>simplify(x,factor)).flatMap(x=>x.op===op?x.xs:[x]);
   if(flat.includes(zero))return zero;
   const terms=new Map(flat.filter(x=>x!==one).map(x=>[format(x),x]));
   for(const x of terms.values())if(atom(x)&&terms.has(x+"′"))return zero;
   const xs=[...terms.values()].filter(x=>x.op!==other||!x.xs.some(z=>terms.has(format(z))));
   if(!xs.length)return one;
   if(!factor||xs.length<2)return join(op,xs);
   // X + X′Y = X + Y 及其对偶，每步都减少至少一个字面量。
   for(const a of xs.filter(atom)){
     const opposite=a.endsWith("'")?a[0]:a+"'";
     const target=xs.find(x=>x.op===other&&x.xs.includes(opposite));
     if(target)return simplify(join(op,xs.map(x=>x===target?join(other,x.xs.filter(y=>y!==opposite)):x)),true)
   }
   const groups=new Map();
   for(const term of xs)if(term.op===other)for(const child of term.xs){
     const key=format(child);
     if(!groups.has(key))groups.set(key,{child,items:[]});
     groups.get(key).items.push(term)
   }
   let best=null,saving=0;
   for(const g of groups.values()){
     const gain=(g.items.length-1)*leaves(g.child).length;
     if(gain>saving){saving=gain;best=g}
   }
   if(!best)return join(op,xs);
   const rest=best.items.map(t=>join(other,t.xs.filter(x=>format(x)!==format(best.child))));
   const combined=node(other,best.child,join(op,rest));
   return simplify(join(op,[combined,...xs.filter(x=>!best.items.includes(x))]),factor)
 }

 function topology(n,p){
   if(atom(n))return format(n);
   const series=p?n.op==='+':n.op==='&';
   const names=n.xs.map(x=>atom(x)?format(x):'('+topology(x,p)+')');
   return names.join(series?' 串 ':' 并 ')
 }
 function synth(plan,forms,mode){
   const dyn=mode==='domino';
   const {name,vars}=plan;
   if(constant(forms[0])||(!dyn&&atom(forms[0])&&forms[0].length===1)){
     return {mode,wire:forms[0],count:0,invs:[],stages:0}
   }
   const choices=forms.map((d,pol)=>{
     const invs=unique(leaves(d).filter(x=>x.endsWith("'")).map(x=>x[0])).sort();
     // pol=1 时 D=¬F。静态输出为 ¬D，多米诺需先加恢复反相器。
     const stages=dyn?1+pol:1-pol;
     const core=leaves(d).length*(dyn?1:2)+(dyn?2:0);
     return {mode,d,invs,stages,core,count:core+2*(invs.length+stages)}
   });
   const design=choices.sort((a,b)=>a.count-b.count||a.invs.length-b.invs.length||a.stages-b.stages)[0];
   const {d,stages}=design;
   const tap=stages?['X','W','T','Z','INT'].find(k=>!vars.includes(k)&&name!==k):name;
   // 同一棵带端点的串并联树供排版和开关连通性检查使用。
   let id=0;
   const devices=[];
   function fet(type,gate,top,bottom){
     const t={type,gate,top,bottom,id:devices.length};
     devices.push(t);return t
   }
   function network(n,p,top,bottom){
     if(atom(n))return fet(p?'p':'n',n,top,bottom);
     const series=p?n.op==='+':n.op==='&';
     const pins=series?[top,...n.xs.slice(1).map(()=>++id),bottom]:null;
     const children=n.xs.map((x,i)=>network(x,p,series?pins[i]:top,series?pins[i+1]:bottom));
     return {series,children,top,bottom}
   }
   const upper=dyn?fet('p','CLK','VDD',tap):network(d,true,'VDD',tap);
   const lower=dyn?{series:true,children:[network(d,false,tap,'foot'),fet('n','CLK','foot','GND')]}:network(d,false,tap,'GND');
   return {...design,tap,upper,lower,devices,pdn:topology(d,false),pun:dyn?'':topology(d,true)}
 }
 function tgValue(k,v){return constant(k)?Number(k):v[k[0]]^Number(k.length>1)}
 function transmission(plan){
   if(plan.vars.length<2||plan.vars.length>3)return null;
   // Shannon 展开。两支均为单个信号或常量时可用一对传输门。
   for(const sel of plan.vars){
     const rest=plan.vars.filter(v=>v!==sel),signals=['0','1',...rest,...rest.map(v=>v+"'")];
     const data=[0,1].map(bit=>signals.find(k=>{
       for(let i=0;i<2**rest.length;i++){
         const v=Object.fromEntries(rest.map((x,j)=>[x,(i>>j)&1]));v[sel]=bit;
         if(evaluate(plan.tree,v)!==tgValue(k,v))return false
       }
       return true
     }));
     if(data.some(k=>!k)||data[0]===data[1])continue;
     const invs=unique([sel,...data.filter(k=>k.endsWith("'")).map(k=>k[0])]);
     return {mode:'tg',sel,data,invs,stages:0,count:4+2*invs.length}
   }
   return null
 }
 // 两排 MOS 各有一张无向多重图，同时沿同名栅前进，边按器件号去重。
 function commonEuler(c){
   if(!c?.devices||c.mode!=='static'||c.devices.length>16)return null;
   const graph=type=>{
     const edges=c.devices.filter(t=>t.type===type),adj=new Map();
     for(const [i,t] of edges.entries())for(const [a,b] of [[t.top,t.bottom],[t.bottom,t.top]]){
       if(!adj.has(a))adj.set(a,[]);
       adj.get(a).push({mask:1<<i,gate:t.gate,to:b})
     }
     const odd=[...adj.keys()].filter(x=>adj.get(x).length%2);
     return {adj,starts:odd.length>2?[]:odd.length?odd:[...adj.keys()],all:(1<<edges.length)-1}
   };
   const p=graph('p'),n=graph('n'),seen=new Set();
   function walk(a,b,i,j){
     if(!i&&!j)return {p:[a],n:[b],gates:[]};
     const id=[a,b,i,j].join('|');
     if(seen.has(id)||seen.size>=30000)return null;
     seen.add(id);
     for(const e of p.adj.get(a))if(i&e.mask)for(const f of n.adj.get(b))if((j&f.mask)&&e.gate===f.gate){
       const tail=walk(e.to,f.to,i^e.mask,j^f.mask);
       if(tail)return {p:[a,...tail.p],n:[b,...tail.n],gates:[format(e.gate),...tail.gates]}
     }
     return null
   }
   for(const a of p.starts)for(const b of n.starts){
     const path=walk(a,b,p.all,n.all);
     if(!path)continue;
     const show=(pins,letter)=>pins.map((z,k)=>(typeof z==='number'?letter+z:z)+(k<path.gates.length?' —'+path.gates[k]+'— ':'')).join('');
     return ['主门公共欧拉路径的栅序为 '+path.gates.join(' → ')+'。','PUN　'+show(path.p,'P'),'PDN　'+show(path.n,'N')]
   }
   return ['当前主门拓扑未找到公共欧拉路径，可尝试交换串联次序或安排扩散断点。']
 }
 function simulate(c,v,clk=1){
   if(c.mode==='tg')return {on:[],out:tgValue(c.data[v[c.sel]],v)};
   if(c.wire)return {out:evaluate(c.wire,v),on:[]};
   const signals={...v,CLK:clk},on=[],adj=new Map();
   for(const letter of c.invs)signals[letter+"'"]=1-v[letter];
   for(const t of c.devices){
     if(signals[t.gate]!==Number(t.type==='n'))continue;
     on.push(t.id);
     for(const [a,b] of [[t.top,t.bottom],[t.bottom,t.top]]){
       if(!adj.has(a))adj.set(a,[]);
       adj.get(a).push(b)
     }
   }
   const reachable=new Set([c.tap]);
   for(const pin of reachable)for(const next of adj.get(pin)||[])reachable.add(next);
   const high=reachable.has('VDD'),low=reachable.has('GND');
   if(c.mode==='static'?high===low:clk?high:(!high||low))fail('开关网络的供电路径校验失败，已停止出图。');
   const x=Number(!low); // 求值期没有放电通路时，动态节点保持预充电的 1。
   return {x,out:x^(c.stages%2),on,low,high}
 }
 function build(s){
   const plan=parse(s);
   const expanded=[expand(plan.tree,false),expand(plan.tree,true)];
   function make(factor){
     const forms=expanded.map(x=>simplify(x,factor));
     if(leaves(forms[0]).length>64)fail('展开后超过 64 个开关支路，请拆成几个子式。');
     return {static:synth(plan,forms,'static'),domino:synth(plan,forms,'domino')}
   }
   const reduced=make(true),plain=make(false);
   const tg=transmission(plan);
   if(tg)reduced.tg=plain.tg=tg;
   const rows=[];
   for(let i=0;i<2**plan.vars.length;i++){
     const v=Object.fromEntries(plan.vars.map((k,j)=>[k,(i>>(plan.vars.length-1-j))&1]));
     const out=evaluate(plan.tree,v);
     for(const design of [reduced,plain]){
       for(const model of Object.values(design)){
         if(model.mode==='domino'&&!model.wire)simulate(model,v,0);
         if(simulate(model,v).out!==out)fail('原式和电路的真值表不一致，已停止出图。')
       }
     }
     rows.push({v,out})
   }
   return {...plan,reduced,plain,rows}
 }
 function notes(plan,c){
   const f=plan.name,d=plan.vars.includes('D')||f==='D'?'Dₙ':'D';
   if(!c)return ['按原式从左往右读图。同名字母接同一输入，端口小圆圈表示反相。'];
   if(c.mode==='tg')return ['以 '+c.sel+' 为选择信号，'+plan.formula,
     '上路输入 '+format(c.data[0])+'，NMOS 栅接 '+c.sel+'′，PMOS 栅接 '+c.sel+'，当 '+c.sel+'=0 时导通。',
     '下路输入 '+format(c.data[1])+'，NMOS 栅接 '+c.sel+'，PMOS 栅接 '+c.sel+'′，当 '+c.sel+'=1 时导通。',
     '两路输出并接 '+f+'。两个传输门共 4 管，加上 '+c.invs.join('、')+' 的反相器，共 '+c.count+' 管。同名端口相连。'];
   if(c.wire)return [f+' 直接接 '+({'0':'GND','1':'VDD'}[c.wire]||c.wire)+'，无需额外晶体管。'];
   const dyn=c.mode==='domino';
   const info=['下拉条件 '+d+' = '+format(c.d),'NMOS 下拉网络按 '+c.pdn+' 连接。'];
   if(!dyn)info.push('PMOS 上拉网络按 '+c.pun+' 连接，栅极低电平导通。');
   else info.push('VDD 经栅接 CLK 的 PMOS 预充管接动态节点 '+c.tap+'，该节点经下拉网络和栅接 CLK 的 NMOS 脚管到 GND，另接输出反相器。','CLK = 0 时 '+c.tap+' 预充为 1。CLK = 1 时尾管导通，'+d+' = 1 才放电。求值时各下拉栅信号须稳定或只从 0 变 1。');
   let polarity=c.tap+' = ¬'+d;
   if(c.stages)polarity+='，'+(c.stages===2?'先经恢复反相器得到 '+d+'，再反相得到 ':dyn?'经恢复反相器得到 ':'再反相得到 ')+f+' = '+(c.stages===2?'¬':'')+d;
   info.push((dyn?'求值结束后 ':'')+polarity+'。');
   if(!dyn&&c.stages&&!c.invs.length)info.push('仅给原相输入时，单级互补门的下拉导通使输出为低。该函数正单调，需在主门后补一级反相。');
   const bill=dyn?[c.core+' 管（含预充管和尾管）']:['PMOS '+c.core/2+' 管','NMOS '+c.core/2+' 管'];
   if(c.invs.length)bill.push('输入反相 '+2*c.invs.length+' 管');
   if(c.stages)bill.push('输出反相 '+2*c.stages+' 管');
   info.push(bill.join(' + ')+'，共 '+c.count+' 管。');
   if(c.invs.length)info.push('带 ′ 的输入由下方反相器提供，同名端口相连。');
   if(dyn)info.push('每次切换输入都从预充重新求值。');
   if(!dyn&&c.devices.length<=16){
     const path=commonEuler(c);
     if(path)info.push(...path)
   }
   if(dyn&&c.stages===2)info.push('最后一级是反相输出，不能直接级联到要求单调上升的下一级多米诺门。');
   return info
 }
 function forModel(q,match){
   if(!match?.plan)return q;
   const {plan,mode}=match;
   const c=plan.reduced[mode];
   const detail=notes(plan,c).join(' ');
   const text=q+'\n【本机电路图】'+modes[mode]+'，'+plan.formula+'。'+detail+' 已按原式核对 '+plan.rows.length+' 组输入。请按题意说明画法和输出极性，遵守题设限制。界面已有图，无需用字符画图。';
   return text.length>4000?q:text
 }
 function forSearch(q,match){
   if(!match?.plan)return q;
   const keyword={static:'互补 CMOS 逻辑门 上拉网络 下拉网络',logic:'组合逻辑 门电路 布尔函数',domino:'动态逻辑 多米诺 预充电 求值',tg:'互补传输门 异或 多路选择'};
   const text=q+' '+keyword[match.mode];
   return text.length>4000?q:text
 }

 // 用同一组 SVG 图元生成网页预览和可独立打开的矢量图。
 function svg(plan,mode='static',plain=false,row=null,clk=1){
   const c=(plain?plan.plain:plan.reduced)[mode];
   const state=c&&row?simulate(c,row.v,clk):null;
   const ink='#233b37',green='#007b58',muted='#92a49e',blue='#28588b';
   const parts=[];
   const escape=x=>String(x).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
   function path(d,color=ink,width=2.1,fill='none'){
     parts.push('<path d="'+d+'" fill="'+fill+'" stroke="'+color+'" stroke-width="'+width+'"/>')
   }
   function line(x,y,u,v,color=ink,width=2.1){path('M'+x+' '+y+'L'+u+' '+v,color,width)}
   function dot(x,y,r=3.5,color=ink,fill=color){
     parts.push('<circle cx="'+x+'" cy="'+y+'" r="'+r+'" stroke="'+color+'" stroke-width="2" fill="'+fill+'"/>')
   }
   function label(x,y,text,anchor='middle',size=17,color=ink){
     parts.push('<text x="'+x+'" y="'+(y+size*.34)+'" fill="'+color+'" font-size="'+size+'" text-anchor="'+anchor+'">'+escape(text)+'</text>')
   }
   function inverter(x,y){
     path('M'+x+' '+(y-15)+'l30 15 -30 15Z',ink,2.2,'white');dot(x+35,y,5,ink,'white')
   }
   function port(x,y,text){
     dot(x,y,3.6,green,'white');label(x+12,y,text,'start',18,green)
   }
   function measure(t){
     if(t.type)return {...t,w:86,h:54};
     const children=t.children.map(measure);
     const sum=k=>children.reduce((a,x)=>a+x[k],0),max=k=>Math.max(...children.map(x=>x[k]));
     return {...t,children,w:t.series?max('w'):sum('w'),h:t.series?sum('h'):max('h')+22}
   }
   function draw(t,x,y){
     if(t.type){
       const mid=y+t.h/2,p=t.type==='p',on=state?.on.includes(t.id);
       const color=state?on?green:muted:ink;
       parts.push('<g><title>'+escape((p?'PMOS ':'NMOS ')+format(t.gate)+(state?(on?' 导通':' 截止'):''))+'</title>');
       path('M'+x+' '+y+'v16h-12M'+x+' '+(y+t.h)+'v-16h-12',color,on?3:2.1);
       line(x-12,mid-15,x-12,mid+15,color,on?4:3);
       line(x-19,mid-13,x-19,mid+13,color);
       line(x-39,mid,x-(p?29:19),mid,color);
       if(p)dot(x-24,mid,4.6,color,'white');
       label(x-44,mid,format(t.gate),'end',t.gate==='CLK'?14:17,blue);
       parts.push('</g>');return
     }
     if(t.series){
       for(const child of t.children){draw(child,x,y);y+=child.h}
       return
     }
     let start=x-t.w/2;
     const pins=t.children.map(ch=>{const pin=start+ch.w/2;start+=ch.w;return pin});
     const a=y+11,b=y+t.h-11;
     line(x,y,x,a);line(x,b,x,y+t.h);
     for(const edge of [a,b]){
       line(pins[0],edge,pins.at(-1),edge);
       for(const pin of unique([x,...pins.slice(1,-1)]))dot(pin,edge,2.4)
     }
     t.children.forEach((child,i)=>{
       const dx=pins[i],dy=y+(t.h-child.h)/2;
       if(dy>a){line(dx,a,dx,dy);line(dx,dy+child.h,dx,b)}
       draw(child,dx,dy)
     })
   }
   function mos(){
     if(c.wire){
       label(64,40,{'0':'GND','1':'VDD'}[c.wire]||c.wire,'end');
       line(74,40,210,40);port(210,40,plan.name);return [285,80]
     }
     const upper=measure(c.upper),lower=measure(c.lower);
     const span=Math.max(upper.w,lower.w),invWidth=138;
     const width=Math.max(286,span+132+60*c.stages,Math.min(3,c.invs.length)*invWidth+16);
     const x=(width-60*c.stages-132)/2+44,base=43;
     const y=base+upper.h+24,end=y+24+lower.h;
     label(x,15,'VDD','middle',15,green);line(x-23,32,x+23,32,ink,3);line(x,32,x,base);
     draw(upper,x,base);line(x,y-24,x,y+24);draw(lower,x,y+24);
     line(x,end,x,end+9);
     for(let i=0;i<3;i++)line(x-16+i*6,end+9+5*i,x+16-i*6,end+9+5*i);
     label(x,end+37,'GND','middle',14,green);
     dot(x,y,3);
     let at=x;
     if(c.stages){
       const next=x+span/2+13;
       line(x,y,next,y);label(x+16,y-13,c.tap,'start',15,blue);
       at=next;
       for(let i=0;i<c.stages;i++){
         inverter(at,y);line(at+40,y,at+60,y);at+=60
       }
     }else{at=x+span/2+28;line(x,y,at,y)}
     port(at,y,plan.name);
     let height=end+57;
     if(c.invs.length){
       line(18,height,width-18,height,'#d8e2dc',1.3);
       const cols=Math.min(3,c.invs.length);
       c.invs.forEach((key,i)=>{
         const left=(width-cols*invWidth)/2+i%cols*invWidth,top=height+29+Math.floor(i/cols)*45;
         label(left+24,top,key,'end',16,blue);line(left+30,top,left+50,top);
         inverter(left+50,top);line(left+90,top,left+107,top);label(left+113,top,key+'′','start',16,blue)
       });
       height+=Math.ceil(c.invs.length/cols)*45+13
     }
     return [width,height]
   }
   function drawTG(){
     const {sel,data,invs}=c;
     for(const [i,y] of [100,302].entries()){
       const color=row?row.v[sel]===i?green:muted:ink;
       label(65,y,{'0':'GND','1':'VDD'}[data[i]]||format(data[i]),'end',18,blue);
       line(74,y,127,y,color);line(127,y-32,127,y+32,color);dot(127,y,2.4,color);
       line(267,y-32,267,y+32,color);dot(267,y,2.4,color);
       path('M127 '+(y-32)+'h40v-13h60v13h40',color,2.7);
       path('M127 '+(y+32)+'h40v13h60v-13h40',color,2.7);
       line(168,y-52,226,y-52,color);line(197,y-52,197,y-71,color);
       line(168,y+52,226,y+52,color);dot(197,y+57,4.6,color,'white');line(197,y+62,197,y+71,color);
       label(197,y-83,sel+(i?'':'′'),'middle',17,blue);
       label(197,y+83,sel+(i?'′':''),'middle',17,blue);
       label(238,y-52,'N','start',13,color);label(238,y+52,'P','start',13,color);
       line(267,y,333,y,color);line(333,y,333,201,color)
     }
     dot(333,201,3);line(333,201,376,201);port(376,201,plan.name);
     line(18,400,422,400,'#d8e2dc',1.3);
     invs.forEach((k,i)=>{
       const x=220-invs.length*80+i*160;
       label(x+32,431,k,'end',16,blue);line(x+38,431,x+57,431);
       inverter(x+57,431);line(x+97,431,x+117,431);label(x+123,431,k+'′','start',16,blue)
     });
     return [440,468]
   }
   function logic(){
     const signal=v=>!row?ink:v?green:muted;
     // 只平衡连续相同的运算，保留不同运算符及反相器的层级。
     function layout(n){
       if(atom(n))return {key:n,h:50,w:0};
       const collect=x=>x.op===n.op&&n.op!=='!'?x.xs.flatMap(collect):[x];
       const children=n.xs.flatMap(collect).map(layout);
       function group(xs){
         if(xs.length===1)return xs[0];
         const i=Math.floor(xs.length/2),a=group(xs.slice(0,i)),b=group(xs.slice(i));
         return {op:n.op,a,b,w:Math.max(a.w,b.w)+96,h:a.h+b.h}
       }
       if(n.op!=='!')return group(children);
       const a=children[0];
       // 与非、或非、同或直接画成带输出栅泡的门。
       if(a.b&&!a.invert)return {...a,invert:true};
       return {op:n.op,a,w:a.w+70,h:a.h}
     }
     function emit(t,end,top){
       const mid=top+t.h/2;
       if(t.key){
         const v=row?evaluate(t.key,row.v):0;
         label(30,mid,t.key,'end',17,blue);line(39,mid,end,mid,signal(v));return v
       }
       if(t.op==='!'){
         const v=emit(t.a,end-70,top);
         line(end-70,mid,end-55,mid,signal(v));inverter(end-55,mid);line(end-15,mid,end,mid,signal(1-v));return 1-v
       }
       const left=end-64,right=end-14,isAnd=t.op==='&';
       const values=[];
       let y=top;
       for(const [child,off] of [[t.a,-10],[t.b,10]]){
         const value=emit(child,end-96,y);
         values.push(value);
         const pin=y+child.h/2;
         path('M'+(end-96)+' '+pin+'H'+(left-19)+'V'+(mid+off)+'H'+(left+(isAnd?0:7)),signal(value));
         y+=child.h
       }
       if(isAnd)path('M'+left+' '+(mid-20)+'h30a20 20 0 0 1 0 40h-30Z',ink,2.2,'white');
       else{
         path('M'+left+' '+(mid-20)+'q35 0 50 20q-15 20 -50 20q16 -20 0 -40Z',ink,2.2,'white');
         if(t.op==='^')path('M'+(left-6)+' '+(mid-20)+'q16 20 0 40')
       }
       const [a,b]=values;
       const v=(isAnd?a&b:t.op==='^'?a^b:a|b)^(t.invert?1:0);
       if(t.invert)dot(right+5,mid,5,ink,'white');
       line(right+(t.invert?10:0),mid,end,mid,signal(v));return v
     }
     const tree=layout(plan.tree),end=Math.max(tree.w+61,148);
     const out=emit(tree,end,14);
     if(row&&out!==row.out)fail('门级图和真值表不一致。');
     line(end,14+tree.h/2,end+15,14+tree.h/2,signal(out));
     port(end+15,14+tree.h/2,plan.name);
     return [end+91,tree.h+28]
   }
   const [w,h]=c?.mode==='tg'?drawTG():c?mos():logic();
   const width=Math.max(w,320);
   const title=modes[mode]+' · '+plan.formula;
   const footer=c?modes[mode]+'   /   '+c.count+' T':modes[mode];
   return '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="'+escape(title)+'" viewBox="0 0 '+width+' '+(h+36)+'" width="'+width+'" height="'+(h+36)+'" font-family="Segoe UI, Microsoft YaHei, sans-serif" font-weight="600" stroke-linecap="round" stroke-linejoin="round"><title>'+escape(title)+'</title><rect width="100%" height="100%" fill="#fff"/><g transform="translate('+((width-w)/2)+' 0)">'+parts.join('')+'</g><text x="'+width/2+'" y="'+(h+19)+'" font-size="14" text-anchor="middle" fill="#587069">'+footer+'</text></svg>'
 }
 return {modes,parse,format,latex,build,detect,forSearch,forModel,simulate,notes,svg,commonEuler}
})();
