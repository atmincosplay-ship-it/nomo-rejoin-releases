import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {withAccountCleanup} from './account_cleanup.mjs';
const db = new DatabaseSync(':memory:');
db.exec(readFileSync(new URL('account_cleanup.sql',import.meta.url),'utf8'));
const env = {NOMO_CLEANUP_SECRET:'test',CLEANUP_DB:{prepare(sql){
  const stmt = db.prepare(sql);
  return {first:()=>stmt.get(),bind:(...args)=>({run:()=>({meta:stmt.run(...args)})})};
}}};
const worker = withAccountCleanup({fetch:()=>Response.json({accounts:[{user_id:'123'}]})});
const url='https://test.invalid/accounts';
const write=(revision, entries, secret='test')=>worker.fetch(new Request(url+'/cleanup',{
  method:'POST',headers:{'X-Nomo-Secret':secret},body:JSON.stringify({revision,entries})}),env);
assert.equal((await write(0,{},'bad')).status,403);
assert.equal((await write(0,{bad:0})).status,400);
assert.equal((await write(0,{123:0})).status,200);
assert.equal((await write(0,{})).status,409);
const read=async()=> (await worker.fetch(new Request(url),env)).json();
assert.deepEqual((await read()).cleanup,{revision:1,entries:{123:0}});
assert.equal((await write(1,{})).status,200);
assert.deepEqual((await read()).cleanup,{revision:2,entries:{}});
