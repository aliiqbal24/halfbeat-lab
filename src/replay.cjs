#!/usr/bin/env node
/* Reference benchmark and portable black-box scorecard. Uses only Node core. */
const fs=require('node:fs'),p=require('node:path'),{decide,tally}=require('../engine.js')
const entries=require('../fixtures.json'),voice=require('../vad.json')
const days=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
function load(name){
 const clip=fs.readFileSync(p.join(__dirname,'../audio',name+'.wav'))
 if(clip.toString('ascii',36,40)!=='data'||clip.readUInt32LE(24)!==16000||clip.readUInt16LE(22)!==1||clip.readUInt16LE(34)!==16)throw Error('Expected mono 16k PCM16')
 return clip
}
function audio(r){
 const f=entries.find(e=>e.id===r.id),first=load(f.base)
 if(!r.gap)return first
 const second=load(f.id)
 const wav=Buffer.concat([first,Buffer.alloc(r.gap*32),second.subarray(44)])
 wav.writeUInt32LE(wav.length-8,4);wav.writeUInt32LE(wav.length-44,40)
 return wav
}
function emit(folder){
 fs.mkdirSync(folder,{recursive:false})
 // Neutral filenames avoid handing the tested agent the expected disposition.
 const list=voice.map((r,i)=>{
   const path='clip-'+String(i+1).padStart(3,'0')+'.wav'
   fs.writeFileSync(p.join(folder,path),audio(r))
   return {path}
 })
 fs.writeFileSync(p.join(folder,'manifest.json'),JSON.stringify(list,null,2)+'\n')
}
function score(data){
 const wanted=voice.map((r,i)=>({name:'clip-'+String(i+1).padStart(3,'0')+'.wav',target:entries.find(e=>e.id===r.id).expected}))
 if(!Array.isArray(data)||data.length!==wanted.length)throw Error('Expected one prediction for each of the 234 calls.')
 const answers=new Map(data.map(d=>[d.path,d.action]))
 const scored=wanted.map(({name,target})=>{
   const result=answers.get(name)
   if(![...days,'hold','review'].includes(result))throw Error('Missing or invalid action for '+name)
   const grade=result==='review'?'review':result===target?'right':result==='hold'?'blocked':'wrong'
   return {name,target,result,grade}
 })
 return {totals:tally(scored),exceptions:scored.filter(x=>x.grade!=='right')}
}
function reference(model,limit){
 if(!['tiny.en','small.en'].includes(model)||!Number.isFinite(limit)||limit<1)throw Error('Use tiny.en or small.en with a positive millisecond threshold')
 return require('../'+model+'.json').map((r,i)=>({path:'clip-'+String(i+1).padStart(3,'0')+'.wav',action:decide({...r,...voice[i]},limit).action}))
}
if(require.main===module){
 const [op,arg,b]=process.argv.slice(2)
 if(op==='emit')emit(arg)
 else if(op==='score')console.log(JSON.stringify(score(JSON.parse(fs.readFileSync(arg,'utf8'))),null,2))
 else if(op==='reference')console.log(JSON.stringify(reference(arg,Number(b)),null,2))
 else {console.error('Use emit NEW_DIRECTORY, reference tiny.en 500, or score predictions.json');process.exitCode=1}
}
module.exports={score,reference,audio}
