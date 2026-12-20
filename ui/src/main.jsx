import React, {useState,useRef,useEffect} from "react"
import {createRoot} from "react-dom/client"
import {Activity, AudioLines, ArrowRight, Check, CircleAlert, ChevronDown, ChevronLeft, ChevronRight, Disc3, Download, Ellipsis, FileAudio, FolderOpen, FolderPlus, Headphones, Keyboard, Library, LoaderCircle, Minus, Square, Copy, Pause, Pencil, Play, Plus, RotateCcw, Search, SkipBack, Trash2, Undo2, Volume2, VolumeX, X, ArrowRightLeft, ListMusic, CheckCheck, FileCheck2, HardDrive} from "lucide-react"
import {Button} from "@/components/ui/button"
import {Badge} from "@/components/ui/badge"
import {Input} from "@/components/ui/input"
import {Tabs,TabsList,TabsTrigger} from "@/components/ui/tabs"
import {Slider} from "@/components/ui/slider"
import {Dialog,DialogContent,DialogHeader,DialogTitle,DialogDescription,DialogFooter} from "@/components/ui/dialog"
import {DropdownMenu as Menu, DropdownMenuTrigger as Trigger, DropdownMenuContent as Pop, DropdownMenuItem as Item, DropdownMenuSeparator as Line} from "@/components/ui/dropdown-menu"
import {TooltipProvider,Tooltip,TooltipTrigger,TooltipContent} from "@/components/ui/tooltip"
import Wave,{stamp,tint,clamp} from "./Wave"
import "./theme.css"

