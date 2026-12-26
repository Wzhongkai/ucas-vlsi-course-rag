'use strict';
// 独立浏览器上下文，绝不读写用户配置或连接模型。
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const load=file=>fs.readFileSync(path.join(__dirname,'..','web',file),'utf8');
const qa=load('qa.js'),{answerRequest}=vm.runInNewContext(qa.slice(0,qa.indexOf('\n(()=>{'))+';({answerRequest})');
const cli={codex:{name:'Codex CLI',levels:{default:'默认',high:'高'}},antigravity:{name:'agy CLI',levels:{default:'默认',low:'低'}}};
const providers={deepseek:{key:'DEEPSEEK_API_KEY',configured:true,models:['flash','pro'],image_models:['flash'],levels:{off:'关闭'}},
 portable:{models:['vision'],levels:{default:''}},local:{models:[],levels:{default:''}}};
let saved={cloud:'deepseek',offline:'portable',profiles:{deepseek:{model:'pro'}}};
let state={providers,temporary:'deepseek',cli};
const ctx={fetch:async(_,opt)=>({ok:true,json:async()=>opt?.body?JSON.parse(opt.body):state}),
 localStorage:{getItem:()=>JSON.stringify(saved),setItem:(_,data)=>{saved=JSON.parse(data)}}};
const profile=vm.runInNewContext(load('profile.js')+';modelProfile',ctx);
async function request(image=false,connected=true){
 const info=await profile.read(),target=info.route(image,connected);
 return answerRequest({q:'test',has_image:image},target)
}
async function test(){
 assert.equal((await request()).provider,'deepseek');
 const options={provider:'codex',profiles:{codex:{model:'course-1',thinking:'high'},antigravity:{model:'course-low',thinking:'low'}},api_backup:true};
 await profile.save({provider:'deepseek',model:'pro',thinking:'off',api_key:'private-marker',cli:options,fallback:{provider:'portable',model:'vision'}},false,false);
 assert(!JSON.stringify(saved).includes('private-marker'));
 const body=await request();
 assert.equal(body.provider,'codex');assert.equal(body.model,'course-1');assert.equal(body.thinking,'high');
 assert.equal(body.allow_cloud,true);assert.equal(body.use_temporary,undefined);
 assert.equal(body.api_fallback.model,'pro');assert.equal(body.api_fallback.use_temporary,true);
 assert.equal(body.fallback.provider,'portable');
 const photo=await request(true);
 assert.equal(photo.api_fallback.model,'flash');assert.equal(photo.allow_cloud_image,true);
 saved.cli.provider='antigravity';
 assert.equal((await request()).model,'course-low');
 for(const local of ['offline','local','photo']){
   saved.policy=local==='local'?'local':'auto';saved.localImages=local==='photo';
   const next=await request(true,local!=='offline');
   assert.equal(next.provider,'portable');
   for(const key of ['allow_cloud','allow_cloud_image','api_fallback','fallback','use_temporary'])assert(!(key in next))
 }
 assert.equal((await request()).provider,'antigravity');
 saved.cli.api_backup=false;saved.localImages=false;
 assert.equal((await request()).api_fallback,undefined);
 delete providers.portable;saved.offline='';
 assert.equal((await profile.read()).vision,false);
 assert.equal((await profile.read()).route(true,true).config,null);
 saved.cli.provider='codex';
 assert.equal((await profile.read()).vision,true);
 state.temporary=null;providers.deepseek.configured=false;
 const standalone=await request();
 assert.equal(standalone.provider,'codex');assert.equal(standalone.api_fallback,undefined);
 assert.equal(standalone.fallback,undefined);
 console.log('PASS CLI settings, independent models, staged credentials, local-only, offline, picture policy and CLI-only use')
}
test().catch(e=>{console.error(e);process.exitCode=1});
