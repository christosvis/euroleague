// Run by tests/test_matchday.py with Node: reads {data, calls} and prints what each lookup returns.
const fs=require('fs'),Ask=new Function(fs.readFileSync(__dirname+'/../pages/ask.js','utf8')+';return Ask')(),{data,calls}=JSON.parse(fs.readFileSync(0,'utf8'));
console.log(JSON.stringify(calls.map(([name,input])=>{try{return Ask.run(data,name,input)}catch(e){return{error:e.message}}})));
