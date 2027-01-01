// Run by tests/test_matchday.py with Node. A stand-in for each company checks what the page sends and answers in that company's own format.
const fs=require('fs'),assert=require('assert'),AI=new Function(fs.readFileSync(__dirname+'/../pages/ai.js','utf8')+';return AI')();
const tools=[{name:'look_up',description:'d',input_schema:{type:'object',properties:{table:{type:'string'}}}}],look=(n,i)=>{if(i.table==='bad')throw new Error('No such table');return{columns:['x'],rows:[[7]],found:1}};
const J=(o,s=200,h={})=>new Response(JSON.stringify(o),{status:s,headers:h});let sent=[],script=[];globalThis.fetch=async(u,o)=>{sent.push({u,h:o.headers,b:o.body&&JSON.parse(o.body),raw:o});return script.shift()};
// Two lookups at once (one good, one that fails), then an answer.
const two={claude:()=>J({stop_reason:'tool_use',usage:{input_tokens:1000,output_tokens:100},content:[{type:'thinking',thinking:'',signature:'s1'},{type:'tool_use',id:'a',name:'look_up',input:{table:'t'}},{type:'tool_use',id:'b',name:'look_up',input:{table:'bad'}}]}),
responses:()=>J({status:'completed',error:null,usage:{input_tokens:1000,output_tokens:100,total_tokens:1100},output:[{type:'reasoning',id:'r',encrypted_content:'s1'},{type:'function_call',call_id:'a',name:'look_up',arguments:'{"table":"t","where":null}'},{type:'function_call',call_id:'b',name:'look_up',arguments:'{"table":"bad"}'}]}),
chat:()=>J({usage:{prompt_tokens:1000,completion_tokens:100,total_tokens:1100},choices:[{finish_reason:'tool_calls',message:{role:'assistant',content:null,annotations:[],reasoning:'x',reasoning_content:'s1',reasoning_details:['s1'],tool_calls:[{id:'a',type:'function',extra_content:{google:{thought_signature:'s1'}},function:{name:'look_up',arguments:'{"table":"t","where":null}'}},{id:'b',type:'function',function:{name:'look_up',arguments:'{"table":"bad"}'}}]}}]})};
const say={claude:t=>J({stop_reason:'end_turn',usage:{input_tokens:1000,output_tokens:100},content:[{type:'text',text:t}]}),responses:t=>J({status:'completed',usage:{input_tokens:1000,output_tokens:100,total_tokens:1100},output:[{type:'message',role:'assistant',content:[{type:'output_text',text:t}]}]}),chat:t=>J({usage:{prompt_tokens:1000,completion_tokens:100,total_tokens:1100},choices:[{finish_reason:'stop',message:{role:'assistant',content:t}}]})};
(async()=>{for(const[id,c]of Object.entries(AI.LIST)){const go=(log,q)=>AI.ask({c,key:'KEY-'+id,model:c.models[0],log,q,brief:'BRIEF',tools,look}),log=[];sent=[];
script=[two[c.kind](),say[c.kind]('Seven.'),say[c.kind]('Follow-up.')];const r=await go(log,'How many?');assert.equal(r.text,'Seven.',id);assert.equal(r.looked.length,1);assert.deepEqual(r.looked[0].input,{table:'t'});
const before=JSON.stringify(sent[1].b.messages||sent[1].b.input);await go(log,'And then?');const m=sent[2].b.messages||sent[2].b.input;
assert.ok(JSON.stringify(m).startsWith(before.slice(0,-1)),id+': earlier turns changed');                                                    // the conversation only grows
assert.ok(JSON.stringify(m).includes('No such table'));assert.equal(JSON.stringify(m).includes('annotations'),false);
if(!['groq','mistral','xai'].includes(id))assert.ok(JSON.stringify(m).includes('s1'),id+': its reasoning was not sent back');
for(const x of sent){assert.ok(x.u.startsWith(c.url+'/'));assert.equal(x.raw.credentials,'omit');assert.equal(JSON.stringify(x.b).includes('KEY-'),false);assert.equal(x.u.includes('KEY-'),false);assert.ok(Object.values(x.h).some(v=>v.includes('KEY-'+id)))}
if(c.kind==='responses'){assert.equal(sent[0].b.store,false);assert.equal(sent[0].b.tools[0].strict,false)}
if(c.price[c.models[0]])assert.ok(Math.abs(r.cost-2*(1000*c.price[c.models[0]][0]+100*c.price[c.models[0]][2])/1e6)<1e-9,id);else assert.equal(r.cost,null);
script=[J({error:{message:'Invalid API key'}},401)];await assert.rejects(go([],'x'),e=>e.code===401&&e.message.includes(c.by));
script=[J({error:{message:'slow down'}},429,{'retry-after':'0.01'}),say[c.kind]('Later.')];assert.equal((await go([],'x')).text,'Later.')}
script=[J([{error:{code:400,message:'Please pass a valid API key'}}],400)];await assert.rejects(AI.models(AI.LIST.gemini,'k'),e=>e.code===401);
script=[J({data:[{id:'models/gemini-4-neon'},{id:'models/gemini-4-hydrogen'},{id:'models/gemini-3.8-flash-tts'},{id:'models/embed-1'}]})];assert.deepEqual(await AI.models(AI.LIST.gemini,'k'),['gemini-4-hydrogen','gemini-4-neon']);
script=[J({error:{message:'Rate limit reached on requests per day. Please try again in 14m24s.'}},429)];await assert.rejects(AI.ask({c:AI.LIST.groq,key:'k',model:'m',log:[],q:'x',brief:'',tools,look}),e=>e.code===429&&/per day/.test(e.message));
script=[J({error:{code:'tool_use_failed',message:'Failed to call a function'}},400),say.chat('Fine.')];assert.equal((await AI.ask({c:AI.LIST.groq,key:'k',model:'m',log:[],q:'x',brief:'',tools,look})).text,'Fine.');
for(const[t,n]of[['Please try again in 7.66s. Need more?',8.16],['Please try again in 1h2m3s.',3723.5],['Please retry in 23.4s.',23.9],['try again in 250ms',.75],['Slow down',0]])assert.ok(Math.abs(AI.pause(new Response(''),t)-n)<1e-6,t);
for(const[k,o]of[['sk-ant-abc','claude'],['sk-or-abc','openrouter'],['sk-proj-abc','openai'],['gsk_abc','groq'],['AIzaabc','gemini'],['xai-abc','xai'],['sk-abc',undefined]])assert.equal(AI.owner(k),o);
console.log('ok')})().catch(e=>{console.error(e);process.exit(1)});
