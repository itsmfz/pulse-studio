import React, {useState,useLayoutEffect,useRef,useMemo} from "react"
import {gridAt} from "./prep"
import {Minus,Plus,ScanLine} from "lucide-react"
import {Button} from "@/components/ui/button"
import {Switch} from "@/components/ui/switch"

export const clamp=(x,min,max)=>Math.max(min,Math.min(max,x))
export function stamp(t=0,precise=true){
  const n=Math.round(Math.max(t,0))
  return String(Math.floor(n/60000)).padStart(2,"0")+":"+String(Math.floor(n/1000)%60).padStart(2,"0")+
    (precise?"."+String(n%1000).padStart(3,"0"):"")
}
export function tint(c){
  return ({cc0000:"#ff6473","00cc66":"#40deb0","0066ff":"#639fff",ff8800:"#ff994f",ffdd00:"#ffd260",bb44ff:"#bb8aff"})[c] || "#"+c
}

function Paint({data,lo,span,total,mini=false,grid}){
  const el=useRef(null)
  useLayoutEffect(()=>{
    function paint(){
      const canvas=el.current,w=canvas.clientWidth,h=canvas.clientHeight
      if(!w||!h)return
      const ratio=window.devicePixelRatio
      canvas.width=Math.round(w*ratio); canvas.height=Math.round(h*ratio)
      const ctx=canvas.getContext("2d")
      ctx.scale(ratio,ratio)
      const mid=mini?h*.5:h*.535
      if(!mini){
        ctx.font="10px 'JetBrains Mono', monospace"
        const edges=[0,...(grid.segments||[]),total]
        for(let m=0;m<edges.length-1;m++){
        const from=Math.max(lo,edges[m]),until=Math.min(lo+span,edges[m+1])
        if(until<=from)continue
        const local=gridAt(grid,from)
        const bar=4*local.beat
        const gap=bar*w/span
        let step=bar
        while(step*w/span<10)step*=2
        const anchor=local.anchor
        for(let j=Math.ceil((from-anchor)/step);j*step+anchor<until;j++){
          const x=Math.round((j*step+anchor-lo)*w/span)
          ctx.fillStyle=j%4===0?"#ffffff14":"#ffffff08"
          ctx.fillRect(x,0,1,h-22)
          if(gap>75){
            ctx.fillStyle="#ffffff06"
            for(let k=1;k<4;k++)ctx.fillRect(x+gap*k/4,0,1,h-22)
          }
        }
        }
        const tick=[1,2,5,10,15,20,30,45,60,90,120,180,300,600,1200,3600].find(t=>t*1000*w/span>68)*1000||span
        for(let t=Math.ceil(lo/tick)*tick;t<lo+span;t+=tick){
          const x=(t-lo)*w/span
          ctx.fillStyle="#9b9fa8"
          if(x<w-39)ctx.fillText(stamp(t,false),x+5,h-6)
        }
      }
      const frames=data.length/4
      const stride=mini?1:2
      const pos=x=>Math.max(0,Math.floor((lo+x/w*span)/total*frames))
      for(let x=0;x<w;x+=stride){
        const a=pos(x),b=Math.min(frames,Math.max(a+1,pos(x+stride)))
        let peak=0,sum=0,bass=0,mids=0,top=0
        for(let i=a;i<b;i++){
          peak=Math.max(peak,data[i*4])
          sum+=data[i*4];bass+=data[i*4+1];mids+=data[i*4+2];top+=data[i*4+3]
        }
        if(b<=a)continue
        const n=b-a
        const y=Math.max(.6,(mini?.48:.355)*h*(.48*peak+.52*sum/n)/255)
        if(mini){
          ctx.fillStyle="#757c8a";ctx.fillRect(x,mid-y,1,2*y)
        }else{
          const rgb=[bass,mids,top].map(v=>Math.min(255,Math.round(44+v/n*1.45)))
          ctx.fillStyle="rgb("+rgb.join(",")+")"
          ctx.fillRect(x,mid-y,1.55,y)
          ctx.fillStyle="rgba("+rgb.join(",")+",.68)"
          ctx.fillRect(x,mid,1.55,y*.85)
        }
      }
    }
    const observer=new ResizeObserver(paint)
    observer.observe(el.current);paint()
    return ()=>observer.disconnect()
  },[data,lo,span,total,mini,grid])
  return <canvas ref={el}/>
}
export default function Wave({row,total,ms,select,seek,place,snap,setSnap,pad,onGrid}){
  const [zoom,setZoom]=useState(1), [origin,setOrigin]=useState(0)
  const [drag,setDrag]=useState(null)
  const data=useMemo(()=>Uint8Array.from(atob(row.wave),c=>c.charCodeAt(0)),[row.wave])
  const grid=useMemo(()=>({anchor:row.anchor,bpm:row.bpm,phase:row.phase,segments:row.segments}),[row.anchor,row.bpm,row.phase,row.segments])
  const span=total/zoom
  const lo=clamp(origin,0,total-span)
  const left=t=>((t-lo)/span*100)+"%"
  const frac=e=>{const b=e.currentTarget.getBoundingClientRect();return clamp((e.clientX-b.left)/b.width,0,1)}
  function changeZoom(z,p=.5){
    const next=clamp(z,1,64)
    const focus=p===.5?ms:lo+p*span
    setOrigin(clamp(focus-p*total/next,0,total-total/next))
    setZoom(next)
  }
  useLayoutEffect(()=>{
    if(ms<lo||ms>lo+span)setOrigin(clamp(ms-.2*span,0,total-span))
  },[ms])
  function scrub(e){
    const t=clamp(Math.round(lo+span*frac(e)),0,total-1)
    if(drag)setDrag({...drag,ms:t,moved:drag.moved||Math.abs(e.clientX-drag.x)>3})
    else seek(t)
  }
  const mini=e=>seek(clamp(Math.round(frac(e)*total),0,total-1))
  return <>
    <div className="waveTools">
      <span className="groupLabel" title="Red bass · Green mids · Blue highs">RGB</span>
      <span className="source">{row.source.startsWith("Serato")?"Serato grid":row.source==='Manual guide'?"Manual guide":"Audio analysis"}</span>
      <Button size="xs" variant="ghost" onClick={onGrid}>Edit grid</Button>
      <div className="spacer"/>
      <label className="snap"><Switch checked={snap&&row.anchor!=null} onCheckedChange={setSnap} disabled={row.anchor==null} aria-label="Snap to beat"/>Snap to beat</label>
      <i className="vline"/>
      <Button size="icon-xs" variant="ghost" title="Zoom out" disabled={zoom===1} onClick={()=>changeZoom(zoom/2)}><Minus/></Button>
      <button className="zoom" title="Reset zoom" onClick={()=>changeZoom(1)}>{zoom}×</button>
      <Button size="icon-xs" variant="ghost" title="Zoom in" disabled={zoom===64} onClick={()=>changeZoom(zoom*2)}><Plus/></Button>
      <Button size="icon-xs" variant="ghost" title="Fit track" onClick={()=>changeZoom(1)}><ScanLine/></Button>
    </div>
    <div className="plot" onWheel={e=>changeZoom(e.deltaY<0?zoom*2:zoom/2,frac(e))}
      onPointerDown={e=>{
        if(e.button!==0)return
        e.currentTarget.setPointerCapture(e.pointerId)
        const flag=e.target.closest("[data-pad]")
        if(flag){
          const id=Number(flag.dataset.pad)
          select(id)
          setDrag({id,ms:row.cues.find(q=>q.pad===id).ms,x:e.clientX})
        }else scrub(e)
      }}
      onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId)&&e.buttons===1)scrub(e)}}
      onPointerUp={()=>{if(drag?.moved)place(drag.id,drag.ms);setDrag(null)}} onPointerCancel={()=>setDrag(null)}>
      <Paint {...{data,lo,span,total,grid}}/>
      {row.existing_serato_cues?.filter(c=>c.ms>=lo&&c.ms<=lo+span).map(c=><span key={c.pad} className="seratoFlag" style={{left:left(c.ms)}}>S{c.pad}</span>)}
      {row.cues.map(c=>{
        const time=drag?.id===c.pad?drag.ms:c.ms
        if(time<lo||time>lo+span)return null
        return <div key={c.pad} className={"flag "+(pad===c.pad?"active":"")} style={{left:left(time),"--ink":tint(c.color)}}>
          <b data-pad={c.pad} title={c.name+" · "+stamp(time)} style={{left:time>lo+span*.97?-21:0}}>{c.pad}</b>
        </div>
      })}
      <div className="cursor" style={{left:left(ms)}}/>
    </div>
    <div className="overview" onPointerDown={e=>{e.currentTarget.setPointerCapture(e.pointerId);mini(e)}}
      onPointerMove={e=>{if(e.buttons===1&&e.currentTarget.hasPointerCapture(e.pointerId))mini(e)}}>
      <Paint data={data} lo={0} span={total} total={total} mini/>
      {row.cues.map(q=><i key={q.pad} style={{left:q.ms/total*100+"%",background:tint(q.color)}}/>)}
      {zoom>1&&<div className="range" style={{left:lo/total*100+"%",width:100/zoom+"%"}}/>}
      <i style={{left:ms/total*100+"%",background:"white"}}/>
    </div>
  </>
}
