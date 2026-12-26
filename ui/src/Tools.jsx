import React,{useEffect,useRef,useState} from "react"
import {gridAt,snapTime,suggestions,buildSet} from "./prep"
import {stamp,tint} from "./Wave"
import {Button} from "@/components/ui/button"
import {Dialog,DialogContent,DialogHeader,DialogTitle,DialogDescription} from "@/components/ui/dialog"

export function Metadata({track,close,send}){
  const [rating,setRating]=useState(track.rating),[tags,setTags]=useState(track.tags)
  return <Dialog open onOpenChange={close}><DialogContent><DialogHeader><DialogTitle>Track details</DialogTitle>
    <DialogDescription>{track.artist} · {track.title}</DialogDescription></DialogHeader>
    <div className="stars">{[1,2,3,4,5].map(n=><button key={n} aria-label={n+" stars"} onClick={()=>setRating(n===rating?0:n)}>{rating>=n?"★":"☆"}</button>)}</div>
    <label>Local tags<input className="tagInput" maxLength={160} value={tags} onChange={e=>setTags(e.target.value)}/></label>
    <Button onClick={()=>{send("metadata",{index:track.i,rating,tags});close()}}>Save details</Button>
  </DialogContent></Dialog>
}

function useClick(time,row,enabled,volume){
  const audio=useRef(null),last=useRef(-1)
  useEffect(()=>()=>{audio.current?.close()},[])
  useEffect(()=>{
    if(!enabled||!time.playing){last.current=-1;return}
    const {anchor,beat}=gridAt(row,time.ms)
    const n=Math.round((time.ms-anchor)/beat)
    const at=anchor+n*beat
    if(Math.abs(at-time.ms)>80||Math.abs(at-last.current)<100&&last.current!==-1)return
    last.current=at
    const ctx=audio.current??=new AudioContext()
    const t=ctx.currentTime+Math.max(0,at-time.ms)/1000
    const osc=ctx.createOscillator(),gain=ctx.createGain()
    osc.frequency.value=n%4===0?1400:900
    gain.gain.setValueAtTime(.2*volume,t)
    gain.gain.exponentialRampToValueAtTime(.0001,t+.035)
    osc.connect(gain).connect(ctx.destination)
    osc.start(t);osc.stop(t+.04)
  },[time,enabled,volume])
}

export function Practice({row,index,time,pad,items,send,edit,seek}){
  const [click,setClick]=useState(false)
  const loop=time.loop||0
  const points=row.segments
  useClick(time,row,click,time.volume??.57)
  const choices=suggestions(row,pad,items)
  const [choice,setChoice]=useState(0)
  const selected=choices[choice]||choices[0]
  const start=snapTime(row,time.ms)
  const {beat}=gridAt(row,start)
  const offsets=row.offsets.map(Math.abs)
  function repeat(n){
    send("loop",{index,beats:n,start,end:start+beat*n})
  }
  return <>
    <div className="stripe">{row.cues.map((c,i)=><button key={c.pad} style={{left:100*c.ms/(row.duration*1000)+"%",width:100*((row.cues[i+1]?.ms??row.duration*1000)-c.ms)/(row.duration*1000)+"%",color:tint(c.color)}} title={c.name} onClick={()=>seek(c.ms)}>{c.name}</button>)}</div>
    <div className="kit"><span>Loop</span>{[4,8,16,32].map(n=><button key={n} aria-pressed={loop===n} disabled={loop!==n&&(start<0||start+n*beat>row.duration*1000)} onClick={()=>repeat(n===loop?0:n)}>{n}</button>)}
      <button aria-pressed={click} onClick={()=>setClick(!click)}>Metronome</button>
      <details><summary>Tempo map · {points.length}</summary>
        <div>Mark consecutive phrase downbeats to follow tempo changes. Pulse estimates whole bars between marks. Local guide only.</div>
        <button onClick={()=>send("segments",{index,points:[...points,time.ms]})}>Mark here</button>
        {points.map(p=><button key={p} title="Remove downbeat" onClick={()=>send("segments",{index,points:points.filter(t=>t!==p)})}>{stamp(p)} ×</button>)}
      </details>
      <span className="spacer"/><span>{row.profileUsed} · {offsets.length?"Peak drift "+Math.max(...offsets)+" ms":"Drift unknown"}</span>
    </div>
    {selected&&<div className="kit"><span>Pad {pad}</span>
      <select aria-label="Alternative cue" value={choices.indexOf(selected)} onChange={e=>setChoice(+e.target.value)}>
        {choices.map(({ms,label},i)=><option key={ms} value={i}>{label} · {stamp(ms)}</option>)}
      </select>
      <button onClick={()=>seek(selected.ms)}>Seek</button>
      <button onClick={()=>edit({pad,ms:selected.ms})}>Use suggestion</button></div>}
  </>
}

export function SetBuilder({list,pairs,index,send}){
  const order=React.useMemo(()=>buildSet(list,pairs,index),[list,pairs,index])
  return <details className="setPlan"><summary>Auto Set Builder · {list.length} tracks</summary>
    <p>Starts with the selected track if included. Amber gaps need a manual transition. Bars show relative energy.</p>
    {order.map((r,i)=>{
      const prev=order[i-1]
      const pair=pairs.find(p=>p.out_index===prev?.i&&p.in_index===r.i)
      return <div key={r.id}><b>{i+1}</b><span className="truncate">{r.title}</span>
        <span className={prev&&!pair?"warnIcon":""}>{!prev?"Start":pair?pair.bars+" bars":"Manual"}</span>
        <meter min="0" max="100" value={r.energy}/>{r.energy}</div>
    })}
    <Button disabled={!order.length} size="sm" onClick={()=>send("interchange",{indices:order.map(r=>r.i)})}>Export set · M3U8 + XML</Button>
  </details>
}

export function Stacked({a,b,pair}){
  return <div className="stacked">{[[a,pair.start_ms,pair.end_ms],[b,pair.launch_ms,pair.drop_ms]].map(([r,start,end],j)=>{
    const slice=r.peaks.slice(Math.floor(start/(r.duration*1000)*r.peaks.length),Math.ceil(end/(r.duration*1000)*r.peaks.length))
    return <svg key={j} role="img" aria-label={r.title+" overlap"} viewBox={"0 0 "+slice.length+" 256"} preserveAspectRatio="none">
      {slice.map((n,i)=><rect key={i} x={i} y={(256-n)/2} width=".91" height={n} fill={j?"#70b6ff":"#c1fa63"}/>)}
    </svg>
  })}</div>
}
