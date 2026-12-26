'use strict';
// node tests/test_image_routes.js
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const read=file=>fs.readFileSync(path.join(__dirname,'..','web',file),'utf8');
const provider=(models,extra={})=>({models,levels:{off:'关闭'},...extra});
const online={configured:true,key:'cloud',image_models:['deepseek-flash']};
const providers={deepseek:provider(['deepseek-flash','deepseek-v4-pro'],online),
 openai:provider(['gpt-5.4-mini'],{...online,image_models:['gpt-5.4-mini']}),
 anthropic:provider(['claude-sonnet-4-6'],{...online,image_models:['claude-sonnet-4-6']}),
 portable:provider(['vision']),local:provider([]),ollama:provider([])};
const saved={cloud:'deepseek',offline:'portable',profiles:{deepseek:{model:'deepseek-v4-pro'},local:{model:'demo'}}};
const qa=read('qa.js');
let sent;
const helpers=vm.runInNewContext(qa.slice(0,qa.indexOf('\n(()=>{'))+';({answerRequest,requestModelAnswer})',
 {api:async(name,body)=>{assert.equal(name,'answer');sent=body;return {}}});
const params={has_image:true,images:['image'],q:'测试'};
async function test(){
 const state={providers};
 const profile=vm.runInNewContext(read('profile.js')+';modelProfile',{
   fetch:async()=>({ok:true,json:async()=>state}),
   localStorage:{getItem:()=>JSON.stringify(saved)}
 });
 const route=async(image=true,connected=true)=>(await profile.read()).route(image,connected);
 const primary=await route();
 assert.equal(primary.config.model,'deepseek-flash');
 assert.equal((await route(false)).config.model,'deepseek-v4-pro');
 assert.equal(primary.fallback.provider,'portable');
 const body=helpers.answerRequest(params,primary);
 await helpers.requestModelAnswer(body,true,{model_answers:true});
 assert.equal(sent.allow_cloud_image,true);
 assert.equal(sent.allow_cloud,true);
 assert.equal(sent.images[0],'image');
 await helpers.requestModelAnswer(body,true,{model_answers:true,rag_pipeline:true});
 assert.equal(sent.pipeline,true);
 assert.equal(sent.images[0],'image');
 assert.equal(helpers.answerRequest({q:'文字'},await route(false)).allow_cloud_image,undefined);
 for(const cloud of ['openai','anthropic','deepseek']){
   saved.cloud=cloud;
   assert.equal((await route()).config.provider,cloud);
   assert.equal((await route(true,false)).config.provider,'portable');
 }
 saved.policy='local';
 const local=helpers.answerRequest(params,await route());
 assert.equal(local.provider,'portable');
 for(const k of ['allow_cloud','allow_cloud_image','use_temporary','fallback'])assert.equal(local[k],undefined);
 saved.policy='auto';saved.localImages=true;
 assert.equal((await route()).config.provider,'portable');
 assert.equal((await route(false)).config.provider,'deepseek');
 saved.localImages=false;providers.deepseek.configured=false;
 assert.equal((await route()).config.provider,'portable');
 providers.deepseek.configured=true;saved.offline='local';
 assert.equal((await route()).fallback,null);
 assert.equal((await route(true,false)).config,null);
 delete providers.portable;saved.offline='';
 assert.equal((await profile.read()).vision,true);
 assert.equal((await route()).config.provider,'deepseek');
 state.ocr=true;
 providers.qwen4b=provider(['Qwen3-4B-Instruct-2507']);
 providers.portable=provider(['vision']);
 saved.offline='portable';
 assert.equal((await route()).fallback.provider,'qwen4b');
 assert.equal((await route(true,false)).config.provider,'qwen4b');
 saved.offline='ollama';saved.profiles.ollama={model:'qwen3-vl:8b'};
 assert.equal((await route(false,false)).config.provider,'qwen4b');
 saved.localVersion=2;
 assert.equal((await route(true,false)).config.provider,'ollama');
 saved.offline='portable';assert.equal((await route(true,false)).config.provider,'portable');
 delete providers.portable;delete saved.localVersion;
 assert.equal((await route(true,false)).config.provider,'qwen4b');
 saved.policy='local';saved.offline='local';
 assert.equal((await route()).config.provider,'local');
 saved.offline='';delete providers.qwen4b;
 assert.equal((await profile.read()).vision,true);
 const pure=helpers.answerRequest(params,await route());
 assert.equal(pure.images[0],'image');
 for(const k of ['provider','allow_cloud','allow_cloud_image','use_temporary','fallback'])assert.equal(pure[k],undefined);
 console.log('Online vision, local-only, photo-only privacy, offline fallback, lightweight package and text routes OK');
}
test().catch(e=>{console.error(e);process.exitCode=1});
