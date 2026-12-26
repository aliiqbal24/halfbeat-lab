'use strict'
const $=id=>document.getElementById(id)
const D=recordings, bases=D.cases.filter(f=>f.kind==='end')
let rows=[],selected,ctx,playing=[],ticket=0,frame,anchor=0,duration=0
const plain=(id,v)=>{$(id).textContent=v}
const voice={af_heart:'Voice 1',am_michael:'Voice 2',bf_emma:'Voice 3'}
for(const f of bases)$('sample').add(new Option(f.base+' · '+f.start+' / '+voice[f.voice],f.base))
for(const name of Object.keys(D.models))$('model').add(new Option('Whisper '+name,name))
function selection(){
 const kind=$('kind').value
 $('gap').disabled=kind==='end'
 return rows.find(r=>r.id===$('sample').value+'-'+kind&&r.gap===(kind==='end'?0:+$('gap').value))
}
function choose(r){
 $('kind').value=r.kind;$('sample').value=r.base
 if(r.gap)$('gap').value=r.gap
 render()
 document.querySelector('.panel').scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})
}
function render(){
 stop()
 $('sweep').value=$('wait').value
 const vad=$('detection').value==='vad', t=+$('wait').value
 rows=Turns.evaluate(D.models[$('model').value].map((r,i)=>vad?{...r,...D.vad[i]}:r),D.cases,t)
 const r=selected=selection(), a=D.audio[r.base].seconds, b=D.audio[r.id]?.seconds||0
 duration=a+r.gap/1000+b
 anchor=r.early?(r.edge??a)+t/1000:duration+t/1000
 const ok=r.grade==='right'
 document.querySelector('.panel').classList.toggle('ok',ok)
 plain('line1',r.first);plain('line2',r.second)
 plain('grade',ok?'Correct action':r.grade==='wrong'?'Wrong booking':r.grade==='review'?'Needs review':'False hold')
 plain('action',r.action==='hold'?'No booking':r.action==='review'?'Ask again':'Book '+r.action)
 plain('compare',r.expected==='hold'?'Caller cancelled':'Caller wanted '+r.expected)
 plain('time',t.toLocaleString('en-US')+' ms')
 plain('threshold',t+' ms rule')
 plain('modelLabel','Whisper '+$('model').value+' heard')
 plain('heard',r.text||'No transcript')
 plain('timing',r.gap?(vad?'Detected ':'Inserted ')+(r.quiet??r.gap)+' ms of silence':'No second phrase')
 plain('mark',r.early?'Acts too soon':'Act here')
 if(r.early&&r.kind==='affirm')plain('mark','Early action')
 plain('shift',r.early?'Wait longer →':t===500?'Try 200 ms →':'Reset to 500 ms')
 const stat=Turns.tally(rows)
 for(let k of ['wrong','right'])plain(k,stat[k]+' / '+stat.n)
 plain('review',stat.review+' / '+stat.blocked)
 plain('cost',(t>500?'+':'')+(t-500)+' ms')
 plain('receipt',JSON.stringify({model:$('model').value,measurement:$('detection').value,actionTimeSeconds:+anchor.toFixed(3),...r},null,2))
 const miss=rows.find(x=>x.grade!=='right')
 $('failure').disabled=!miss
 plain('failure',miss?'Inspect a miss ↑':'All cases passed')
 $('failure').onclick=()=>{if(miss)choose(miss)}
 draw();updateGrid()
}
function draw(){
 const c=$('wave'), w=c.clientWidth,h=c.clientHeight,s=Math.min(2,window.devicePixelRatio)
 if(!w)return
 c.width=w*s;c.height=h*s
 const g=c.getContext('2d');g.scale(s,s)
 const r=selected,f=D.audio[r.base],e=D.audio[r.id],span=duration+1.9
 const y=h*.55,px=t=>t/span*w
 g.font='11px P, monospace';g.fillStyle='#abc1b3'
 for(let i=0;i<span;i+=.2){
   const x=px(i),whole=Math.abs(i-Math.round(i))<.01
   g.fillRect(x,h-9,1,whole?8:3)
   if(whole&&x<w-18)g.fillText(Math.round(i)+'s',x+3,h-7)
 }
 g.fillStyle='#587768';g.fillRect(0,y,w,1)
 if(e){
   g.fillStyle='#e4f3e608';g.fillRect(px(f.seconds),h*.19,px(r.gap/1000),h*.69)
 }
 function paint(d,start,col){
   const size=w>700?4:2.6
   for(let x=0;x<px(d.seconds);x+=size){
     const k=Math.floor(x/px(d.seconds)*d.env.length),v=d.env.slice(k,k+Math.ceil(size/px(d.seconds)*d.env.length))
     const ht=h*.58*Math.pow(Math.max(0,...v)/100,.65)
     g.fillStyle=col;g.fillRect(px(start)+x,y-ht/2,size*.58,Math.max(2,ht))
   }
 }
 paint(f,0,'#baeac4')
 if(e)paint(e,f.seconds+r.gap/1000,r.early?'#ff8860':'#baeac4')
 $('edge').style.left=px(anchor)+'px';$('mark').style.left=Math.min(w-55,Math.max(55,px(anchor)))+'px'
}
function updateGrid(){
 const out=$('heat')
 if(!out.childElementCount){
   out.className='grid'
   function item(cls,txt,n=1){
     const v=document.createElement('span');v.textContent=txt;v.className=cls;v.style.gridColumn='span '+n;out.append(v)
   }
   item('head','ID');for(const word of ['Corrected','Cancelled','Unchanged'])item('head',word,4);item('head','End')
   item('head','ms');for(let i=0;i<3;i++)for(const g of [250,550,900,1450])item('head',g);item('head','–')
   rows.forEach((r,i)=>{
     if(i%13===0)item('rowname',r.base)
     const b=document.createElement('button')
     b.onclick=()=>choose(rows[i]);out.append(b)
   })
 }
 out.querySelectorAll('button').forEach((b,i)=>{
   const r=rows[i];b.className=r.grade;b.setAttribute('aria-pressed',String(r===selected))
   b.title=[r.base,r.kind,r.gap+' ms',r.grade].join(' · ');b.setAttribute('aria-label',b.title)
   b.textContent=r.grade==='right'?'·':r.grade==='wrong'?'×':'◇'
 })
}
function stop(){
 ticket++;for(const name of ['play','clip'])$(name).setAttribute('aria-pressed','false');cancelAnimationFrame(frame)
 for(const s of playing){try{s.stop()}catch{}}
 playing=[];$('playhead').hidden=true;plain('play','▶  Hear the call');plain('clip','Hear agent input')
}
async function listen(id){
 const active=$(id).getAttribute('aria-pressed')==='true'&&playing.length>0
 stop();if(active)return
 const epoch=ticket,r=selected
 try{
   ctx??=new AudioContext()
   await ctx.resume()
   const names=[r.base];if(r.second&&(id==='play'||!r.early))names.push(r.id)
   const clips=await Promise.all(names.map(async n=>ctx.decodeAudioData(await (await fetch('audio/'+n+'.wav')).arrayBuffer())))
   if(epoch!==ticket)return
   const zero=ctx.currentTime+.06
   for(const [i,buf] of clips.entries()){
     const s=ctx.createBufferSource();s.buffer=buf;s.connect(ctx.destination)
     s.start(zero+(i?clips[0].duration+r.gap/1000:0));playing.push(s)
   }
   for(const n of ['play','clip'])$(n).setAttribute('aria-pressed',String(id===n))
   plain(id,'■  Stop replay');$('playhead').hidden=false
   const end=id==='clip'&&r.early?anchor:Math.max(duration,anchor)
   function tick(){
     if(epoch!==ticket)return
     const current=Math.max(0,ctx.currentTime-zero)
     $('playhead').style.left=current/(duration+1.9)*100+'%'
     if(current>end)return stop()
     frame=requestAnimationFrame(tick)
   }tick()
 }catch(e){stop();plain('timing','Audio unavailable. Serve this folder over HTTP.')}
}
$('shift').onclick=()=>{$('wait').value=selected.early?Math.max(1100,Math.ceil(((selected.quiet??selected.gap)+1)/50)*50):selected.limit===500?200:500;render()}
for(const id of ['sample','gap','kind','model','detection'])$(id).onchange=render
$('wait').oninput=render
for(const id of ['play','clip'])$(id).onclick=()=>listen(id)
$('export').onclick=()=>{
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify({model:$('model').value,mode:$('detection').value,results:Turns.tally(rows),rows},null,2)],{type:'application/json'}))
 a.download='halfbeat-'+selected.limit+'ms.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
render();new ResizeObserver(draw).observe($('track'))
$('sweep').oninput=()=>{$('wait').value=$('sweep').value;render()}
const film=$('film'), video=film.querySelector('video')
$('watch').onclick=()=>{stop();film.showModal();video.play().catch(()=>{})}
$('dismiss').onclick=()=>film.close()
film.onclose=()=>video.pause()
