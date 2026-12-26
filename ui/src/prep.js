export function library(items,crate,query,sort){
  const counts=new Map()
  for(const r of items)counts.set(r.fingerprint,(counts.get(r.fingerprint)||0)+1)
  const ids=crate?.tracks && new Set(crate.tracks)
  const list=items.map((r,i)=>({...r,i,duplicate:counts.get(r.fingerprint)>1}))
    .filter(r=>!crate|| (ids?ids.has(r.id):smart(r,crate.rule)))
    .filter(r=>[r.artist,r.title,r.tags,r.key].join(" ").toLowerCase().includes(query.trim().toLowerCase()))
  if(sort)list.sort((a,b)=>sort==="key"?a.key.localeCompare(b.key,undefined,{numeric:true}):
    (["confidence","energy","rating"].includes(sort)?-1:1)*((a[sort]??-1)-(b[sort]??-1)))
  return list
}
function smart(r,rule){
  if(rule==="duplicates")return r.duplicate
  if(rule==="favorites")return r.rating>=4
  if(rule==="peak")return r.energy>=65
  if(rule==="uncertain")return (r.confidence??0)<65
  return false
}
export function nextTrack(list,index){
  const start=list.findIndex(r=>r.i===index)+1
  return [...list.slice(start),...list.slice(0,start)].find(r=>r.i!==index&&r.eligible&&!r.saved_to_file&&r.state!=="Review")?.i??-1
}

export function buildSet(list,pairs,index){
  const remaining=new Map(list.map(r=>[r.i,r]))
  const order=[]
  const outgoing=new Map()
  for(const p of pairs){
    if(!outgoing.has(p.out_index))outgoing.set(p.out_index,[])
    outgoing.get(p.out_index).push(p)
  }
  let next=remaining.get(index)
  while(remaining.size){
    if(!next)next=[...remaining.values()].reduce((a,b)=>a.energy<=b.energy?a:b)
    remaining.delete(next.i)
    order.push(next)
    const target=next.energy+3
    const choices=(outgoing.get(next.i)||[]).filter(p=>remaining.has(p.in_index))
    const cost=p=>Math.abs(remaining.get(p.in_index).energy-target)+Math.abs(p.tempo_change)*3+
      (p.blend.risk==="Low signal"?0:20)+(p.bass.length?4:0)
    choices.sort((a,b)=>cost(a)-cost(b))
    next=remaining.get(choices[0]?.in_index)
  }
  return order
}

// Each anchor starts a downbeat. Infer the nearest whole number of bars between anchors.
export function gridAt(row,ms){
  const points=row.segments||[]
  const i=points.findIndex(p=>p>ms)
  const anchor=i===0?points[0]:points[i<0?points.length-1:i-1]
  const beat=60000/row.bpm
  if(anchor==null)return {anchor:(row.anchor??0)+(row.phase%4||0)*beat,beat}
  const gap=points[i]-anchor
  return {anchor,beat:i>0?gap/(4*Math.max(1,Math.round(gap/(4*beat)))):beat}
}
export function snapTime(row,ms){
  const {anchor,beat}=gridAt(row,ms)
  return Math.round(anchor+Math.round((ms-anchor)/beat)*beat)
}
export function suggestions(row,pad,items){
  const cue=row.cues.find(c=>c.pad===pad)
  const original=row.base.find(c=>c.pad===pad)
  const choices=[]
  const add=(ms,label)=>{
    ms=Math.round(ms)
    if(ms>=0&&ms<row.duration*1000&&Math.abs(ms-(cue?.ms??-50))>=10&&!choices.some(x=>Math.abs(x.ms-ms)<10))
      choices.push({ms,label})
  }
  const offsets=items.filter(r=>r.id!==row.id&&r.state!=="Review").flatMap(r=>r.edited||[])
    .filter(c=>c.pad===pad&&Math.abs(c.offset)<=128).map(c=>c.offset).sort((a,b)=>a-b)
  if(original&&offsets.length>=3){
    const median=offsets[Math.floor(offsets.length/2)]
    if(offsets.filter(n=>Math.abs(n-median)<.25).length>=offsets.length*.6)
      add(original.ms+median*60000/row.bpm,"Personal · "+median.toFixed(1)+" beats")
  }
  if(original)add(original.ms,"Detected")
  if([3,6].includes(pad)){
    const drop=row.cues.find(c=>c.pad===pad+1)
    if(drop)for(const n of [8,16,32])add(drop.ms-n*240000/row.bpm,n+" bars before drop")
  }
  if([3,4,6,7].includes(pad)){
    const center=cue?.ms??row.duration*(pad<5?300:700)
    for(const q of row.sections.filter(q=>/rises|enters|build/i.test(q.change))
      .sort((a,b)=>Math.abs(a.ms-center)-Math.abs(b.ms-center)))add(q.ms,q.change)
  }
  return choices.slice(0,4)
}
