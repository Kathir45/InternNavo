const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(require('node:path').join(__dirname,'../public/app.js'),'utf8').replace(/\(async\(\)=>\{try\{const \[c,m\].*?\}\)\(\);/s,'');
const payload={enrollments:[{id:42,program:'web',status:'approved',eligible:true,paid:true,submissions:[],payments:[]},{id:43,program:'python',status:'approved',eligible:false,paid:true,submissions:[],payments:[]}],certificates:[],progress:[]};
const sandbox={location:{pathname:'/dashboard',search:'?tab=internships&enrollment=42'},URLSearchParams,document:{addEventListener(){}},fetch:async()=>({ok:true,json:async()=>payload})};vm.createContext(sandbox);vm.runInContext(source,sandbox);
(async()=>{
 vm.runInContext(`config=normalizeConfig({autoTasks:true,programs:[{id:'web',title:'Web Development',tasks:['Landing page']},{id:'python',title:'Python Programming',tasks:['Python project']}]});user={name:'Student'};`,sandbox);
 let html=await vm.runInContext('dashboard()',sandbox);assert.match(html,/Web Development/);assert.doesNotMatch(html,/Python Programming/);assert.match(html,/w3_RCT0O1oM/);assert.match(html,/GitHub file upload tutorial/);assert.match(html,/72 hours/);assert.match(html,/Change repository visibility/);
 sandbox.location.search='?tab=certificates&enrollment=42';html=await vm.runInContext("tab='certificates';dashboard()",sandbox);assert.match(html,/Claim certificate/);assert.doesNotMatch(html,/Python Programming/);
 payload.certificates.push({id:'IFU-abc',enrollment:42,program:'Web Development',status:'valid',issued:'2026-01-01'});html=await vm.runInContext('dashboard()',sandbox);assert.match(html,/\/api\/certificate\/IFU-abc/);assert.doesNotMatch(html,/Claim certificate/);
 sandbox.location.search='?tab=certificates&enrollment=999';assert.match(await vm.runInContext('dashboard()',sandbox),/No matching certificates/);
 sandbox.location.search='?next='+encodeURIComponent('/dashboard?tab=certificates&enrollment=42');assert.equal(vm.runInContext('loginDestination()',sandbox),'/dashboard?tab=certificates&enrollment=42');
 sandbox.location.search='?next='+encodeURIComponent('https://attacker.example');assert.equal(vm.runInContext('loginDestination()',sandbox),'/dashboard');
 console.log('Submission instructions, review window, certificate deep links and safe login redirect passed');
})().catch(e=>{console.error(e);process.exitCode=1});
