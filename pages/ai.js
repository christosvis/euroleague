// The AI companies a visitor can use on ask.html, each with the visitor's own key. One entry per company: where it is, how it wants a request, how it answers.
// A key only ever goes to the company it belongs to. Every host here must also be in the page's Content-Security-Policy; a test checks this.
const AI=(()=>{
// Prices are dollars per million tokens for the suggested models, from each company's price list, 31 December 2026: input, input read from cache, output, input written to cache.
const LIST={
claude:{name:'Claude',by:'Anthropic',kind:'claude',url:'https://api.anthropic.com/v1',keys:'https://platform.claude.com/settings/keys',looks:/^sk-ant-/,hint:'sk-ant-…',note:'A Claude subscription does not cover it.',models:['claude-opus-5-6','claude-sonnet-5-6','claude-haiku-5-5'],price:{'claude-opus-5-6':[4,.2,20,5],'claude-sonnet-5-6':[2,.1,10,2.5],'claude-haiku-5-5':[.1,.01,.5,.125]}},
openai:{name:'OpenAI',by:'OpenAI',kind:'responses',url:'https://api.openai.com/v1',keys:'https://platform.openai.com/api-keys',looks:/^sk-(proj|svcacct|admin)-/,hint:'sk-…',note:'A ChatGPT subscription does not cover it.',models:['gpt-6.2-sol'],only:/^gpt-[5-9]/,price:{'gpt-6.2-sol':[2,.1,10,2.5]}},
gemini:{name:'Gemini',by:'Google',kind:'chat',url:'https://generativelanguage.googleapis.com/v1beta/openai',keys:'https://aistudio.google.com/apikey',looks:/^(AIza|AQ\.)/,hint:'AIza…',note:'It has a free plan too, but there Google may use your questions to improve its products.',models:['gemini-4-hydrogen'],only:/^gemini-/,price:{'gemini-4-hydrogen':[1.5,.075,7.5]}},
groq:{name:'Groq',by:'Groq',kind:'chat',url:'https://api.groq.com/openai/v1',keys:'https://console.groq.com/keys',looks:/^gsk_/,hint:'gsk_…',note:'It has a free plan too, but that allows only about one question a minute.',models:['openai/gpt-oss-120b'],price:{'openai/gpt-oss-120b':[.33,.33,.71]}},
openrouter:{name:'OpenRouter',by:'OpenRouter',kind:'chat',url:'https://openrouter.ai/api/v1',keys:'https://openrouter.ai/settings/keys',looks:/^sk-or-/,hint:'sk-or-…',note:'One key for models from many companies.',models:['anthropic/claude-opus-5.6'],extra:{max_tokens:16000},keep:['reasoning_details'],price:{}},
mistral:{name:'Mistral',by:'Mistral',kind:'chat',url:'https://api.mistral.ai/v1',keys:'https://console.mistral.ai/api-keys',hint:'',note:'',models:['mistral-large-latest'],price:{}},
deepseek:{name:'DeepSeek',by:'DeepSeek',kind:'chat',url:'https://api.deepseek.com',keys:'https://platform.deepseek.com/api_keys',hint:'sk-…',note:'',models:['deepseek-flash'],keep:['reasoning_content'],price:{'deepseek-flash':[.3,.006,1.2]}},
xai:{name:'Grok',by:'xAI',kind:'chat',url:'https://api.x.ai/v1',keys:'https://console.x.ai',looks:/^xai-/,hint:'xai-…',note:'',models:['grok-4.7'],only:/^grok-[0-9]/,price:{'grok-4.7':[2,.5,6]}}};
const fail=(text,more={})=>Object.assign(new Error(text),more),clean=o=>o&&typeof o==='object'&&!Array.isArray(o)?Object.fromEntries(Object.entries(o).filter(([,v])=>v!=null)):{};
const args=s=>{try{return{input:clean(typeof s==='string'?JSON.parse(s||'{}'):s)}}catch{return{broken:'The arguments were not valid JSON. Send them again.'}}};
const paid=(c,model,[fresh,cached,out,written=0])=>{const p=c.price[model];return p?(fresh*p[0]+cached*p[1]+out*p[2]+written*(p[3]??p[0]))/1e6:null};
const words=x=>typeof x==='string'?x:Array.isArray(x)?x.filter(b=>b.type==='text').map(b=>b.text).join(''):'';
// Each kind: head(key) makes the headers, body() the request, read() turns the answer into {calls,text,end,cost,tokens} and says what to add to the conversation, back() reports the lookups.
// The conversation only ever grows, and what a company sent comes back to it unchanged: several of them refuse a follow-up without their own reasoning.
const KIND={
claude:{path:'/messages',head:key=>({'x-api-key':key,'anthropic-version':'2026-10-21','anthropic-dangerous-direct-browser-access':'true'}),
beta:model=>model.includes('haiku')?{}:{'anthropic-beta':'server-side-fallback-2026-07-01'},
body:(c,model,log,brief,tools)=>({model,max_tokens:16000,output_config:{effort:'medium'},...(model.includes('haiku')?{}:{fallbacks:'default'}),cache_control:{type:'ephemeral'},system:brief,tools,messages:log}),
read:(m,c,model)=>{const u=m.usage||{},n=[u.input_tokens||0,u.cache_read_input_tokens||0,u.output_tokens||0,u.cache_creation_input_tokens||0],r=m.stop_reason;return{add:[{role:'assistant',content:m.content}],calls:r==='tool_use'?m.content.filter(b=>b.type==='tool_use').map(b=>({id:b.id,name:b.name,...args(b.input)})):[],text:words(m.content),end:{tool_use:'calls',end_turn:'done',refusal:'refused',pause_turn:'more',schema_enforcement_failed:'again'}[r]||'cut',cost:paid(c,model,n),tokens:n.reduce((a,b)=>a+b)}},
back:done=>[{role:'user',content:done.map(d=>({type:'tool_result',tool_use_id:d.id,...(d.bad?{is_error:true}:{}),content:d.text}))}]},
responses:{path:'/responses',head:key=>({authorization:`Bearer ${key}`}),
body:(c,model,log,brief,tools)=>({model,store:false,instructions:brief,input:log,max_output_tokens:16000,tools:tools.map(t=>({type:'function',name:t.name,description:t.description,parameters:t.input_schema,strict:false}))}),
read:(m,c,model)=>{const u=m.usage||{},k=u.input_tokens_details?.cached_tokens||0,o=m.output||[],calls=o.filter(x=>x.type==='function_call').map(x=>({id:x.call_id,name:x.name,...args(x.arguments)})),said=o.filter(x=>x.type==='message').flatMap(x=>x.content||[]);
return{add:o,calls,text:said.filter(b=>b.type==='output_text').map(b=>b.text).join(''),end:m.status==='failed'||m.status==='incomplete'?(m.incomplete_details?.reason==='content_filter'?'refused':'cut'):calls.length?'calls':said.some(b=>b.type==='refusal')?'refused':'done',cost:paid(c,model,[(u.input_tokens||0)-k,k,u.output_tokens||0]),tokens:u.total_tokens||0}},
back:done=>done.map(d=>({type:'function_call_output',call_id:d.id,output:d.text}))},
chat:{path:'/chat/completions',head:key=>({authorization:`Bearer ${key}`}),
body:(c,model,log,brief,tools)=>({model,messages:[{role:'system',content:brief},...log],tools:tools.map(t=>({type:'function',function:{name:t.name,description:t.description,parameters:t.input_schema}})),...c.extra}),
read:(m,c,model)=>{const h=m.choices?.[0]||{},g=h.message||{},u=m.usage||{},k=u.prompt_tokens_details?.cached_tokens||u.prompt_cache_hit_tokens||0,p=u.prompt_tokens||0,out=Math.max(u.completion_tokens||0,(u.total_tokens||0)-p),t=g.tool_calls||[],f=h.finish_reason;
const mine={role:'assistant',content:g.content??(t.length?null:''),...(t.length?{tool_calls:t}:{})};for(const x of c.keep||[])if(g[x]!=null)mine[x]=g[x];
return{add:[mine],calls:t.map(x=>({id:x.id,name:x.function?.name,...args(x.function?.arguments)})),text:words(g.content).replace(/<think>[\s\S]*?<\/think>/g,''),end:f==='length'?'cut':f==='content_filter'||g.refusal?'refused':t.length?'calls':'done',cost:typeof u.cost==='number'?u.cost:paid(c,model,[p-k,k,out]),tokens:p+out}},
back:done=>done.map(d=>({role:'tool',tool_call_id:d.id,content:d.text}))}};
const wait=(ms,signal)=>new Promise((ok,no)=>{const t=setTimeout(ok,ms);signal?.addEventListener('abort',()=>{clearTimeout(t);no(new DOMException('','AbortError'))},{once:true})});
const said=d=>{const e=Array.isArray(d)?d[0]:d,x=e?.error?.message||e?.message||e?.error||e?.detail;return typeof x==='string'?x.slice(0,300):''};
// Browsers may not read the retry-after header of most companies, but Groq and Google also write the wait in the message: "try again in 7m12.5s", "retry in 23.4s".
const pause=(r,it)=>{const h=+r.headers.get('retry-after');if(h)return h;const m=/(?:try again|retry) in ((?:[\d.]+(?:ms|h|m|s)\s*)+)/i.exec(it);return m?[...m[1].matchAll(/([\d.]+)(ms|h|m|s)/g)].reduce((t,[,n,u])=>t+n*{ms:.001,s:1,m:60,h:3600}[u],0)+.5:0};
const WHY=c=>({401:`${c.by} did not accept this key. Check it, or make a new one.`,402:`${c.by} says this key’s account has a billing problem or no credit left.`,403:'This key is not allowed to do this.',404:'This key cannot use the chosen model. Choose another one.',413:'This was too long for the model or for your plan. Start over, or choose another model.',429:'Too many questions at once, or the key has reached its limit. Wait a minute and try again.'});
const call=async(c,key,path,body,signal,slow,more={})=>{for(let k=0;;k++){let r;try{r=await fetch(c.url+path,{method:body?'POST':'GET',signal,referrerPolicy:'no-referrer',credentials:'omit',headers:{...(body?{'content-type':'application/json'}:{}),...KIND[c.kind].head(key),...more},...(body?{body:JSON.stringify(body)}:{})})}catch(e){if(e.name==='AbortError')throw e;throw fail(`Could not reach ${c.by}. Check your connection.`,{code:0})}
const d=await r.json().catch(()=>null);if(r.ok&&d&&!d.error)return d;
const it=said(d),code=r.ok?+d?.error?.code||500:/api.key/i.test(it)&&r.status===400?401:r.status===401&&/scope|permission/i.test(it)?403:r.status;                   // Google and xAI answer 400 to a wrong key
if(body&&code===400&&/tool_use_failed|failed to call a function/i.test(JSON.stringify(d))&&k<2)continue;                    // Groq: the model wrote a broken lookup
if(body&&(code===429&&!/quota|billing|credit/i.test(it)||code>=500)&&k<(code===429?6:3)&&!(pause(r,it)>90)){const s=pause(r,it)||Math.min(60,4*2**k);slow?.(s);await wait(s*1000,signal);continue}
throw fail((WHY(c)[code]||(code>=500?`${c.by} had a problem. Try again in a moment.`:`${c.by} turned the question down.`))+(it&&code!==401&&code<500?` It says: ${it}`:''),{code})}};
// Models this key can use, the suggested one first. Asking costs nothing, and shows at once if the key is wrong.
const NOT=/embed|whisper|tts|audio|image|live|realtime|transcri|moderation|ocr|speech|orpheus|guard|veo|imagen|lyria|video|imagine|voice|banana|computer-use|robotics|deep-research|search|codex|cyber|instruct|:batch|multi-agent|aqa/i;
const models=async(c,key)=>{if(c.kind==='claude'){await call(c,key,'/models');return c.models}
const d=await call(c,key,'/models'),all=(d.data||[]).filter(m=>!m.supported_parameters||m.supported_parameters.includes('tools')).map(m=>String(m.id).replace(/^models\//,'')).filter(m=>!NOT.test(m)&&(!c.only||c.only.test(m)));
const own=c.models.filter(m=>all.includes(m));return[...new Set([...(own.length||!all.length?c.models:[]),...all.sort()])]};
// One question: the model asks for lookups until it can answer. look(name,input) runs one here in the browser.
const ask=async({c,key,model,log,q,brief,tools,look,signal,seen,slow,steps=8})=>{const K=KIND[c.kind],looked=[];log.push({role:'user',content:q});let cost=0,tokens=0,again=0;
for(let s=0;s<=steps;s++){const r=K.read(await call(c,key,K.path,K.body(c,model,log,brief,tools),signal,slow,K.beta?.(model)),c,model);cost=cost===null||r.cost===null?null:cost+r.cost;tokens+=r.tokens;const spent={cost,tokens};seen?.(looked,spent);
if(r.end==='again'&&!again++)continue;
if(r.end==='refused')throw fail(`${c.name} declined to answer this one. Try asking it another way.`,spent);
if(r.end==='calls'){log.push(...r.add);log.push(...K.back(r.calls.map(b=>{if(b.broken)return{id:b.id,bad:true,text:b.broken};try{const x=look(b.name,b.input);looked.push({name:b.name,input:b.input,...x});return{id:b.id,text:JSON.stringify(x)}}catch(e){return{id:b.id,bad:true,text:`Error: ${e.message}`}}})));seen?.(looked,spent);continue}
if(r.end==='more'){log.push(...r.add);continue}
const text=r.text.trim();if(r.end!=='done'||!text)throw fail('The answer was cut off. Try a narrower question.',spent);
log.push(...r.add);return{text,looked,...spent}}
throw fail('This took too many lookups. Try a narrower question.',{cost,tokens})};
// Whose key is this? Stops a key from being sent to the wrong company.
const owner=key=>Object.keys(LIST).find(k=>LIST[k].looks?.test(key));
return{LIST,ask,models,owner,pause}})();
