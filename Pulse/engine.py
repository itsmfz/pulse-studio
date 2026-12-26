"""House music cue analysis. Times in decoded seconds. No source writes."""
from pathlib import Path
if __package__:
    from . import mixout, returns, phrases
else:
    import mixout, returns, phrases
import numpy as np
import subprocess, json
SR=16000
STEP=.008
def audio(path):
    args=['ffmpeg','-v','error','-nostdin','-i',str(path),'-map','0:a:0','-ac','1','-ar',str(SR),'-f','f32le','-']
    try:
        data=subprocess.check_output(args,stderr=subprocess.PIPE,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.CalledProcessError as exc:
        message=exc.stderr.decode('utf8','replace').strip().splitlines()
        detail=message[-1][:300] if message else 'No decoder details were provided.'
        raise ValueError('FFmpeg could not decode this file. '+detail) from exc
    return np.frombuffer(data,'<f4')

def features(x):
    # 64 ms centered Hann spectrum, 8 ms hop. Bound memory for long mixes.
    w=np.hanning(1024).astype('f')
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(x,512),1024)[::128]
    bands=np.array([2,5,9,16,32,64,128,240,384])
    vals=[]
    for i in range(0,len(frames),2048):
        power=abs(np.fft.rfft(frames[i:i+2048]*w))**2
        vals.append(np.add.reduceat(power,bands,axis=1))
    p=np.vstack(vals).astype(float)
    if not np.isfinite(p).all() or p.max()<1e-6 or len(x)<60*SR:
        raise ValueError('Need at least 60 s of audible music')
    flux=np.maximum(0,np.diff((p/(np.mean(p,axis=0)+1e-6))**.4,axis=0,prepend=0))
    return p,flux

def clock(flux, bpm_min=96, bpm_max=141):
    # Find a steady pulse shared by bass attacks and broadband transients.
    low=flux[:,:2].sum(1)
    high=flux[:,2:].mean(1)
    def norm(x):
        return np.minimum(x/(np.percentile(x,97)+1e-8),2)
    hit=.72*norm(low)+.28*norm(high)
    n=len(hit)
    size=1<<int(2*n).bit_length()
    ac=np.fft.irfft(abs(np.fft.rfft(hit-hit.mean(),size))**2,size)
    ac=ac/(ac[0]+1e-9)
    bpms=np.arange(bpm_min,bpm_max,.01)
    lag=60/STEP/bpms
    score=sum(np.interp(lag*k,np.arange(n),ac[:n]) for k in [1,2,3,4,6,8,12,16,24,32])/10
    bpm=bpms[score.argmax()]
    per=60/bpm/STEP
    # Align to a repeated kick attack, refining drift across the whole track.
    idx=np.arange(n)
    def fold(period):
        a=np.bincount(np.rint(idx%period*100/period).astype(int)%100,weights=hit,minlength=100)
        return sum(np.roll(a,k) for k in range(-2,3))
    z=fold(per)
    phase=z.argmax()*per/100
    for _ in range(3):
        beats=np.arange(int((n-phase)/per))
        pred=phase+beats*per
        offsets=np.arange(-8,9)
        windows=pred.round().astype(int)[:,None]+offsets
        amp=hit[windows.clip(0,n-1)]*np.exp(-.5*(offsets/5)**2)
        best=amp.argmax(1)
        loc=windows[np.arange(len(beats)),best]
        weight=amp.max(1)
        ok=(weight>.28)&(loc>0)
        if ok.sum()<40: raise ValueError('No stable recurring attacks')
        per,phase=np.polyfit(beats[ok],loc[ok],1,w=weight[ok])
    # Derivative peaks lead the center of short attacks by about one hop.
    anchor=(phase+1)*STEP
    if anchor*2>per*STEP: anchor-=per*STEP
    periodic=float(score.max())
    return per*STEP,anchor,periodic,float(z.max()/z.mean()),float(ok.mean())


def drift(flux,t,a):
    # Independent checks in eight windows. Exclude quiet passages.
    offsets=np.arange(-15,16)
    errors=[]
    hits=flux[:,:2].sum(1)
    for b in np.array_split(np.arange(1,int(len(flux)*STEP/t)-1),8):
        j=np.rint((a+b*t)/STEP).astype(int)
        v=hits[j[:,None]+offsets].mean(0)
        if v.max()>.1 and v.max()>2*v.mean():
            errors.append(int((offsets[v.argmax()]+1)*8))
    return errors

