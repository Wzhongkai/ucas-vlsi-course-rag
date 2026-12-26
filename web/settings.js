'use strict';
(()=>{
 const $=id=>document.getElementById(id);
 const labels={qwen4b:'Qwen3-4B · 本机推理',portable:'Qwen3-VL 8B · 可选视觉模型',local:'本机兼容接口',ollama:'Ollama',deepseek:'DeepSeek',openai:'GPT · OpenAI',anthropic:'Claude · Anthropic'};
 const notes={
   qwen4b:'由 Qwen3-4B 绑定参数并生成解答。题图先在本机转为文字和接线信息，修改后按输入框作答。',
   portable:'配套模型支持文字和图片。首次使用时自动加载，无需另装程序。',
   local:'请先启动本机 Chat Completions 服务，填写实际加载的模型名和回环地址。',
   ollama:'填写已下载的本机模型名。Qwen3 文本模型使用 OCR 题面，视觉模型可读原图。',
   '':'轻量包需要自备本机服务。也可将配套的 VLSI离线模型 文件夹放在知识库旁，再重启服务。'
 };
 let state,saving=false,cloud='',local='',cli='none',checkId=0;
 const lists={};
 const drafts={};
 function fill(id,items,value){
   const select=$(id);select.replaceChildren();
   for(const [code,label] of items)select.add(new Option(label,code));
   select.value=value
 }
 function badge(id,label,active){
   $(id).textContent=label;$(id).classList.toggle('muted',!active)
 }
 function feedback(message='',error=false){
   $('feedback').textContent=message;$('feedback').className=error?'err':''
 }
 function cliResult(message,error=false){
   $('cli-result').textContent=message;$('cli-result').className=error?'err':''
 }
 function cliDraft(){
   if(cli!=='none')state.cliProfiles[cli]={model:$('cli-model').value.trim(),thinking:$('cli-level').value}
 }
 function cliLevels(value){
   if(cli==='none')return;
   const item=lists[cli]?.find(row=>row.id===$('cli-model').value.trim());
   const levels=Object.entries(state.cli[cli].levels).filter(([k])=>!item?.levels?.length||!k||k==='default'||item.levels.includes(k));
   fill('cli-level',levels,levels.some(([k])=>k===value)?value:levels[0][0])
 }
 function cliList(){
   $('cli-models').replaceChildren(...(lists[cli]||[]).map(item=>new Option(item.id,item.id)));
   cliLevels($('cli-level').value)
 }
 function cliBusy(busy){
   for(const id of ['cli-status','cli-list','cli-test'])$(id).disabled=busy
 }
 function showCli(){
   cliDraft();cli=$('cli-provider').value;checkId++;cliBusy(false);
   const active=cli!=='none';
   document.querySelectorAll('.cli-detail').forEach(el=>el.hidden=!active);
   $('cli-intro').hidden=active;
   if(active){
     const spec=state.cli[cli],choice=state.cliProfiles[cli];
     $('cli-model').value=choice.model;
     cliList();cliLevels(choice.thinking);
     cliResult(spec.installed?'已检测到 CLI，尚未检查登录':'未检测到 CLI，请检查安装及 PATH。',!spec.installed);
     $('cli-note').textContent=(cli==='codex'?'Codex 可读取原图。':'agy 通过 ACP 接收原图和题干。旧版不支持时使用已配置的备用服务。')+
       '可在终端运行 '+spec.login+' 登录。测试只发送“只回复 OK”，会使用少量额度。'
   }
   showState()
 }
 async function inspect(action){
   if(cli==='none'||$('local-only').checked)return;
   const id=++checkId;
   const body={provider:cli};
   if(action==='test')Object.assign(body,{allow_cloud:true,model:$('cli-model').value.trim(),thinking:$('cli-level').value});
   cliBusy(true);cliResult(action==='test'?'正在等待 CLI 回复…':'正在读取…');
   try{
     const res=await fetch('/api/cli/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
     const data=await res.json();
     if(id!==checkId)return;
     if(!res.ok)throw Error(data.error||'CLI 检查失败。');
     if(action==='models'){
       lists[cli]=data.models;cliList();
       cliResult('已读取 '+data.models.length+' 个型号，点击模型框选择。');
       $('cli-model').focus();$('cli-model').select()
     }else cliResult(data.message,data.logged_in===false)
   }catch(e){if(id===checkId)cliResult(e.message,true)}
   finally{if(id===checkId)cliBusy(false)}
 }
 function showState(){
   const only=$('local-only').checked,spec=state.providers[cloud];
   const saved=!!spec.saved&&!$('clear').checked,env=spec.configured&&!spec.saved;
   const previous=state.temporary===cloud&&!$('clear').checked;
   const entered=!!$('secret').value.trim();
   const ready=entered||previous||saved||env;
   const selected=!only&&cli!=='none',api=!only&&(!selected||$('api-backup').checked);
   const raw=$('cli-model').value.trim(),effort=$('cli-level').value;
   const actual=selected&&cli==='antigravity'&&effort&&effort!=='default'?raw.replace(/-(low|medium|high|xhigh|max)$/i,'-'+effort):raw;
   $('cli-effective').textContent=actual===raw?'':'本次将使用 '+actual+'，思考强度覆盖型号中的档位。';
   $('cli-panel').disabled=only;
   $('online-panel').disabled=!api;
   $('cloud-title').textContent=selected?'备用在线 API':'在线 API';
   $('reuse-row').hidden=$('persist').checked;
   $('local-title').textContent=only?'本机模型':'本机备用模型';
   badge('cloud-status',!api?'已停用':entered?'待保存':saved?'已持久化保存':previous?(state.reuse?'会话密钥':'一次性密钥'):env?'环境变量已配置':'未配置密钥',api&&ready);
   const localReady=local&&$('local-name').value.trim();
   badge('local-status',!localReady?'未配置':['portable','qwen4b'].includes(local)?'已配套':only?'本机运行':'备用',!!localReady);
   $('route-note').textContent=[selected&&state.cli[cli].name,api&&ready&&labels[cloud],localReady&&labels[local],'本机资料与计算'].filter(Boolean).join(' → ');
   $('tip').className=!localReady?'warn':'';
   $('tip').textContent=!localReady?'尚无可用的本机模型。断网时仍可检索、复制资料和复算。':
     only?'所有题目都由本机处理，保存时会清除待用的临时密钥。':
     selected?$('local-images').checked?'带图题的原图和转录内容只在本机处理。':'每道文字题先尝试所选 CLI，连接失败后自动切换。':
     !ready?'当前直接使用本机模型。配置在线密钥后可在线作答。':
     local==='local'?(state.ocr?'本机兼容接口按输入框中的题干和图中信息作答。':'本机兼容接口仅支持文字，请先安装 OCR。'):
     '在线连接失败时自动使用本机模型。下一道题会重新尝试在线服务。';
   feedback(only?'仅使用本机服务。':'点「检索」将同时查找资料和生成答案。使用在线服务时会提交题目和相关摘录，可能产生费用。')
 }
 function showCloud(){
   if(cloud)drafts[cloud]={model:$('model-name').value,thinking:$('level').value};
   cloud=$('cloud').value;
   const spec=state.providers[cloud],choice=drafts[cloud]||state.get(cloud),stored=state.temporary===cloud||!!spec.saved;
   fill('model-name',spec.models.map(m=>[m,m]),choice.model);
   fill('level',Object.entries(spec.levels),choice.thinking);
   $('secret').value='';$('persist').checked=state.canPersist;$('persist').parentElement.hidden=!state.canPersist;
   $('reuse').checked=false;$('clear').checked=false;$('clear-row').hidden=!stored;
   $('secret').placeholder=spec.saved?'留空继续使用已持久化保存的密钥':state.temporary===cloud?'留空保留当前临时密钥':spec.configured?'留空使用环境变量':state.canPersist?'填写 API Key（默认加密持久化保存）':'填写临时 API Key';
   $('key-note').textContent=(state.canPersist?'勾选持久化后，密钥会用 Windows 当前账户加密保存在 data/cloud_keys.dat，重启后自动生效。':'当前系统仅支持临时密钥。')+'也可通过环境变量 '+spec.key+' 配置。';
   showState()
 }
 function showLocal(){
   if(local)drafts[local]={model:$('local-name').value,thinking:$('local-level').value,endpoint:$('endpoint').value};
   local=$('offline').value;
   const pack=['portable','qwen4b'].includes(local);
   $('local-fields').hidden=!local;$('url-row').hidden=pack||!local;
   $('endpoint').disabled=pack||!local;$('local-name').disabled=pack||!local;
   $('local-name').required=!!local&&!pack;
   if(local){
     const choice=drafts[local]||state.get(local),levels=Object.entries(state.providers[local].levels);
     $('local-name').value=choice.model;$('local-name').placeholder=local==='ollama'?'如 qwen3:8b':'填写实际加载的模型名';
     fill('local-level',levels,choice.thinking);$('local-level').disabled=levels.length===1;
     $('endpoint').value=choice.endpoint
   }
   $('local-note').textContent=notes[local];
   $('ocr-state').textContent=state.ocr?'本机 OCR 已就绪。贴图后可直接改题干和接线，提交时支持读图的在线模型会收到原图和文字。':'本机 OCR 未安装。请安装项目依赖后重启服务。';
   showState()
 }
 function back(){
   if(location.hash==='#from-library'){
     window.close();
     setTimeout(()=>location.replace('/'),200)
   }else location.replace('/')
 }
 $('back').onclick=e=>{e.preventDefault();back()};
 $('editor').oninput=()=>{if(state)showState()};
 $('cloud').onchange=showCloud;$('offline').onchange=showLocal;
 $('cli-provider').onchange=showCli;
 $('cli-model').oninput=()=>cliLevels($('cli-level').value);
 $('cli-status').onclick=()=>inspect('status');
 $('cli-list').onclick=()=>inspect('models');
 $('cli-test').onclick=()=>inspect('test');
 $('editor').onsubmit=async e=>{
   e.preventDefault();if(saving)return;
   const only=$('local-only').checked;
   cliDraft();
   const useApi=!$('online-panel').disabled;
   const payload={
     cli:{provider:cli,profiles:state.cliProfiles,api_backup:$('api-backup').checked},
     provider:cloud,model:$('model-name').value,thinking:$('level').value,
     api_key:useApi?$('secret').value.trim():'',keep_key:!only&&state.temporary===cloud&&(!useApi||!$('clear').checked),
     persist_key:useApi&&$('persist').checked,clear_saved:useApi&&$('clear').checked,
     reuse_key:!only&&!$('persist').checked&&$('reuse').checked,
     fallback:local?{provider:local,model:$('local-name').value.trim(),thinking:$('local-level').value,endpoint:$('endpoint').value.trim()}:null
   };
   $('secret').value='';saving=true;$('save').disabled=true;feedback('正在保存…');
   try{
     await modelProfile.save(payload,only,$('local-images').checked);
     if(payload.api_key&&!payload.persist_key&&(await modelProfile.read()).temporary!==cloud)throw Error('浏览器未接收临时密钥，请允许本机站点使用 Cookie。');
     feedback('已保存');back()
   }catch(e){showState();feedback(e.message,true)}
   finally{saving=false;$('save').disabled=false}
 };
 window.addEventListener('pagehide',()=>{$('secret').value=''});
 async function init(){
   try{
     state=await modelProfile.read();
     const choices=codes=>codes.map(code=>[code,labels[code]]);
     const services=choices(state.local);
     if(!state.providers.portable&&!state.providers.qwen4b)services.unshift(['','暂未接入本机模型']);
     fill('cloud',choices(state.online),state.cloudCode);fill('offline',services,state.localCode);
     $(state.localOnly?'local-only':'auto').checked=true;
     $('local-images').checked=state.localImages;
     fill('cli-provider',[['none','关闭，沿用原有设置'],...Object.entries(state.cli).map(([k,s])=>[k,s.name])],state.selected);
     $('api-backup').checked=state.apiBackup;
     showCloud();showLocal();showCli();
     $('loading').hidden=true;$('editor').hidden=false
   }catch(e){$('loading').textContent=e.message;$('loading').className='err'}
 }
 init()
})();
