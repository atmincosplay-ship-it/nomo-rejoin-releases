// Wrap the authenticated registry and cleanup adapter. D1 only stores UID and dates for history.
const now = () => Math.floor(Date.now()/1000);
const epoch = value => {
  const n = Number(value);
  const s = Math.floor(n >= 1e12 ? n/1000 : n);
  return s > 0 && s <= now() ? s : 0;
};
const uidOf = r => String(r?.user_id || r?.userId || '');
const valid = id => /^[1-9]\d{0,19}$/.test(id);

async function config(req, env, pandora=false) {
  const table=pandora?'pandora_versions':'exo_versions';
  const headers = {'Cache-Control':'no-store','Access-Control-Allow-Origin':'*',
    'Access-Control-Allow-Headers':'Content-Type,X-Nomo-Publish',
    'Access-Control-Allow-Methods':'POST,OPTIONS'};
  const reply = (data,status=200) => Response.json(data,{status,headers});
  if(req.method==='OPTIONS') return new Response(null,{status:204,headers});
  const write=req.method==='POST';
  if(!write && req.method!=='GET') return reply({ok:false},405);
  const secret=write ? env.NOMO_PUBLISH_SECRET : env.NOMO_CLEANUP_SECRET;
  if(!secret || req.headers.get(write?'X-Nomo-Publish':'X-Nomo-Secret')!==secret)
    return reply({ok:false},403);
  const db=env.CLEANUP_DB;
  if(write){
    const archive=(await req.json().catch(()=>null))?.archive;
    if(pandora){
      if(typeof archive!=='string'||archive.length>400000) return reply({ok:false},400);
      try{
        const doc=JSON.parse(archive,(k,v)=>{
          if(/key|webhook|discord|secret|password|cookie|license|paste config|^selectedPets$|^_ts$|^Dropdown_Core Team_Core Team Pets$/i.test(k))
            throw Error();
          return v;
        });
        const names=['ui_lib','config','farm_config','garden_config','growth_config','inventory_config','pet_config','shop_config'];
        if(doc.format!=='pandora-hatch-config'||doc.v!==1||Object.keys(doc).length!==3||
           Object.keys(doc.files).length!==names.length||!names.every(name=>{
             const v=doc.files[name+'.json'];
             return v && typeof v==='object' && !Array.isArray(v) && Object.keys(v).length;
           })) throw Error();
      }catch{return reply({ok:false},400);}
    }else if(typeof archive!=='string'||archive.length>1400000||!archive.startsWith('UEsDB')||
        !/^[A-Za-z0-9+/]+=*$/.test(archive)) return reply({ok:false},400);
    const [result]=await db.batch([
      db.prepare(`INSERT INTO ${table}(published,archive) VALUES(?,?)`).bind(now(),archive),
      db.prepare(`DELETE FROM ${table} WHERE version NOT IN (SELECT version FROM ${table} ORDER BY version DESC LIMIT 5)`)
    ]);
    return reply({ok:true,version:result.meta.last_row_id});
  }
  const version=new URL(req.url).searchParams.get('version');
  const row=await (version===null ?
    db.prepare(`SELECT * FROM ${table} ORDER BY version DESC LIMIT 1`) :
    db.prepare(`SELECT * FROM ${table} WHERE version=?`).bind(version)).first();
  return row ? reply({ok:true,...row}) : reply({ok:false,error:'Version unavailable'},404);
}

async function history(db,rows) {
  const accounts=rows.filter(r=>valid(uidOf(r))).map(r=>[uidOf(r),Math.max(...[
    'last_online','last_online_at','last_online_ms','last_online_at_ms',
    'last_seen_at','last_seen_at_ms','last_active_at'
  ].map(k=>epoch(r[k])))]);
  const ids=JSON.stringify(accounts);
  const [,result]=await db.batch([
    db.prepare(`INSERT INTO nomo_activity(uid,first_observed,last_online)
      SELECT json_extract(value,'$[0]'),?,json_extract(value,'$[1]') FROM json_each(?) WHERE true
      ON CONFLICT(uid) DO UPDATE SET last_online=excluded.last_online
      WHERE excluded.last_online>last_online`).bind(now(),ids),
    db.prepare("SELECT * FROM nomo_activity WHERE uid IN (SELECT json_extract(value,'$[0]') FROM json_each(?))").bind(ids)
  ]);
  const dates=new Map(result.results.map(r=>[r.uid,r]));
  for(const row of rows){
    const d=dates.get(uidOf(row));
    if(d) Object.assign(row,{first_observed:d.first_observed,last_reported:d.last_reported,last_online:d.last_online});
  }
}

export function withCloudSync(original){
  return {...original,async fetch(req,env,ctx){
    const path=new URL(req.url).pathname;
    if(path==='/pandora/config') return config(req,env,true);
    if(path==='/exo/config') return config(req,env);
    const report=path==='/hatcher/update' && req.method==='POST';
    const payload=report ? await req.clone().json().catch(()=>null) : null;
    const res=await original.fetch(req,env,ctx);
    if(!res.ok) return res;
    if(report && valid(uidOf(payload)) && payload.enabled!==false && payload.role!=='booster'){
      const body=await res.clone().json().catch(()=>null);
      if(body && body.ok!==false){
        const save=env.CLEANUP_DB.prepare(`INSERT INTO nomo_activity(uid,first_observed,last_reported,last_online)
          VALUES(?,?,?,?) ON CONFLICT(uid) DO UPDATE SET last_reported=max(last_reported,excluded.last_reported),
          last_online=max(last_online,excluded.last_online)`).bind(uidOf(payload),now(),now(),
            payload.job_id ? epoch(payload.state_ts) : 0).run();
        ctx.waitUntil(save);
      }
    }
    if(path!=='/accounts'||req.method!=='GET') return res;
    const data=await res.clone().json();
    if(!Array.isArray(data.accounts)) return res;
    await history(env.CLEANUP_DB,data.accounts);
    const headers=new Headers(res.headers);
    for(const key of ['content-length','content-encoding','etag'])headers.delete(key);
    headers.set('Cache-Control','no-store');
    return Response.json(data,{headers});
  }};
}
