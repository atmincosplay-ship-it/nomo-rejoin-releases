import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
import {withCloudSync} from './cloud_sync.mjs';
const {chromium}=createRequire(import.meta.url)('playwright');
const db=new DatabaseSync(':memory:');
db.exec(readFileSync('cloud_sync.sql','utf8'));
const env={NOMO_CLEANUP_SECRET:'read',NOMO_PUBLISH_SECRET:'write',CLEANUP_DB:{
  prepare(sql){
    const s=db.prepare(sql);
    return {bind(...a){this.args=a;return this},args:[],
      first(){return s.get(...this.args)},run(){return {meta:{last_row_id:s.run(...this.args).lastInsertRowid}}},
      execute(){return sql.startsWith('SELECT')?{results:s.all(...this.args)}:this.run()}};
  },batch:steps=>steps.map(s=>s.execute())
}};
const worker=withCloudSync({fetch:()=>Response.json({ok:true,accounts:[{user_id:'12'}]})});
const call=(path,opts)=>worker.fetch(new Request('https://test.invalid'+path,opts),env,{waitUntil(){}});
const account=async()=> (await (await call('/accounts')).json()).accounts[0];
assert.ok((await account()).first_observed);
for(const state_ts of [1700000000,1600000000]){
  await call('/hatcher/update',{method:'POST',body:JSON.stringify({user_id:'12',job_id:'job',state_ts})});
}
assert.equal((await account()).last_online,1700000000);
assert.equal((await call('/exo/config')).status,403);
assert.equal((await call('/exo/config',{method:'POST',headers:{'X-Nomo-Publish':'read'}})).status,403);
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium'});
try{
  const p=await browser.newPage();
  p.on('dialog',d=>d.accept());
  await p.route('**/*',async r=>{
    const req=r.request();
    if(req.url()==='https://test.invalid/')return r.fulfill({path:'GAG_Workspace_V9_29.html',contentType:'text/html'});
    if(req.url().startsWith('https://test.invalid/accounts?')){
      const role=new URL(req.url()).searchParams.get('role');
      return r.fulfill({json:{accounts:[{role,username:'test_'+role,user_id:role==='market'?'123':'456'}]}});
    }
    if(req.url()==='https://test.invalid/pandora/config'){
      const res=await call('/pandora/config',{method:req.method(),headers:req.headers(),body:req.postData()});
      return r.fulfill({status:res.status,body:await res.text(),contentType:'application/json'});
    }
    if(req.url()!=='https://test.invalid/exo/config')return r.abort();
    const res=await call('/exo/config',{method:req.method(),headers:req.headers(),body:req.postData()});
    await r.fulfill({status:res.status,body:await res.text(),contentType:'application/json'});
  });
  await p.goto('https://test.invalid/');
  await p.locator('#uidFile1').setInputFiles({name:'file1.json',mimeType:'application/json',buffer:Buffer.from('{"sell_pets":{"Egg":{"Pet":true}}}')});
  const status=await p.evaluate(async()=>{
    document.querySelector('#registryHost').value=location.origin;
    document.querySelector('#publishKey').value='write';
    document.querySelector('#registryHost').dispatchEvent(new Event('input'));
    document.querySelector('#publishKey').value='write';
    document.querySelector('#rememberPublish').click();
    await publishMaster(document.createElement('button'));
    return document.querySelector('#publishStatus').textContent;
  });
  assert.match(status,/Published v1/);
  const files=Object.fromEntries(['ui_lib','config','farm_config','garden_config','growth_config','inventory_config','pet_config','shop_config'].map(n=>[n+'.json',{enabled:true,userKey:'private'}]));
  const preset={format:'pandora-hatch-config',v:1,files};
  assert.equal((await call('/pandora/config')).status,403);
  assert.equal((await call('/pandora/config',{method:'POST',headers:{'X-Nomo-Publish':'write'},body:JSON.stringify({archive:JSON.stringify(preset)})})).status,400);
  const published=await p.evaluate(async doc=>{
    document.querySelector('#pandoraPreset').value=JSON.stringify(doc);
    await publishMaster(document.createElement('button'),true);
    return document.querySelector('#pandoraStatus').textContent;
  },preset);
  assert.match(published,/Published v1 .*12/);
  const result=await (await call('/pandora/config?version=1',{headers:{'X-Nomo-Secret':'read'}})).json();
  assert.deepEqual(JSON.parse(result.archive).files['config.json'],{enabled:true});
  const restore=()=>p.evaluate(()=>{const host=document.querySelector("#registryHost");host.value=location.origin;host.dispatchEvent(new Event("input"));return document.querySelector("#publishKey").value});
  await p.reload();
  assert.equal(await p.locator("#publishKey").inputValue(),"");
  assert.equal(await restore(),"write");
  await p.evaluate(async()=>{
    document.querySelector('#registryPass').value='read';
    document.querySelector('#rememberRegistry').click();
    await readRegistry();
  });
  await p.reload();
  assert.equal(await p.locator('#registryPass').inputValue(),'');
  assert.equal(await restore(),'write');
  assert.equal(await p.locator('#registryPass').inputValue(),'read');
  await p.evaluate(()=>document.querySelector('#rememberRegistry').click());
  await p.reload();
  assert.equal(await restore(),'write');
  assert.equal(await p.locator('#registryPass').inputValue(),'');
  await p.evaluate(()=>document.querySelector("#rememberPublish").click());
  await p.reload();
  assert.equal(await restore(),"");
  const opts={headers:{'X-Nomo-Secret':'read'}};
  const data=await (await call('/exo/config',opts)).json();
  execFileSync('python3',['-c',`
import sys,json,nomo_rejoin_dev as app
data=json.load(sys.stdin)
app.cloudflare_request=lambda *args:(data,None)
rev,m=app._pull_exo_config({'cloudflare_worker_url':'https://test.invalid'},'1')
assert rev==1 and m['parsed']['file1_default.json']['sell_pets']['Egg']['Pet']
assert app._account_advice({'first_observed':app.now()-31*86400})==(0,'unreported 31d',0)
`],{input:JSON.stringify(data)});
  for(let i=0;i<5;i++)await call('/exo/config',{method:'POST',headers:{'X-Nomo-Publish':'write'},body:JSON.stringify(data)});
  assert.equal((await call('/exo/config?version=1',opts)).status,404);
  assert.equal((await (await call('/exo/config?version=3',opts)).json()).version,3);
}finally{await browser.close()}
