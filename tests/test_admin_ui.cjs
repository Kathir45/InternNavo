// Tests actual admin and verification render functions with current and legacy API payloads.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(require('node:path').join(__dirname,'../public/app.js'),'utf8');
const stripped=source.replace(/\(async\(\)=>\{try\{const \[c,m\].*?\}\)\(\);/s,'');
let payload={},requested=[];const sandbox={location:{pathname:'/admin',search:''},URLSearchParams,document:{addEventListener(){}},fetch:async(url)=>{requested.push(url);return {ok:true,json:async()=>payload}},console};vm.createContext(sandbox);vm.runInContext(stripped,sandbox);
(async()=>{
 const render=async(tab,data)=>{payload=data;return vm.runInContext(`user={role:'admin'};tab='${tab}';admin()`,sandbox)};
 for(const t of ['settings','emails'])assert.match(await render(t,{}),/missing the current admin API fields/);
 assert.match(await render('settings',{automation:{AUTO_APPROVE_APPLICATIONS:true,AUTO_APPROVE_TASKS:false}}),/name="AUTO_APPROVE_APPLICATIONS" checked/);
 assert.match(await render('emails',{emails:[],mailEnabled:false}),/No internship emails yet/);assert.equal(requested.at(-1),'/api/admin/emails');assert.match(await render('settings',{automation:{AUTO_APPROVE_APPLICATIONS:true,AUTO_APPROVE_TASKS:false}}),/Save settings/);assert.equal(requested.at(-1),'/api/admin/settings');
 assert.match(await render('emails',{emails:[{kind:'application_approved',status:'failed',recipient:'sample@example.test',attempts:1,id:1}],mailEnabled:true}),/Retry email/);
 payload={status:'valid',id:'CLY-example',student:'Sample',program:'Web',issuer:'internforu',issued:'2026-01-01',started:'2025-12-01'};assert.match(await vm.runInContext("route='/verify/CLY-example';verify()",sandbox),/\/api\/verify\/CLY-example\/download/);
 payload.status='revoked';assert.doesNotMatch(await vm.runInContext('verify()',sandbox),/Download certificate \(PDF\)/);
 const sample={submissions:[{id:1,user_id:11,name:'Same Name',email:'one@example.test',program:'web',enrollment:21,task:0,status:'pending',repo:'https://github.com/one/project',description:'description'},{id:2,user_id:12,name:'Same Name',email:'two@example.test',program:'web',enrollment:22,task:0,status:'pending',repo:'https://github.com/two/project',description:'description'}]};
 const groups=await render('reviews',sample);assert.match(groups,/review-student-11/);assert.match(groups,/review-student-12/);assert.match(groups,/review-enrollment-21/);assert.match(groups,/Recheck repository/);assert.doesNotMatch(groups,/<details[^>]* open/);
 assert.match(await render('emails',{emails:[{kind:'application_approved',status:'pending',recipient:'sample@example.test',attempts:1,id:1,last_error:'Brevo HTTP 401'}],mailEnabled:true}),/Brevo HTTP 401/);
 vm.runInContext(`config=normalizeConfig({programs:[{id:'genai',title:'Generative AI & RAG',tag:'Data & AI',skills:['RAG'],tasks:['Build retrieval']}],skills:['RAG'],resources:{RAG:[{title:'RAG documentation',url:'https://example.test/rag',type:'Documentation'}]},fee:0});user=null`,sandbox);
 assert.match(vm.runInContext("detail(program('genai'))",sandbox),/RAG documentation/);
 assert.match(vm.runInContext('home()',sandbox),/1 learning domains/);
 assert.match(vm.runInContext('home()',sandbox),/1 project briefs/);
 assert.match(vm.runInContext("enrollment({id:42,program:'genai',status:'pending',submissions:[]})",sandbox),/RAG documentation/);
 vm.runInContext("setSession({user:{role:'student'},enrollments:[{program:'genai',status:'approved'}]})",sandbox);
 assert.match(vm.runInContext("card(program('genai'))",sandbox),/Enrolled/);
 assert.match(vm.runInContext("detail(program('genai'))",sandbox),/Enrolled/);
 assert.doesNotMatch(vm.runInContext("detail(program('genai'))",sandbox),/Apply for internship/);
 vm.runInContext("setSession({user:null,enrollments:[]})",sandbox);
 assert.doesNotMatch(vm.runInContext("card(program('genai'))",sandbox),/Enrolled/);
 console.log('Admin, grouping, verification and catalogue UI regression checks passed');
})().catch(e=>{console.error(e);process.exitCode=1});