def scale(x):
    return np.clip(x/(np.percentile(x,90,axis=0)+1e-9),0,1.35)

def structure(p,f,t,a):
    n=int((len(p)*STEP-a)/t)
    b=np.arange(n)
    def window(start,end):
        j=(a+t*b[:,None]+np.arange(start,end,STEP))/STEP
        return j.round().astype(int).clip(0,len(p)-1)
    full=window(0,t)
    # Distinguish sustained low frequencies from short on-beat kick attacks.
    energy=scale(p[full].mean(1)**.35)
    bass=scale(p[window(.14,t-.035),:2].mean(1).sum(1)**.4)
    kick=scale(f[window(-.04,.065),:2].sum(2).max(1))
    top=scale(f[full,5:].sum(2).mean(1))
    total=scale(p[full].mean(1).sum(1)**.4)
    desc=np.column_stack([kick,bass,total,top,energy])
    def contrast(span):
        # Compare contiguous beat windows on either side of every boundary.
        cs=np.vstack([np.zeros(desc.shape[1]),np.cumsum(desc,axis=0)])
        l=np.maximum(0,b-span)
        r=np.minimum(n,b+span)
        v=(cs[r]-cs[b])/(r-b)[:,None]-(cs[b]-cs[l])/np.maximum(1,b-l)[:,None]
        v[(b<span)|(b>n-span)]=0
        return np.sqrt((v*v).mean(1))
    change=.25*contrast(4)+.4*contrast(8)+.35*contrast(16)
    strength=change**2+np.maximum(0,change-(np.roll(change,2)+np.roll(change,-2))/2)*.5
    def phase_score(k):
        vals=np.bincount(b%k,weights=strength,minlength=k)
        return vals/(vals.mean()+1e-9)
    # A downbeat is inferred from recurring structural changes, not the file start.
    phase=phase_score(4).argmax()
    phrases=phase_score(32)+.6*np.tile(phase_score(16),2)
    origin=int(np.argmax(phrases-100*(np.arange(32)%4!=phase)))
    return desc, change, origin

PADS={'IN':1,'BASS IN':2,'BUILD 1':3,'DROP 1':4,'BREAK':5,'BUILD 2':6,'DROP 2':7,'OUT':8}
COLORS=['cc0000','00cc66','0066ff','ff8800','ffdd00','0066ff','ff8800','bb44ff']

