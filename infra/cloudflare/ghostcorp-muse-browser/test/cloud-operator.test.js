import test from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import worker from '../src/index.js';
import { BrowserSessionGate } from '../src/browser-session.js';

const TOKEN='owner-token-that-is-at-least-32-characters-long';
const VAULT=Buffer.from(webcrypto.getRandomValues(new Uint8Array(32))).toString('base64');

class KV {
  constructor(){this.map=new Map();}
  async put(k,v){this.map.set(k,v);}
  async get(k){return this.map.get(k)??null;}
  async delete(k){this.map.delete(k);}
  async list({prefix=''}){return {keys:[...this.map.keys()].filter(k=>k.startsWith(prefix)).map(name=>({name}))};}
}
function makeWorker(){
  const credentials=new KV(), calls=[];
  const gate={idFromName:()=> 'owner-browser',get:()=>({fetch:async req=>{
    const url=new URL(req.url);const body=await req.json();calls.push({path:url.pathname,body});
    if(url.pathname.endsWith('/view'))return Response.json({live_view_url:'https://live.browser.run/private'});
    return Response.json({status:body.mode==='signup'?'ready_for_user_review':'login_form_submitted',session_id:'test-session',origin:body.origin,page_url:body.url,password_returned:false});
  }})};
  return {credentials,calls,env:{CREDENTIALS:credentials,BROWSER_GATE:gate,VAULT_ENCRYPTION_KEY:VAULT,MUSE_BROWSER_OPERATOR_TOKEN:TOKEN}};
}
function request(path,{method='GET',body,token=TOKEN}={}){
  const headers=new Headers();if(token)headers.set('X-Muse-Browser-Operator-Key',token);
  if(body!==undefined)headers.set('content-type','application/json');
  return new Request('https://worker.test'+path,{method,headers,body:body===undefined?undefined:JSON.stringify(body)});
}
test('password generation stores ciphertext and never returns credentials',async()=>{
  const {env,credentials}=makeWorker();
  const response=await worker.fetch(request('/api/muse/v1/credentials/generate',{method:'POST',body:{origin:'https://example.com',label:'Example',username:'owner@example.com'}}),env);
  assert.equal(response.status,201);
  const result=await response.json();assert.equal(result.password_saved,true);
  assert.equal('password' in result,false);assert.equal('username' in result,false);
  const [stored]=[...credentials.map.values()];assert.ok(stored);
  assert.equal(stored.includes('owner@example.com'),false);
});
test('rejects a different site origin before calling the browser',async()=>{
  const {env,calls}=makeWorker();
  const created=await worker.fetch(request('/api/muse/v1/credentials/generate',{method:'POST',body:{origin:'https://example.com',label:'Example',username:'owner@example.com'}}),env);
  const {id}=await created.json();
  const response=await worker.fetch(request('/api/muse/v1/browser/signup',{method:'POST',body:{credential_id:id,url:'https://attacker.test/login'}}),env);
  assert.equal(response.status,400);assert.equal(calls.length,0);
});
test('login submission requires explicit confirmation',async()=>{
  const {env,calls}=makeWorker();
  const created=await worker.fetch(request('/api/muse/v1/credentials/generate',{method:'POST',body:{origin:'https://example.com',label:'Example',username:'owner@example.com'}}),env);
  const {id}=await created.json();
  const rejected=await worker.fetch(request('/api/muse/v1/browser/login',{method:'POST',body:{credential_id:id,url:'https://example.com/login'}}),env);
  assert.equal(rejected.status,400);assert.equal(calls.length,0);
  const accepted=await worker.fetch(request('/api/muse/v1/browser/login',{method:'POST',body:{credential_id:id,url:'https://example.com/login',confirm_submit:true}}),env);
  assert.equal(accepted.status,200);assert.equal(calls.length,1);assert.equal(calls[0].body.mode,'login');
});
test('unauthenticated requests cannot inspect the vault',async()=>{
  const {env,credentials}=makeWorker();
  const response=await worker.fetch(request('/api/muse/v1/credentials',{token:'wrong'}),env);
  assert.equal(response.status,401);assert.equal(credentials.map.size,0);
});
class Storage{
  constructor(){this.map=new Map();this.alarm=null;}
  async get(k){return this.map.get(k);}
  async put(k,v){this.map.set(k,structuredClone(v));}
  async delete(k){this.map.delete(k);}
  async setAlarm(n){this.alarm=n;}
  async deleteAlarm(){this.alarm=null;}
  async transaction(fn){return fn({get:async k=>this.map.get(k),put:async(k,v)=>this.map.set(k,structuredClone(v)),delete:async k=>this.map.delete(k)});}
}
function post(path,body={}){return new Request('https://gate/'+path,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});}
function makeGate(){
  const storage=new Storage(),calls={launch:0,script:[],views:0,closed:[]};
  const browser={
    async launch(opts){calls.launch++;calls.options=opts;return {sessionId:'session-123',targets:[{type:'page',id:'page123'}]};},
    async script(code,opts){calls.script.push(code);return Response.json({success:true,result:{pageTitle:'Example',pageUrl:'https://example.com/signup?token=private',usernameFieldFound:true,passwordFieldCount:2,submitted:false,verificationRequired:false,captchaDetected:false}});},
    async getLiveView(){calls.views++;return {devtoolsFrontendUrl:'https://live.browser.run/private'};},
    async closeSession(id){calls.closed.push(id);}
  };
  return {gate:new BrowserSessionGate({storage},{BROWSER:browser}),storage,calls};
}
test('hosted session fills signup but never returns a Live View bearer URL to Muse',async()=>{
  const {gate,calls}=makeGate();
  const response=await gate.fetch(post('start',{mode:'signup',origin:'https://example.com',url:'https://example.com/signup',username:'owner@example.com',password:'Long-password-for-test-123!'}));
  const result=await response.json();
  assert.equal(response.status,200);assert.equal(result.status,'ready_for_user_review');
  assert.equal(result.page_url,'https://example.com/signup');assert.equal(result.password_returned,false);
  assert.equal('live_view_url' in result,false);assert.equal(calls.views,0);
  assert.deepEqual(calls.options.guardrails.allowedDomains,['example.com','*.example.com']);
  assert.match(calls.script[0],/p.mode==="login"/);
  const view=await gate.fetch(post('view'));assert.equal((await view.json()).live_view_url,'https://live.browser.run/private');
  assert.equal(calls.views,1);
});
test('session concurrency and daily reserved budget are enforced',async()=>{
  const {gate,calls,storage}=makeGate();
  const body={mode:'signup',origin:'https://example.com',url:'https://example.com/signup',username:'owner@example.com',password:'Long-password-for-test-123!'};
  for(let i=0;i<3;i++){const start=await gate.fetch(post('start',body));assert.equal(start.status,200);const {session_id}=await start.json();assert.equal((await gate.fetch(post('close',{session_id}))).status,200);}
  assert.equal((await gate.fetch(post('start',body))).status,429);
  assert.equal(calls.launch,3);assert.equal((await storage.get('dailyUsage')).used_ms,540000);
});
