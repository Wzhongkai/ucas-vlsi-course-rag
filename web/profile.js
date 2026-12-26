'use strict';
// 设置页与问答页共享非敏感选项。密钥只随保存请求交给本机服务。
const modelProfile=(()=>{
 const storageKey='vlsi.model.v1';
 async function request(payload){
   const res=await fetch('/api/settings',payload?{
     method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)
   }:{});
   if(res.status===404)throw Error('请关闭旧版知识库服务，再双击“启动知识库.cmd”。');
   const data=await res.json();
   if(!res.ok)throw Error(data.error||'无法读取设置。');
   return data
 }
 function stored(){
   try{return JSON.parse(localStorage.getItem(storageKey))||{}}catch{return {}}
 }
 function options(code,spec,pref={}){
   const model=typeof pref?.model==='string'?pref.model:'';
   return {
     provider:code,
     model:spec.models.length&&!spec.models.includes(model)?spec.models[0]:model,
     thinking:Object.hasOwn(spec.levels,pref?.thinking)?pref.thinking:Object.keys(spec.levels)[0],
     endpoint:spec.key||['portable','qwen4b'].includes(code)?'':pref?.endpoint||spec.url
   }
 }
 function resolve({providers,temporary,reuse_key,cli={},can_persist=true,ocr=false},saved){
   const online=['deepseek','openai','anthropic'].filter(code=>providers[code]);
   const local=['qwen4b','portable','ollama','local'].filter(code=>providers[code]);
   const get=code=>options(code,providers[code],saved.profiles?.[code]);
   const cloudCode=[saved.cloud,saved.active,temporary].find(code=>online.includes(code))
       ||online.find(code=>providers[code].configured)||online[0];
   const previous=[saved.offline,saved.active].find(code=>local.includes(code));
   const migrate=providers.qwen4b&&saved.localVersion!==2&&
     (!previous||previous==='portable'||(previous==='ollama'&&/^qwen3-vl(?:[:.-]|$)/i.test(get(previous).model)));
   const localCode=migrate?'qwen4b':saved.offline===''&&!providers.portable&&!providers.qwen4b?'':previous||local.find(code=>get(code).model)||'';
   const cloud=get(cloudCode),offline=localCode?get(localCode):null;
   const useKey=temporary===cloudCode,hasCloud=useKey||providers[cloudCode].configured;
   const localOnly=saved.policy==='local';
   const localImages=saved.localImages===true;
   const fallbackVision=offline&&(['portable','ollama'].includes(localCode)||ocr)&&offline.model?offline:null;
   const imageModels=providers[cloudCode].image_models||[];
   const onlineVision=!localOnly&&!localImages&&hasCloud&&imageModels.length>0;
   const selected=Object.hasOwn(cli,saved.cli?.provider)?saved.cli.provider:'none';
   const cliProfiles={};
   for(const [key,spec] of Object.entries(cli)){
     const pref=saved.cli?.profiles?.[key];
     cliProfiles[key]={model:typeof pref?.model==='string'?pref.model:'',
       thinking:Object.hasOwn(spec.levels,pref?.thinking)?pref.thinking:'default'}
   }
   const apiBackup=saved.cli?.api_backup!==false;
   const cliActive=!localOnly&&selected!=='none';
   const cliVision=cliActive&&!localImages&&(selected==='codex'||cli[selected]?.image==='original'||ocr||!!fallbackVision||(apiBackup&&onlineVision));
   const vision=ocr||!!fallbackVision||cliVision||(!cliActive&&onlineVision);
   function standard(image,connected){
     if(image){
       if(onlineVision&&connected){
         const model=imageModels.includes(cloud.model)?cloud.model:imageModels[0];
         return {config:{...cloud,model},cloud:true,fallback:fallbackVision,useKey}
       }
       return {config:fallbackVision||(ocr?{}:null),cloud:false,reason:!connected?'当前离线':
         !localOnly&&!localImages&&hasCloud&&!imageModels.length?'重启知识库后可在线读图':'本机读图'}
     }
     if(!localOnly&&connected&&hasCloud){
       return {config:cloud,cloud:true,fallback:offline,useKey}
     }
     const reason=localOnly?'':!connected?'当前离线':'在线服务未就绪';
     return {config:offline,cloud:false,reason}
   }
   function route(image,connected){
     const next=standard(image,connected);
     if(!cliActive||!connected||(image&&localImages))return next;
     if(image&&!cliVision)return {config:null,cloud:false,reason:'尚无可用的读图模型'};
     const backup=apiBackup&&next.cloud?{...next.config,use_temporary:!!next.useKey}:null;
     return {config:{provider:selected,...cliProfiles[selected]},cloud:true,cli:cli[selected].name,
             useKey:!!backup?.use_temporary,apiFallback:backup,fallback:image?fallbackVision:offline}
   }
   return {providers,temporary,reuse:reuse_key,get,cloudCode,localCode,localOnly,cli,selected,cliProfiles,apiBackup,canPersist:can_persist,
           online,local,vision,ocr,route,localImages,revision:saved.revision}
 }
 async function read(){return resolve(await request(),stored())}
 async function save(payload,localOnly,localImages){
   const choice=await request(payload),prev=stored(),profiles={};
   // 只从已校验的非敏感字段构造持久化内容。
   const clean=({provider,model,thinking,endpoint})=>({provider,model,thinking,endpoint});
   for(const [name,item] of Object.entries(prev.profiles||{})){
     if(item&&typeof item==='object')profiles[name]=clean(item)
   }
   profiles[choice.provider]=clean(choice);
   if(choice.fallback)profiles[choice.fallback.provider]=clean(choice.fallback);
   const saved={policy:localOnly?'local':'auto',localVersion:2,cloud:choice.provider,offline:choice.fallback?.provider||'',
                profiles,cli:choice.cli,localImages:!!localImages,revision:Date.now()};
   try{localStorage.setItem(storageKey,JSON.stringify(saved))}
   catch{throw Error('浏览器禁止保存设置，请允许此本机页面使用站点存储。')}
 }
 return {storageKey,read,save,revision:()=>stored().revision}
})();
