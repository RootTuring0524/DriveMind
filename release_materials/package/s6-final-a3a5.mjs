// Offline A3 calculation and A5 archived CI check. No new live or Mock service calls.
import fs from 'node:fs'
import assert from 'node:assert/strict'
const load = (name) => JSON.parse(fs.readFileSync(new URL('../../handover/evidence/'+name, import.meta.url),'utf8'))
const a=load('s6-final-a3-latencies.json')
const x=[...a.latencies_ms].sort((a,b)=>a-b)
assert.equal(x.length,6)
assert.ok(x.every(n=>Number.isFinite(n)&&n>0))
const mean=x.reduce((a,b)=>a+b,0)/x.length
const median=(x[2]+x[3])/2
assert.equal(Math.round(mean),a.computed.mean)
assert.equal(Math.round(median),a.computed.p50)
assert.equal(x.at(-1),a.computed.max)
const ci=load('s6-final-a5-ci.json')
assert.equal(ci.run_id,47654682061)
assert.equal(ci.cases.length,10)
assert.ok(ci.cases.every(t=>t.status==='passed'))
console.log(JSON.stringify({scope:'archived evidence verification only',a3:{samples:x,mean,median,rounded_median:Math.round(median),max:x.at(-1)},a5:{linux_chromium_mock:'10/10 archived CI',windows_full_regression:'not run',windows_live_poi:'two reference checks reported separately'}},null,2))
