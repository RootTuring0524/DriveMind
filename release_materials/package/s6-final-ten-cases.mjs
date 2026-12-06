// Offline verification of the original sanitized extract; no browser, API, or paid calls.
// Historical live runner is retained in ZCode commit ce1156d. Never infer live pass from UI text alone.
import fs from 'node:fs'
import assert from 'node:assert/strict'
const file = process.argv[2] || new URL('../../handover/evidence/s6-final-f1-f10-ledger.json', import.meta.url)
const { turns } = JSON.parse(fs.readFileSync(file, 'utf8'))
assert.equal(turns.length, 10)
assert.deepEqual(turns.map(t=>t.case), Array.from({length:10},(_,i)=>'F'+(i+1)))
const [a,b,c,d,e,f,g,h,i,j] = turns
const tools = (t, expected) => assert.deepEqual(t.tools_succeeded, expected)
tools(a,['temperature_set']); assert.equal(a.vehicle_after.temperature_c,23)
tools(b,['climate_mode']); assert.equal(b.vehicle_after.climate,'fan')
tools(c,[]); assert.equal(c.status,'clarify'); assert.match(c.reply,/城市|位置/)
tools(d,['temperature_set','volume_set','music_playback']); assert.equal(d.vehicle_after.temperature_c,24); assert.equal(d.vehicle_after.volume,50); assert.equal(d.vehicle_after.playing,true)
tools(e,['weather_lookup','volume_set']); assert.equal(e.status,'partial'); assert.equal(e.condition_unverified,true); assert.deepEqual(e.tools_skipped,['climate_mode']); assert.equal(e.vehicle_after.climate,d.vehicle_after.climate); assert.equal(e.vehicle_after.volume,40)
tools(f,['temperature_set']); assert.equal(f.vehicle_after.temperature_c,e.vehicle_after.temperature_c+2); assert.equal(f.llm_calls,0)
tools(g,[]); assert.match(g.reply,/第 5 轮从 50% 调到 40%/)
tools(h,['vehicle_recovery']); assert.equal(h.vehicle_after.temperature_c,e.vehicle_after.temperature_c)
tools(i,['vehicle_recovery']); assert.equal(i.vehicle_after.temperature_c,f.vehicle_after.temperature_c)
tools(j,[]); assert.equal(j.vehicle_after.temperature_c,i.vehicle_after.temperature_c); assert.match(j.reply,/不需要执行|无需再调整/)
for (const t of turns) { assert.equal(t.error,null); for (const k of ['llm_calls','input_tokens','output_tokens']) assert.ok(Number.isInteger(t[k])&&t[k]>=0) }
const totals = Object.fromEntries(['llm_calls','input_tokens','output_tokens'].map(k=>[k,turns.reduce((s,t)=>s+t[k],0)]))
console.log(JSON.stringify({scope:'offline semantic checks of sanitized extract only; F3 clarification and F5 partial preserved; F10 no write but initial target already equal',checks:10,totals,estimate_cny:(totals.input_tokens*2.22+totals.output_tokens*8.88)/1e6},null,2))
