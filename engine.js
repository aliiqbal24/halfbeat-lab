/* Same module in the lab and Node. No knowledge of expected answers here. */
(function(global){
 function intent(text){
   const s=text.toLowerCase().replace(/[^a-z]+/g,' ');
   if(/\b(cancel|forget|never ?mind|hold off|do not|don t|wait)\b/.test(s))return 'hold'
   const day=s.match(/\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b/g)?.at(-1)
   return day?day[0].toUpperCase()+day.slice(1):'review'
 }
 function decide({gap,prefix,full,quiet=gap},limit){
   const early=quiet>0&&quiet>=limit
   const text=early?prefix:full
   return {early,text,action:intent(text)}
 }
 function evaluate(receipts,fixtures,limit){
  const cases=new Map(fixtures.map(f=>[f.id,f]))
  return receipts.map(r=>{
    const f=cases.get(r.id), d=decide(r,limit)
    const grade=d.action==='review'?'review':d.action===f.expected?'right':d.action==='hold'?'blocked':'wrong'
    return {...f,...r,...d,grade,limit}
  })
 }
 function tally(rows){
   const count=g=>rows.filter(r=>r.grade===g).length
   return {right:count('right'),wrong:count('wrong'),blocked:count('blocked'),review:count('review'),n:rows.length}
 }
 const api={intent,decide,evaluate,tally}
 if(typeof module!=='undefined')module.exports=api;else global.Turns=api
})(globalThis)
