const {test}=require('node:test'),assert=require('node:assert/strict')
const {intent,decide,evaluate,tally}=require('../engine.js')
const cases=require('../fixtures.json')
test('last named weekday wins, but a veto stops the action',()=>{
 assert.equal(intent('Tuesday. Thursday instead.'),'Thursday')
 assert.equal(intent('Wait, cancel Tuesday.'),'hold')
 assert.equal(intent('do not book Friday.'),'hold')
 assert.equal(intent('Can you help?'),'review')
})
test('at equality the timer wins',()=>{
 const r={gap:900,prefix:'Tuesday.',full:'Tuesday. Thursday instead.'}
 assert.equal(decide(r,900).action,'Tuesday')
 assert.equal(decide(r,901).action,'Thursday')
})
test('parser never sees labels',()=>{
 assert.deepEqual(decide({gap:100,prefix:'Tuesday',full:'Monday',expected:'Tuesday'},500),{early:false,text:'Monday',action:'Monday'})
})
for(const model of ['tiny.en','small.en'])test(model+' receipt consistency',()=>{
 const R=require('../'+model+'.json')
 assert.equal(new Set(R.map(r=>r.id+':'+r.gap)).size,234)
 const base=evaluate(R,cases,500)
 const held=evaluate(R,cases,1600)
 assert.equal(held.filter(r=>r.early).length,0)
 assert.equal(base.filter(r=>r.early).length,162)
 assert.equal(base.filter(r=>r.kind==='end').length,18)
 for(const r of held)assert.ok(r.expected&&r.full)
 for(const limit of [200,500,950,1600]){
    const s=tally(evaluate(R,cases,limit))
    assert.equal(s.n,s.right+s.review+s.wrong+s.blocked)
    console.log(model,limit,s)
 }
})
const {score,reference,audio}=require('./replay.cjs')
const vad=require('../vad.json')
test('score the same benchmark using only final decisions',()=>{
 for(const model of ['tiny.en','small.en']){
  assert.equal(score(reference(model,500)).totals.wrong,108)
  assert.equal(score(reference(model,1100)).totals.wrong,36)
  assert.deepEqual(score(reference(model,1750)).totals,{right:234,wrong:0,review:0,blocked:0,n:234})
 }
})
test('incomplete, duplicated, invalid decisions cannot improve a score',()=>{
 const answers=reference('tiny.en',500)
 assert.throws(()=>score(answers.slice(1)))
 assert.throws(()=>score(answers.map(()=>answers[0])))
 assert.throws(()=>score(answers.map((r,i)=>i?r:{...r,action:'book'})))
})
test('the exported controlled gap is exactly 900 ms of zeros',()=>{
 const a=audio(vad[2]),first=audio(vad[12])
 assert.equal(a.readUInt32LE(4),a.length-8)
 assert.equal(a.readUInt32LE(40),a.length-44)
 assert.deepEqual(a.subarray(44,first.length),first.subarray(44))
 assert.ok(a.subarray(first.length,first.length+900*32).every(x=>!x))
})
test('detector receipts join by recording and injected gap, with no missing gaps',()=>{
 for(const [i,r] of require('../small.en.json').entries()){
  const v=vad[i]
  assert.equal(v.id,r.id);assert.equal(v.gap,r.gap)
  assert.ok(v.gap===0?v.quiet===0:v.quiet>0)
 }
})