const roles=["IN","BASS IN","BUILD 1","DROP 1","BREAK","BUILD 2","DROP 2","OUT"]
const colors=["cc0000","00cc66","0066ff","ff8800","ffdd00","bb44ff","ff62ac","30d8ec"]
let bridge
const send=(op,params={})=>bridge?.command(JSON.stringify({op,...params}))
const textBpm=n=>Number(n.toFixed(1))
function Cover({r}){
  return r.art?<img className="cover" alt="" src={r.art}/>:<div className="cover placeholder" style={{"--tone":(r.title.charCodeAt(0)*9+r.title.length*30)%360}}><Disc3/></div>
}
function Add(){
  return <Menu><Trigger asChild><Button variant="outline"><Plus/>Add music<ChevronDown className="size-3.5"/></Button></Trigger>
    <Pop align="end"><Item onSelect={()=>send("files")}><FileAudio/>Add MP3 files</Item><Item onSelect={()=>send("folder")}><FolderPlus/>Add folder and subfolders</Item></Pop></Menu>
}
function Icon({title,children,...props}){
  return <Tooltip><TooltipTrigger asChild><Button variant="ghost" size="icon-sm" aria-label={title} {...props}>{children}</Button></TooltipTrigger><TooltipContent>{title}</TooltipContent></Tooltip>
}
function LibraryPane({items,index,pick,search,scan,crates,report,onReport}){
  const [query,setQuery]=useState(""),[filter,setFilter]=useState("All")
  const [crate,setCrate]=useState(""),[creating,setCreating]=useState(false),[renaming,setRenaming]=useState(null),[name,setName]=useState(""),[deleting,setDeleting]=useState(null)
  const selected=crates.find(c=>c.id===crate)
  const list=items.map((r,i)=>({...r,i})).filter(r=>(!selected||selected.tracks.includes(r.id))&&(filter==="All"||(filter==="To save"?r.state!=="Review"&&!r.saved_to_file:filter==="Saved"?r.state!=="Review"&&r.saved_to_file:r.state===filter))&&(r.title+" "+r.artist).toLowerCase().includes(query.trim().toLowerCase()))
  return <aside>
    <div className="libraryTop"><div className="flex items-center gap-2"><Library size={18}/><h2>Library</h2><span className="count">{items.length}</span></div>
      <div className="search"><Search/><Input ref={search} aria-label="Search library" placeholder="Search tracks or artists" value={query} onChange={e=>setQuery(e.target.value)}/>
        {query?<button onClick={()=>setQuery("")}><X/></button>:<kbd>Ctrl F</kbd>}</div>
      <Tabs value={filter} onValueChange={setFilter}><TabsList>{["All","To save","Saved","Review"].map(f=><TabsTrigger key={f} value={f}>{f}{f==="Review"&&items.some(r=>r.state===f)&&<b className="amberDot"/>}</TabsTrigger>)}</TabsList></Tabs>
      <div className="queueSummary">{items.filter(r=>r.state!=="Review"&&!r.saved_to_file).length} to save · {items.filter(r=>r.state!=="Review"&&r.saved_to_file).length} saved · {items.filter(r=>r.state==="Review").length} review</div>
      {report.length>0&&<button className="reportLink" onClick={onReport}><FileCheck2 size={15}/>Import report <span>{report.filter(r=>r.status==='failed'||r.status==='review'||r.status==='cancelled').length} need attention</span></button>}
      <div className="crateHeading"><span>CRATES</span><Button size="icon-xs" variant="ghost" aria-label="Create crate" onClick={()=>setCreating(true)}><Plus/></Button></div>
      <div className="crateList"><button className={!selected?"crateActive":""} onClick={()=>setCrate("")}>All tracks <span>{items.length}</span></button>{crates.map(c=><div className="crateLine" key={c.id}><button className={selected?.id===c.id?"crateActive":""} onClick={()=>setCrate(c.id)}><FolderOpen size={14}/>{c.name}<span>{c.tracks.filter(t=>items.some(r=>r.id===t)).length}</span></button><button aria-label={'Rename '+c.name} onClick={()=>{setName(c.name);setRenaming(c)}}><Pencil size={13}/></button><button aria-label={'Delete '+c.name} onClick={()=>setDeleting(c)}><Trash2 size={13}/></button></div>)}</div>
    </div>
    <div className="tracks">
      {list.map(r=><div className={"track "+(index===r.i?"chosen":"")} key={r.i}>
        <button className="choose" onClick={e=>{if(e.detail<2)pick(r.i)}} onDoubleClick={()=>send("toggle")} title={r.title+" — "+r.artist}>
          <Cover r={r}/><div className="trackText"><strong>{r.title}</strong><span title={r.warnings?.join(' ')}>{filter==='Review'&&r.warnings?.length?r.warnings[0]:r.artist}</span></div>
          <div className="trackState">{r.state==="Review"?<CircleAlert size={15} className="warnIcon"/>:r.saved_to_file?<CheckCheck size={15} aria-label="Cues saved"/>:r.state==="Edited"?<Pencil size={13}/>:index===r.i?<AudioLines size={17}/>:<span>{textBpm(r.bpm)}</span>}</div>
        </button>
        <Menu><Trigger asChild><Button size="icon-xs" variant="ghost" aria-label={"Options for "+r.title} className="trackOpts"><Ellipsis/></Button></Trigger>
          <Pop>{crates.map(c=><Item key={c.id} onSelect={()=>send("crate_track",{index:r.i,id:c.id,add:!c.tracks.includes(r.id)})}><FolderPlus/>{c.tracks.includes(r.id)?"Remove from ":"Add to "}{c.name}</Item>)}{crates.length>0&&<Line/>}<Item onSelect={()=>send("rescan",{index:r.i})}><RotateCcw/>Reanalyze track</Item><Item onSelect={()=>send("reveal",{index:r.i})}><FolderOpen/>Show in folder</Item><Item onSelect={()=>send("remove",{index:r.i})}><Trash2/>Remove from Pulse</Item></Pop></Menu>
      </div>)}
      {!list.length&&<p className="noTracks">{items.length?"No matching tracks":"Your library is empty"}</p>}
    </div>
    <div className="local">{scan.text?<><LoaderCircle className="animate-spin"/><span title={scan.file}>{scan.text}</span><button onClick={()=>send("stop")}>Stop</button></>:<><HardDrive/>Local library<span className="spacer"/><span className="okdot"/>Offline</>}</div>
    <Dialog open={creating} onOpenChange={setCreating}><DialogContent><DialogHeader><DialogTitle>New crate</DialogTitle><DialogDescription>Organize tracks in Pulse. Crates stay on this computer.</DialogDescription></DialogHeader><form onSubmit={e=>{e.preventDefault();send("crate_create",{name});setCreating(false);setName("")}}><Input autoFocus maxLength={60} aria-label="Crate name" value={name} onChange={e=>setName(e.target.value)} placeholder="e.g. Deep house"/><DialogFooter><Button disabled={!name.trim()}>Create crate</Button></DialogFooter></form></DialogContent></Dialog>
    <Dialog open={!!renaming} onOpenChange={open=>{if(!open){setRenaming(null);setName("")}}}><DialogContent><DialogHeader><DialogTitle>Rename crate</DialogTitle><DialogDescription>Choose a new name for this crate.</DialogDescription></DialogHeader><form onSubmit={e=>{e.preventDefault();send("crate_rename",{id:renaming.id,name});setRenaming(null);setName("")}}><Input autoFocus maxLength={60} aria-label="Crate name" value={name} onChange={e=>setName(e.target.value)}/><DialogFooter><Button disabled={!name.trim()}>Save</Button></DialogFooter></form></DialogContent></Dialog>
    <Dialog open={!!deleting} onOpenChange={open=>{if(!open)setDeleting(null)}}><DialogContent><DialogHeader><DialogTitle>Delete {deleting?.name}?</DialogTitle><DialogDescription>Your tracks and cue edits will stay in the library.</DialogDescription></DialogHeader><DialogFooter><Button variant="outline" onClick={()=>setDeleting(null)}>Cancel</Button><Button variant="destructive" onClick={()=>{send("crate_delete",{id:deleting.id});setCrate("");setDeleting(null)}}>Delete crate</Button></DialogFooter></DialogContent></Dialog>
  </aside>
}
function ImportReportDialog({items,scanning,close}){
  const [filter,setFilter]=useState('Attention')
  const retry=items.map((r,i)=>({...r,i})).filter(r=>r.status==='failed'||r.status==='cancelled')
  const visible=items.map((r,i)=>({...r,i})).filter(r=>filter==='All'||['failed','review','cancelled'].includes(r.status))
  const counts=items.reduce((all,r)=>({...all,[r.status]:(all[r.status]||0)+1}),{})
  return <Dialog open onOpenChange={close}><DialogContent className="reportDialog"><DialogHeader><DialogTitle>Import report</DialogTitle><DialogDescription>Results from the latest import stay on this computer.</DialogDescription></DialogHeader>
    <div className="reportSummary"><span>{counts.ready||0} ready</span><span>{counts.review||0} review</span><span>{counts.failed||0} skipped</span><span>{counts.cancelled||0} stopped</span></div>
    <div className="reportActions"><Tabs value={filter} onValueChange={setFilter}><TabsList><TabsTrigger value="Attention">Needs attention</TabsTrigger><TabsTrigger value="All">All tracks</TabsTrigger></TabsList></Tabs><div className="spacer"/><Button size="sm" variant="outline" disabled={!retry.length||scanning} onClick={()=>{send('report_retry',{indices:retry.map(r=>r.i)});close()}}><RotateCcw/>Retry skipped</Button></div>
    <div className="reportItems">{visible.map(r=><div className="reportItem" key={r.i}><div className="reportText"><strong title={r.path}>{r.path.split(/[\\/]/).pop()}</strong><span className={'reportStatus '+r.status}>{({ready:'Ready',review:'Needs review',failed:'Skipped',cancelled:'Stopped',pending:'Waiting',analyzing:'Analyzing'})[r.status]}</span><p title={r.path}>{r.reason||r.path}</p></div>{['ready','review'].includes(r.status)&&<Button size="sm" variant="outline" onClick={()=>{send('report_open',{index:r.i});close()}}>Open</Button>}{['failed','cancelled'].includes(r.status)&&<Button size="sm" variant="ghost" disabled={scanning} onClick={()=>{send('report_retry',{indices:[r.i]});close()}}>Retry</Button>}</div>)}{!visible.length&&<p className="reportEmpty">Nothing needs attention in this import.</p>}</div>
  </DialogContent></Dialog>
}
function Volume(){
  const [vol,set]=useState(.57),last=useRef(.57)
  const update=n=>{if(n)last.current=n;set(n);send("volume",{value:n})}
  return <div className="volume"><Icon title={vol?"Mute":"Unmute"} onClick={()=>update(vol?0:last.current)}>{vol?<Volume2/>:<VolumeX/>}</Icon>
    <Slider aria-label="Volume" min={0} max={1} step={.01} value={[vol]} onValueChange={([v])=>update(v)}/></div>
}
function NameDialog({cue,close,edit}){
  const [name,setName]=useState(cue.name),[color,setColor]=useState(cue.color)
  return <Dialog open onOpenChange={close}><DialogContent className="max-w-sm"><DialogHeader><DialogTitle>Edit hot cue</DialogTitle><DialogDescription>Pad {cue.pad} · {stamp(cue.ms)}</DialogDescription></DialogHeader>
    <form onSubmit={e=>{e.preventDefault();edit({pad:cue.pad,name:name.trim(),color});close()}}>
      <label className="field">Name<Input autoFocus maxLength={32} value={name} onChange={e=>setName(e.target.value)}/></label>
      <div className="field">Color<div className="swatches">{colors.map(c=><button type="button" key={c} aria-label={"Color "+c} style={{background:tint(c)}} onClick={()=>setColor(c)}>{color===c&&<Check/>}</button>)}
      <input type="color" title="Custom color" value={"#"+color} onChange={e=>setColor(e.target.value.slice(1))}/></div></div>
      <DialogFooter><Button type="button" variant="outline" onClick={close}>Cancel</Button><Button disabled={!name.trim()}>Apply</Button></DialogFooter>
    </form></DialogContent></Dialog>
}
function PlayerButton({time,disabled=false}){
  return <Button className="play" aria-label={time.playing?"Pause":"Play"} disabled={disabled} onClick={()=>send("toggle")}>{time.playing?<Pause/>:<Play/>}</Button>
}
function GridDialog({row,index,position,close,onPreview}){
  const [bpm,setBpm]=useState(String(row.bpm)),[anchor,setAnchor]=useState(String(row.anchor??0))
  const taps=useRef([])
  const valid=bpm!==''&&anchor!==''&&Number(bpm)>=60&&Number(bpm)<=220&&Number(anchor)>=0&&Number(anchor)<row.duration*1000
  useEffect(()=>{if(valid)onPreview({bpm:Number(bpm),anchor:Number(anchor)})},[bpm,anchor])
  function tap(){
    const now=performance.now()
    if(taps.current.length&&now-taps.current[taps.current.length-1]>2000)taps.current=[]
    taps.current=[...taps.current.slice(-7),now]
    if(taps.current.length>=3){
      const intervals=taps.current.slice(1).map((t,i)=>t-taps.current[i]).sort((a,b)=>a-b)
      const value=60000/intervals[Math.floor(intervals.length/2)]
      if(value>=60&&value<=220)setBpm(value.toFixed(2))
    }
  }
  const step=valid?60000/Number(bpm):0
  return <Dialog open onOpenChange={close}><DialogContent className="max-w-sm"><DialogHeader><DialogTitle>Edit beatgrid guide</DialogTitle><DialogDescription>Changes are previewed on the waveform and saved locally. Serato's beatgrid and transition analysis are unchanged.</DialogDescription></DialogHeader><form onSubmit={e=>{e.preventDefault();send('review_grid',{index,bpm:Number(bpm),anchor:Number(anchor)});close()}}><label className="field">BPM<div className="gridControls"><Input type="number" step="0.01" min="60" max="220" required value={bpm} onChange={e=>setBpm(e.target.value)}/><Button type="button" variant="outline" onClick={tap}>Tap tempo</Button></div></label><label className="field">Beat position (ms)<div className="gridControls"><Input type="number" step="1" min="0" max={Math.round(row.duration*1000)-1} required value={anchor} onChange={e=>setAnchor(e.target.value)}/><Button type="button" variant="outline" onClick={()=>setAnchor(String(Math.round(position)))}>Use playhead</Button></div></label><div className="gridNudge"><Button type="button" variant="outline" size="sm" disabled={!valid||Number(anchor)-step<0} onClick={()=>setAnchor(String(Math.round(Number(anchor)-step)))}>−1 beat</Button><Button type="button" variant="outline" size="sm" disabled={!valid||Number(anchor)+step>=row.duration*1000} onClick={()=>setAnchor(String(Math.round(Number(anchor)+step)))}>+1 beat</Button><span>Move the guide one beat</span></div><DialogFooter>{row.manual_grid&&<Button type="button" variant="ghost" onClick={()=>{send('grid_reset',{index});close()}}>Reset to detected</Button>}<Button type="button" variant="outline" onClick={close}>Cancel</Button><Button disabled={!valid}>Save grid</Button></DialogFooter></form></DialogContent></Dialog>
}
function Editor({row,index,time,pad,setPad,snap,setSnap,seek,select,onNext,nextIndex}){
  const [dialog,setDialog]=useState(null)
  const [gridDialog,setGridDialog]=useState(false)
  const [gridPreview,setGridPreview]=useState(null),[previewBars,setPreviewBars]=useState(1)
  const cue=row.cues.find(q=>q.pad===pad)
  const guide=gridPreview?{...row,bpm:gridPreview.bpm,anchor:gridPreview.anchor,phase:0,source:'Manual guide'}:row
  const total=Math.round(row.duration*1000),step=60000/row.bpm
  const review=row.state==="Review"
  const edit=data=>send("edit",{...data,index})
  function place(id,ms){
    const t=snap&&row.anchor!=null?row.anchor+Math.round((ms-row.anchor)/step)*step:ms
    edit({pad:id,ms:Math.round(t)})
  }
  return <section className="editor">
    <div className="identity">
      <Cover r={row}/><div className="who"><h1 title={row.title}>{row.title}</h1><p>{row.artist}</p></div>
      <div className="stats">{[["BPM",textBpm(row.bpm)],["Key",row.key],["Length",stamp(total,false)]].map(([k,v])=><div key={k}><label>{k}</label><strong>{v}</strong></div>)}</div>
    </div>
    {review&&<div className="warning"><CircleAlert/> <strong>Review only</strong> <span>{row.warnings.join(" ")||"No reliable cue plan."} Edits stay on hold.</span><Button size="sm" variant="outline" onClick={()=>setGridDialog(true)}>Review grid</Button></div>}
    {row.existing_serato_cues!=null&&<details className="seratoRead"><summary>Existing Serato hot cues · {row.existing_serato_cues.length}</summary><p>Read-only from this track. The pads below show Pulse’s separate suggestions; saving stays protected.</p><div>{row.existing_serato_cues.length?row.existing_serato_cues.map(c=><button key={c.pad} onClick={()=>seek(c.ms)} title="Seek to this existing cue"><b style={{color:tint(c.color)}}>{c.pad}</b> {c.name||'Untitled'} · {stamp(c.ms)}</button>):<span>No readable hot cue entries in this marker block.</span>}</div></details>}
    <div className="deck">
      <Wave {...{total,ms:time.ms,select,seek,place,snap,setSnap,pad}} row={guide} onGrid={()=>setGridDialog(true)}/>
      <div className="transport">
        <div className="clock">{stamp(time.ms)} <span>/ {stamp(total,false)}</span></div>
        <div className="buttons">
          <Icon title="Back to start" onClick={()=>seek(0)}><SkipBack/></Icon>
          <button onClick={()=>seek(time.ms-step*4)}><ChevronLeft/>1 bar</button>
          <PlayerButton time={time}/>
          <button onClick={()=>seek(time.ms+step*4)}>1 bar<ChevronRight/></button>
          <div className="balance"/>
        </div>
        <Volume/>
      </div>
    </div>
    <div className="padTitle"><h2>Hot cues</h2><span className="count">{row.cues.length} / 8</span>
      <div className="spacer"/><Button size="sm" variant="ghost" disabled={!row.undo} onClick={()=>send("undo",{index})}><Undo2/>Undo</Button>
      <Button size="sm" variant="ghost" disabled={row.state!=="Edited"} onClick={()=>send("reset",{index})}><RotateCcw/>Reset</Button></div>
    <div className="padGrid">
      {roles.map((role,i)=>{
        const id=i+1,c=row.cues.find(q=>q.pad===id)
        return <button key={id} className={"pad "+(pad===id?"picked ":"")+(!c?"empty":"")} style={{"--ink":c?tint(c.color):"#a0a3ab"}}
          onClick={()=>select(id)} onContextMenu={e=>{e.preventDefault();if(c){select(id);setDialog(c)}}} title={c?.reason||row.builds?.find(b=>b.pad===id)?.reason||"Select this pad and set a position"}>
          <div><b>{id}</b><strong>{c?.name||role}</strong></div>
          <span>{c?stamp(c.ms):"Empty"}</span>{c?<Play/>:<Plus/>}
        </button>
      })}
    </div>
    <div className="actions">
      <div className="adjust"><strong>Pad {pad}</strong>
        <Button variant="outline" size="icon-sm" aria-label="Nudge back one beat" disabled={!cue} onClick={()=>edit({pad,ms:cue.ms-step})}><ChevronLeft/></Button>
        <span>1 beat</span>
        <Button variant="outline" size="icon-sm" aria-label="Nudge forward one beat" disabled={!cue} onClick={()=>edit({pad,ms:cue.ms+step})}><ChevronRight/></Button>
      </div>
      <div className="spacer"/>
      {nextIndex>=0&&<Button variant="ghost" size="sm" onClick={onNext}><ChevronRight/>Next to save</Button>}
      <Button variant="ghost" size="sm" disabled={!cue} onClick={()=>send("cue_preview",{pad,bars:previewBars})}><Headphones/>Preview cue</Button>
      <Menu><Trigger asChild><Button variant="ghost" size="sm" aria-label="Preview length">{previewBars} bar{previewBars>1?'s':''} <ChevronDown/></Button></Trigger><Pop>{[1,2,4].map(n=><Item key={n} onSelect={()=>setPreviewBars(n)}>{n} bar{n>1?'s':''} each side</Item>)}</Pop></Menu>
      <Button variant="secondary" size="sm" onClick={()=>place(pad,time.ms)}><Plus/>Set here</Button>
      <Button variant="ghost" size="sm" disabled={!cue} onClick={()=>setDialog(cue)}><Pencil/>Name & color</Button>
      <Button variant="ghost" size="sm" disabled={!cue} onClick={()=>edit({pad,remove:true})}><Trash2/>Clear</Button>
    </div>
    <div className="foot"><span>{cue?.reason||row.builds?.find(b=>b.pad===pad)?.reason||"Seek to a position and choose Set here."}{cue?.score!=null?` · Evidence ${Math.round(cue.score*100)}/100`:""}</span><div className="spacer"/><CheckCheck/>Saved locally</div>
    {dialog&&<NameDialog cue={dialog} close={()=>setDialog(null)} edit={edit}/>}
    {gridDialog&&<GridDialog row={row} index={index} position={time.ms} onPreview={setGridPreview} close={()=>{setGridDialog(false);setGridPreview(null)}}/>}
  </section>
}
function Mix({pairs,items,index,time,clip,setClip}){
  const [fromCurrent,setFromCurrent]=useState(false)
  const active=pairs[clip.index]
  const visible=pairs.map((pair,i)=>({pair,i})).filter(({pair})=>!fromCurrent||pair.out_index===index)
  return <section className="mix">
    <div><div className="flex items-center gap-3"><h1>Transitions</h1><Badge variant="secondary">{pairs.length} matches</Badge></div>
    <p>Matches use detected phrases, tempo and key. Manual cue or grid edits don't change the preview.</p>
    <Button variant={fromCurrent?'secondary':'outline'} size="sm" onClick={()=>setFromCurrent(!fromCurrent)} aria-pressed={fromCurrent}>{fromCurrent?'Showing selected track':'Show transitions from selected track'}</Button></div>
    <div className="pairList">
      {!pairs.length&&<div className="emptyPage"><Headphones/><h2>No matches yet</h2><p>Add tracks with similar tempos and compatible keys.</p><Add/></div>}
      {!!pairs.length&&!visible.length&&<div className="emptyPage"><Headphones/><h2>No matches for this track</h2><p>Try another track or show all transitions.</p><Button variant="outline" onClick={()=>setFromCurrent(false)}>Show all transitions</Button></div>}
      {visible.map(({pair,i})=>{
        const a=items[pair.out_index],b=items[pair.in_index],flags=pair.blend.overlap_bars
        if(!a||!b)return null
        return <article key={i} className={clip.index===i?"current":""}><div className="pairHead">
          {[a,b].map((r,j)=><React.Fragment key={j}>{j===1&&<ArrowRight/>}<div className="pairTrack"><Cover r={r}/><div className="trackText"><strong title={r.title}>{r.title}</strong><span>{r.key} · {stamp(j?pair.launch_ms:pair.start_ms)}</span></div></div></React.Fragment>)}
          <Button variant={clip.index===i?"default":"outline"} disabled={clip.busy} onClick={()=>{
            if(clip.index===i)send("toggle")
            else{setClip({index:i,busy:true});send("preview",{index:i})}
          }}>{clip.index===i&&clip.busy?<LoaderCircle className="animate-spin"/>:clip.index===i&&time.playing?<Pause/>:<Headphones/>}{clip.index===i&&time.playing?"Pause":"Preview"}</Button>
        </div><div className="pairInfo"><b>{pair.bars} bars</b> · {textBpm(a.detected_bpm)} BPM · {pair.tempo_change>=0?"+":""}{pair.tempo_change.toFixed(2)}% · {pair.blend.energy} · {pair.scope}
          <span className={flags.length||pair.blend.risk!=="Low signal"?"warnIcon":"safe"}>{flags.length?"Check vocal-like overlap at bar "+flags.join(", "):pair.blend.risk==="Low signal"?"No vocal-like overlap detected":"Vocal overlap unknown"}</span></div>
          <details className="mixGuide" open={clip.index===i||undefined}><summary>How to mix this pair</summary>
            <ol><li>Play <strong>{a.title}</strong> on deck A. Set deck B to <strong>{b.title}</strong> at {stamp(pair.launch_ms)} and match its tempo to {textBpm(a.detected_bpm)} BPM ({pair.tempo_change>=0?"+":""}{pair.tempo_change.toFixed(2)}%). Turn on key lock on B to approximate the demo's pitch-preserving tempo change.</li>
            <li>At <strong>{stamp(pair.start_ms)}</strong> on A, start B on the same downbeat. Bring B in gradually over {pair.bars} bars while fading A out.</li>
            <li>Complete the handoff near <strong>{stamp(pair.end_ms)}</strong> on A, when B reaches approximately <strong>{stamp(pair.drop_ms)}</strong>.</li></ol>
            <p>The demo is a locally rendered volume crossfade, with up to two bars before launch and four bars after the handoff. It does not simulate EQ or controller moves. Check beatgrids, levels and phrasing by ear.</p>
            {clip.index===i&&!clip.busy&&<p className="mixMoment">{time.ms<clip.launch*1000?"Demo: listen to deck A before launch":time.ms<clip.drop*1000?"Demo: B is coming in as A fades out":"Demo: handoff complete — deck B continues"}</p>}
          </details></article>
      })}
    </div>
    <div className="mixPlayer"><PlayerButton time={time} disabled={!active||clip.busy}/>
      <div className="flex-1 min-w-0"><div className="truncate">{active?(clip.busy?"Rendering preview…":items[active.out_index]?.title+"  →  "+items[active.in_index]?.title+"   ·   Launch "+clip.launch.toFixed(1)+"s   ·   Drop "+clip.drop.toFixed(1)+"s"):"Choose a transition to hear it"}</div>
      <Slider aria-label="Preview position" disabled={!active||clip.busy} value={[time.ms]} max={time.duration||1} onValueChange={([ms])=>send("seek",{ms})}/></div>
      <span>{active?stamp(time.ms,false)+" / "+stamp(time.duration,false):"00:00 / 00:00"}</span><Volume/></div>
  </section>
}
function App(){
  const [maximized,setMaximized]=useState(false)
  const [crates,setCrates]=useState([])
  const [report,setReport]=useState([]),[showReport,setShowReport]=useState(false)
  const [items,setItems]=useState([]),[index,setIndex]=useState(0),[detail,setDetail]=useState(null)
  const [mode,setMode]=useState("editor"),[pad,setPad]=useState(1),[snap,setSnap]=useState(true)
  const [time,setTime]=useState({ms:0,duration:0,playing:false}),[scan,setScan]=useState({})
  const [toast,setToast]=useState(""),[busy,setBusy]=useState(false),[saving,setSaving]=useState(false),[help,setHelp]=useState(false)
  const [pairs,setPairs]=useState([]),[clip,setClip]=useState({index:-1})
  const search=useRef(),timer=useRef()
  useEffect(()=>{
    function update(payload){
      const d=JSON.parse(payload)
      if(d.kind==="library")setItems(d.items)
      if(d.kind==="window")setMaximized(d.maximized)
      if(d.kind==="crates")setCrates(d.crates)
      if(d.kind==="import_report")setReport(d.items)
      if(d.kind==="track"){
        setIndex(d.index)
        if(d.row?.wave||!d.row){setDetail(d.row);setMode("editor");setClip({index:-1})}
        else setDetail(prev=>({...prev,...d.row}))
        if(d.row)setItems(old=>old.map((r,i)=>i===d.index?{...r,state:d.row.state,saved_to_file:d.row.saved_to_file}:r))
      }
      if(d.kind==="time")setTime(d)
      if(d.kind==="pairs"){setMode("mix");setPairs(d.pairs)}
      if(d.kind==="clip")setClip(d)
      if(d.kind==="export")setBusy(d.busy)
      if(d.kind==="saving")setSaving(d.busy)
      if(d.kind==="scan")setScan(d)
      if(d.kind==="notice"){
        clearTimeout(timer.current);setToast(d.message)
        timer.current=setTimeout(()=>setToast(""),5800)
      }
    }
    const view=window.chrome?.webview
    if(view){
      bridge={command:payload=>view.postMessage(payload)}
      view.addEventListener("message",e=>update(e.data))
      window.addEventListener("dragover",e=>e.preventDefault())
      window.addEventListener("drop",e=>{
        e.preventDefault()
        if(e.dataTransfer.files.length)
          view.postMessageWithAdditionalObjects("drop",Array.from(e.dataTransfer.files))
      })
      send("init")
    }
    else setToast("Open Pulse Studio from the desktop launcher to connect your library.")
  },[])
  const row=detail&&items[index]?{...items[index],...detail}:null
  const pending=items.map((r,i)=>({r,i})).filter(({r,i})=>i!==index&&r.state!=="Review"&&!r.saved_to_file)
  const nextIndex=(pending.find(({i})=>i>index)||pending[0])?.i??-1
  const windowCommand=action=>window.chrome?.webview?.postMessage("window:"+action)
  function dragWindow(e){
    if(e.button!==0 || e.target.closest('button,[role="tab"],[role="menuitem"]'))return
    if(e.detail===2)windowCommand('maximize')
    else windowCommand('drag')
  }
  const seek=ms=>send("seek",{ms:clamp(Math.round(ms),0,Math.round(row.duration*1000)-1)})
  const select=id=>{setPad(id);const c=row.cues.find(q=>q.pad===id);if(c)seek(c.ms)}
  function switchMode(value){
    if(value===mode||!row)return
    setMode(value);setClip({index:-1});send(value)
  }
  useEffect(()=>{
    function key(e){
      if(document.querySelector('[role="dialog"],[role="menu"]'))return
      if(e.ctrlKey&&e.key==="f"){e.preventDefault();search.current.focus();return}
      if(e.target.tagName==="INPUT")return
      if(e.ctrlKey&&e.key==="o"){e.preventDefault();send("files");return}
      if(e.ctrlKey&&e.key==="s"){e.preventDefault();if(row&&mode==='editor'&&!saving&&row.state!=='Review'&&row.cues.length)send('save_one',{index});return}
      if(!row)return
      if(e.code==="Space"){e.preventDefault();if(!e.repeat)send("toggle")}
      if(mode==="editor"){
        if(!e.ctrlKey&&/^[1-8]$/.test(e.key))select(Number(e.key))
        if(e.ctrlKey&&e.key==="z"){e.preventDefault();send("undo",{index})}
      }
    }
    window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key)
  })
  return <TooltipProvider delayDuration={350}>
    {!maximized&&<div className="resizeEdges" aria-hidden="true">{['left','right','top','top-left','top-right','bottom','bottom-left','bottom-right'].map(edge=><div key={edge} className={'edge '+edge} onPointerDown={e=>{if(e.button===0)windowCommand('resize:'+edge)}}/>)}</div>}
    <header onPointerDown={dragWindow}><div className="logo"><div><Activity size={25} strokeWidth={2.8}/></div>Pulse<span>Studio</span></div>
      <Tabs value={mode} onValueChange={switchMode}><TabsList variant="line"><TabsTrigger value="editor"><AudioLines/>Cue editor</TabsTrigger><TabsTrigger disabled={!row} value="mix"><ArrowRightLeft/>Transitions</TabsTrigger></TabsList></Tabs>
      <div className="spacer"/><Add/>
      <Button title="Save cues to this MP3 after making a backup" disabled={!row||mode==='mix'||busy||saving||row.state==='Review'||!row.cues.length||row.saved_to_file} onClick={()=>send('save_one',{index})}>{saving?<LoaderCircle className="animate-spin"/>:<Download/>}{saving?'Saving…':row?.saved_to_file?'Cues saved':'Save cues'}</Button>
      <Menu><Trigger asChild><Button variant="ghost" size="icon" aria-label="More options"><Ellipsis/></Button></Trigger><Pop align="end">
        <Item disabled={!row||busy||saving||row.state==='Review'||!row.cues.length} onSelect={()=>send('export',{all:false})}><Download/>Export selected copy</Item>
        <Item disabled={!row||busy||saving} onSelect={()=>send('export',{all:true})}><Download/>Export eligible copies</Item><Line/>
        <Item onSelect={()=>send("audit")}><FileCheck2/>Check analyzed copies</Item>
        <Item disabled={mode==="mix"} onSelect={()=>send("load")}><ListMusic/>Load Serato check</Item>
        <Line/><Item onSelect={()=>send("session")}><FolderOpen/>Open session folder</Item>
        <Item onSelect={()=>setHelp(true)}><Keyboard/>Keyboard shortcuts</Item>
      </Pop></Menu>
      <div className="windowControls" onPointerDown={e=>e.stopPropagation()}>
        <button aria-label="Minimize" title="Minimize" onClick={()=>windowCommand('minimize')}><Minus/></button>
        <button aria-label={maximized?'Restore window':'Maximize'} title={maximized?'Restore':'Maximize'} onClick={()=>windowCommand('maximize')}>{maximized?<Copy/>:<Square/>}</button>
        <button className="windowClose" aria-label="Close" title="Close" onClick={()=>windowCommand('close')}><X/></button>
      </div>
    </header>
    <main><LibraryPane {...{items,index,search,scan,crates,report}} onReport={()=>setShowReport(true)} pick={i=>{if(i!==index||mode==="mix"){setPad(1);send("select",{index:i})}}}/>
      {!row?<section className="emptyPage"><div className="vinyl"><Disc3/></div><h1>{scan.text||"Bring in your first track"}</h1><p>Drop MP3s or a folder here to find hot cues and preview transitions.</p><Add/></section>:
         mode==="mix"?<Mix {...{pairs,items,index,time,clip,setClip}}/>:<Editor key={index} {...{row,index,time,pad,setPad,snap,setSnap,seek,select,nextIndex}} onNext={()=>{setPad(1);send("select",{index:nextIndex})}}/>}
    </main>
    {toast&&<button role="status" className="toast" onClick={()=>setToast("")}>{toast}<X size={15}/></button>}
    {showReport&&<ImportReportDialog items={report} scanning={!!scan.text} close={()=>setShowReport(false)}/>}
    <Dialog open={help} onOpenChange={setHelp}><DialogContent><DialogHeader><DialogTitle>Keyboard shortcuts</DialogTitle><DialogDescription>Pulse Studio · Cue editor</DialogDescription></DialogHeader>
      {Object.entries({"Space":"Play or pause","1 – 8":"Jump to a hot cue","Ctrl S":"Save cues to the MP3","Ctrl Z":"Undo cue edit","Ctrl O":"Add MP3 files","Ctrl F":"Search library","Scroll":"Zoom waveform","Right-click":"Edit a filled pad"}).map(([k,s])=><div className="flex justify-between text-sm" key={k}>{s}<kbd>{k}</kbd></div>)}
    </DialogContent></Dialog>
  </TooltipProvider>
}
createRoot(document.getElementById("root")).render(<App/>)