def build_decision(x,c,o,t,a,start,j,num,occupied):
    """Keep tentative timestamps out of the writable cue list."""
    name=f'BUILD {num}'
    def decision(status,reason,k=None,score=None):
        row=dict(name=name,pad=PADS[name],status=status,reason=reason)
        if k is not None:
            row.update(beat=int(k),ms=max(0,round((a+k*t)*1000)),
                       bars=int((j-k)//4),score=round(min(.99,float(score)),2))
        return row
    def mean(u,v):return x[u:v,:4].mean(0)
    def power(v):return v@np.array([.44,.23,.25,.08])
    choices=[]
    for k in range(max(start+8,j-64),j-7,4):
        first,last,prior=mean(k,k+8),mean(j-8,j),mean(k-8,k)
        if mean(k,j)[0]>.54 or power(first)>power(mean(j,j+8))-.08:continue
        gain=first-prior
        if power(gain)<-.09:continue
        rise=last-first
        drive=max(gain[3],.75*gain[1],gain[2],rise[3],rise[2])
        if drive<.075 or max(last[2],last[3])<.38:continue
        # Avoid relying on a single fill or a short silence right before the drop.
        bars=x[k:j,:4].reshape(-1,4,4).mean(1)
        baseline=prior[[3,1,2]]
        lift=(bars[:,[3,1,2]]-baseline)*[1,.75,1]
        channel=int(np.argmax(np.median(lift,axis=0)))
        sustained=np.mean(lift[:,channel]>.065)>=.55
        regular=1 if (k-o)%32==0 else .6 if (k-o)%16==0 else 0
        score=.20+.57*c[k]+.53*drive+.09*regular+.06*((j-k)%16==0)
        if c[k]<.055 and not sustained:continue
        clear=c[k]>=.10 and drive>=.13 and max(last[2],last[3])>=.43 and score>=.50 and sustained
        choices.append((bool(clear),float(score),k,channel))
    if not choices:
        if j-start<24:return decision('review','Too little audio before the drop')
        return decision('no clear build','No sustained rise detected before this drop')
    clear,score,k,channel=max(choices)
    kind=('percussion','bass','energy')[channel]
    if any(abs(k-q['beat'])<8 for q in occupied):
        return decision('review','Candidate overlaps another cue',k,score)
    if not clear:
        return decision('review','Possible buildup with weak or inconsistent evidence',k,score)
    return decision('detected',f'Sustained {kind} change {(j-k)//4} bars before return',k,score)

def select(x,c,o,t,a,builds=None,checks=None):
    n=len(x)
    level=x[:,2]
    if level.max()<.2: return []
    def mean(j,k):
        return x[max(0,j):min(n,k),:4].mean(0)
    def power(v):
        return v@np.array([.44,.23,.25,.08])
    def regular(j):
        return 1 if (j-o)%32==0 else .6 if (j-o)%16==0 else 0
    cues=[]
    def add(label,j,s,reason):
        if j<0 or j>=n or s<.50 or any(abs(q['beat']-j)<8 for q in cues):return
        pad=PADS[label]
        cues.append(dict(name=label,pad=pad,color=COLORS[pad-1],beat=int(j),
                         ms=max(0,round((a+t*j)*1000)),score=round(float(min(.99,s)),2),reason=reason))
    bars=list(range(o%4,n-3,4))
    def rhythmic(j):
        v=mean(j,j+8)
        return v[2]>.14 and (v[0]>.28 or v[3]>.28)
    start=next((j for j in bars if rhythmic(j)),None)
    if start is None:return []
    # A partial bar still counts toward the length of the introduction.
    launch=next((j for j in bars if j>=start and a+j*t>=0 and rhythmic(j)),None)
    if launch is None:return []
    add('IN',launch,.65+.2*regular(launch),'First playable sustained rhythmic downbeat')
    # Score the actual onset on EACH bar. Regular phrases break ties only.
    ups=[]; downs=[]; bass=[]
    for j in bars:
        if j<start+12 or j+15>=n:continue
        pre=mean(j-16,j)
        post=mean(j,j+16)
        soon=mean(j,j+4)
        step=soon-mean(j-4,j)
        diff=post-pre
        bonus=.09*regular(j)
        attack=power(step)
        sustained=power(diff)
        if j<start+.39*(n-start) and diff[1]>.15 and post[1]>.60 and step[1]>.10:
            bass.append((j,.24+diff[1]+.45*c[j]+bonus))
        if j>=start+32 and j<n-48 and post[0]>.46 and post[2]>.60 and post[1]>.42:
            if diff[0]>.24 and sustained>.12 and attack>.11 and c[j]>.13 and soon[0]>.35:
                # Demand a preceding full passage, to distinguish the intro kick from a return.
                before=max([power(mean(k,k+16)) for k in range(start,j-23,8)],default=0)
                if before>.56 or (j>=start+64 and (post[1]>.72 or (diff[0]>.7 and pre[3]>.45))):
                    trough=power(mean(j-32,j-16))
                    s=.15+.7*sustained+.43*attack+.63*c[j]+bonus+.12*(trough<.48)
                    if mean(j-32,j-16)[0]>.56 and pre[0]<.35: s*=.68
                    ups.append((j,s))
        if j>start+32 and diff[0]<-.23 and sustained<-.14 and attack<-.09 and c[j]>.15:
            downs.append((j,.22-sustained+.58*c[j]+bonus))
    drops=[]
    for j,s in sorted(ups,key=lambda v:-v[1]):
        if s>=.51 and all(abs(k-j)>=96 for k,_ in drops):
            drops.append((j,s))
            if len(drops)==2:break
    drops.sort()
    for num,(j,s) in enumerate(drops,1):
        add(f'DROP {num}',j,s,'Kick returns with sustained low end and increased energy')
    if drops:
        left=drops[0][0]+16 if len(drops)==2 else start+32
        options=[(j,s) for j,s in downs if left<=j<=drops[-1][0]-16]
        if options:
            j,s=max(options,key=lambda v:v[1])
            add('BREAK',j,s,'Sustained kick and energy reduction before a return')
    for num,(j,s) in enumerate(drops,1):
        b=build_decision(x,c,o,t,a,start,j,num,cues)
        if builds is not None:builds[num-1]=b
        if b['status']=='detected':
            add(b['name'],b['beat'],b['score'],b['reason'])
    for j,s in bass:
        if drops and j>=drops[0][0] and mean(drops[0][0],drops[0][0]+16)[1]>.58:break
        if s>=.5 and all(abs(j-q['beat'])>=8 for q in cues):
            add('BASS IN',j,s,'First distinct sustained bassline increase')
            break
    # Reserve the established pads before looking for less abrupt transitions.
    candidate=returns.find(x,c,o,start,[j for j,s in drops])
    if candidate:
        j=candidate['beat']
        candidate['ms']=round((a+t*j)*1000)
        if any(abs(j-q['beat'])<8 for q in cues):
            candidate.update(status='review',reason='Candidate overlaps another cue')
        if candidate['status']=='detected':
            num=len(drops)+1
            candidate['pad']=PADS[f'DROP {num}']
            add(f'DROP {num}',j,candidate['score'],candidate['reason'])
            if not any(q['name']=='BREAK' for q in cues):
                left=drops[-1][0]+16 if drops else start+32
                dips=[(k,v) for k,v in downs if left<=k<=j-16]
                if dips:
                    k,v=max(dips,key=lambda z:z[1])
                    add('BREAK',k,v,'Sustained reduction before the returning groove')
            b=build_decision(x,c,o,t,a,start,j,num,cues)
            if builds is not None:builds[num-1]=b
            if b['status']=='detected':
                add(b['name'],b['beat'],b['score'],b['reason'])
        if checks is not None:checks.append(candidate)
    return sorted(cues,key=lambda q:q['ms'])

def plan(p,f,grid=None,profile="Auto"):
    slow_error=None
    try:
        ranges={"House":(110,135),"Techno":(125,165),"Fast EDM":(140,190)}
        slow=clock(f,*ranges.get(profile,()))
    except ValueError as exc:
        slow=None
        slow_error=exc
    # Consider faster EDM only when its rhythm is substantially stronger.
    # Keep the established house result when competing tempi are ambiguous.
    if profile=="Auto" and (grid is None or 141 < grid[1] <= 190):
        try:
            fast=clock(f,141,190)
            if fast[2] >= .32 and (slow is None or fast[2] > slow[2] * 1.12):
                slow=fast
        except ValueError:
            pass
    if slow is None:
        raise slow_error or ValueError('No stable recurring attacks')
    t,a,periodicity,peak,support=slow
    errors=drift(f,t,a)
    result=dict(bpm=round(60/t,3),source='audio',periodicity=round(periodicity,3),
                peak_ratio=round(peak,2),attack_support=round(support,3),window_offsets_ms=errors,cues=[],warnings=[])
    def hold(why):
        result['warnings'].append(why)
        return result
    if periodicity<.23 or peak<2.4 or support<.36 or len(errors)<4 or np.percentile(np.abs(errors),85)>32:
        reasons=[]
        if periodicity<.23: reasons.append('weak repeating rhythm')
        if peak<2.4: reasons.append('uncertain beat position')
        if support<.36: reasons.append('too few consistent attacks')
        if len(errors)<4: reasons.append('too few measurable sections')
        elif np.percentile(np.abs(errors),85)>32: reasons.append('beat timing drifts across sections')
        return hold('Review tempo and beatgrid: '+', '.join(reasons)+'.')
    x,c,o=structure(p,f,t,a)
    audio_x,audio_c,audio_o,audio_t,audio_a=x,c,o,t,a
    def grid_review(why):
        # Preserve audible suggestions as a local review plan; they are not a
        # checked Serato grid and must never enter the writable cue list.
        builds=[dict(name=f'BUILD {i}',pad=PADS[f'BUILD {i}'],status='not assessed',
                     reason='No corresponding drop selected') for i in (1,2)]
        checks=[]
        cues=select(audio_x,audio_c,audio_o,audio_t,audio_a,builds,checks)
        if cues:
            rhythm=mixout.percussion(f,audio_t,audio_a,len(audio_x),STEP)
            out=mixout.decide(audio_x,audio_c,audio_o,audio_t,audio_a,cues,rhythm)
            if out['status']=='detected':
                cues.append(dict(name='OUT',pad=8,color=COLORS[7],
                                 **{k:out[k] for k in ('beat','ms','score','reason')}))
            result.update(anchor_ms=round(audio_a*1000),phrase_offset_beats=audio_o,
                          review_cues=sorted(cues,key=lambda q:q['ms']),builds=builds,
                          returns=checks,mixout=out)
        return hold(why+' Audio-only suggestions are for review and cannot be saved until resolved.')
    if grid is not None:
        g,bpm=grid
        if not (np.isfinite(g) and 0<=g<len(f)*STEP and 95<=bpm<=190):
            return grid_review('Invalid or out-of-range Serato grid.')
        gt=60/bpm
        offset=round((g-a)/t)
        first=g-offset*gt
        if max(abs(first-a),abs(first-a+len(x)*(gt-t)))>.045 or (offset-o)%4:
            return grid_review('Serato grid and audio disagree. Check downbeat in Serato.')
        t,a=gt,first
        x,c,o=structure(p,f,t,a)
        if (offset-o)%4:
            return grid_review('Downbeat changed after grid alignment. Review manually.')
        result.update(source='Serato constant grid checked against audio',bpm=round(bpm,3))
    builds=[dict(name=f'BUILD {i}',pad=PADS[f'BUILD {i}'],status='not assessed',
                 reason='No corresponding drop selected') for i in (1,2)]
    checks=[]
    result.update(anchor_ms=round(a*1000),phrase_offset_beats=o,
                  cues=select(x,c,o,t,a,builds,checks),builds=builds,returns=checks)
    if not result['cues']:return hold('No reliable musical transitions.')
    rhythm=mixout.percussion(f,t,a,len(x),STEP)
    out=mixout.decide(x,c,o,t,a,result['cues'],rhythm)
    result['mixout']=out
    if out['status']=='detected':
        result['cues'].append(dict(name='OUT',pad=8,color=COLORS[7],
                                   **{k:out[k] for k in ('beat','ms','score','reason')}))
    result['phrases']=phrases.analyze(x,o,t,a,rhythm,result['cues'])
    return result

def checked_plan(p,f,grid=None,profile="Auto"):
    """Recheck timing after moving the origin by 23 analysis frames."""
    r=plan(p,f,grid,profile)
    if not r['cues']:return r
    shift=23
    delay=round(STEP*shift*1000)
    shifted_grid=None if grid is None else (grid[0]+delay/1000,grid[1])
    try:
        s=plan(np.pad(p,((shift,0),(0,0))),np.pad(f,((shift,0),(0,0))),shifted_grid,profile)
    except ValueError as exc:
        s=dict(cues=[],warnings=[str(exc)])
    primary={c['pad']:c['ms'] for c in r['cues']}
    repeat={c['pad']:c['ms']-delay for c in s['cues']}
    # A bar before the beginning is not playable. A negative launch in the
    # padded run does not invalidate a later, supported first complete bar.
    delta={str(k):repeat[k]-primary[k] if k in primary and k in repeat else None
           for k in sorted(primary.keys()|repeat.keys())}
    issues=[k for k,v in delta.items() if (v is None or abs(v)>24)
            and not (k=='1' and repeat.get(1,0)<0 and 1 in primary and
                     abs(primary[1]-repeat[1]-240000/r['bpm'])<=24)]
    r['stability']=dict(shift_ms=delay,pad_delta_ms=delta,review_pads=issues,
                        repeat_notes=s['warnings'])
    if issues:
        r['warnings'].append('Cue positions changed on repeat. Check pads '+', '.join(issues)+'.')
        r['review_cues']=r['cues']
        r['cues']=[]
        for name in ('phrases','mixout','builds','returns'):r.pop(name,None)
    return r
