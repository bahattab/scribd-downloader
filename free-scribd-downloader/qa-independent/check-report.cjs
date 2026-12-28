const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('web/app.js','utf8');
const start=source.indexOf('Object.assign(en,{contentQaExport:');
const end=source.indexOf('const contentNames=',start);
assert(start>=0&&end>start);
let cards=[],captured;
const button={disabled:true};
const ctx=vm.createContext({en:{},ar:{},$:()=>button,$$:()=>cards,Date,
  api:async()=>({version:'0.6.16'}),navigator:{platform:'Win32'},
  Blob,URL:{createObjectURL:(b)=>(captured=b,'blob:test'),revokeObjectURL:()=>{}},
  document:{createElement:()=>({click:()=>{}})},setTimeout:()=>{},toast:()=>{},t:x=>x});
vm.runInContext(source.slice(start,end),ctx);
const req={platform:'scribd',query:'Research Process',visibleChrome:true,index:false};
const raw={platforms:[{platform:'scribd',results:[{id:'scribd:493650750',title:'Research Process',url:'https://www.scribd.com/document/493650750/Research-Process',provider:'official',availability:'unverified'}],officialStatus:'results',browserStatus:'returned',browserMode:'visible-chrome',browserEvidence:{chrome:true,headless:false,visibleWindowObserved:true,navigationStarted:true},indexStatus:'disabled',indexAttempts:[],warnings:[]}]};
cards=[{querySelector:s=>s.includes('strong')?{textContent:raw.platforms[0].results[0].title}:{getAttribute:()=>raw.platforms[0].results[0].url}}];
ctx.saveQaObservation({...req,query:'private query'},raw);
ctx.saveQaObservation({...req,index:true},raw);
assert.equal(button.disabled,true);
ctx.saveQaObservation(req,raw);
assert.equal(button.disabled,false);
(async()=>{await button.onclick();const out=JSON.parse(await captured.text());
assert.equal(out.search.length,1);assert.equal(out.search[0].renderedExactMetadata,true);
assert.equal(out.search[0].browserEvidence.headless,false);assert.equal(out.releaseApproval,false);
assert.equal(out.platformCaptureVerified,false);assert(!JSON.stringify(out).includes('private query'));
console.log('Independent QA report projection: PASS (synthetic UI fixture, no live site access).');})().catch(e=>{console.error(e);process.exitCode=1});
