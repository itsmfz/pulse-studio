"""Audio-supported phrase boundaries and review-only timing suggestions for 4/4."""
import numpy as np
if __package__:
    from . import blend
    from .mixout import rhythm_profile
    from .harmony import compatibility
else:
    import blend
    from mixout import rhythm_profile
    from harmony import compatibility

LENGTHS=(8,16,32)
def changes(bars):
    """Compare persistent changes across short and long windows, ignoring brief fills."""
    n=len(bars)
    novelty=np.zeros(n)
    for width,weight in ((2,.25),(4,.45),(8,.30)):
        if n<2*width:continue
        windows=np.lib.stride_tricks.sliding_window_view(bars,width,axis=0)
        delta=np.median(windows[width:],axis=2)-np.median(windows[:-width],axis=2)
        rhythm=np.sqrt(np.mean(delta[:,:4]**2,axis=1))
        bands=np.sqrt(np.mean(delta[:,4:]**2,axis=1))
        novelty[width:n-width+1]+=weight*(.60*rhythm+.40*bands)
    return novelty

def boundaries(bars,phase):
    # Avoid a global modulo-eight grid. A strong irregular boundary can restart the count.
    v=changes(bars)
    floor=max(.067,float(np.median(v)*1.25))
    peaks=[]
    for i in range(4,len(bars)-3):
        if v[i]<floor or v[i]<v[i-1] or v[i]<=v[i+1]:continue
        d=np.abs(bars[i:i+4].mean(0)-bars[i-4:i].mean(0))
        if np.sqrt(np.mean(d*d))<.055:continue
        # The global phrase phase is a soft tie-breaker, never a substitute for change.
        align=(i-phase)%8==0
        if v[i]<.105 and not align:continue
        peaks.append((float(v[i])+.026*align,i))
    kept=[]
    for _,i in sorted(peaks,reverse=True):
        if all(abs(i-j)>=4 for j in kept):kept.append(i)
    return sorted(kept),v

def analyze(x,o,t,a,rhythm,cues):
    first=int(o%4)
    n=(len(x)-first)//4
    if n<12:return dict(sections=[],windows=[],entries=[],exit=None)
    sl=slice(first,first+4*n)
    beats=x[sl].reshape(n,4,-1)
    bars=beats.mean(1)
    active,run,_,_=rhythm_profile(beats,rhythm[sl].reshape(n,4,3))
    peaks,_=boundaries(bars,(o-first)//4)
    def beat(i):return first+4*int(i)
    def stamp(i):return max(0,round((a+t*beat(i))*1000))
    on=np.flatnonzero(bars[:,2]>.15)
    if len(on)==0:return dict(sections=[],windows=[],entries=[],exit=None)
    start,end=int(on[0]),int(on[-1])+1
    points=[i for i in peaks if start+4<=i<=end-4]
    points=[start]+points+[end]
    def label(i):
        if i==start:return 'Partial opening' if a+beat(i)*t<0 else 'Opening'
        if i==end:return 'End'
        d=bars[i:i+4,:4].mean(0)-bars[i-4:i,:4].mean(0)
        k=int(np.argmax(abs(d)))
        if abs(d[k])<.125:return 'Texture shift'
        return [('Kick eases','Kick enters'),('Bass eases','Bass rises'),
                ('Energy falls','Energy rises'),('Drums thin','Drums build')][k][int(d[k]>0)]
    def span(i,j):
        return dict(beat=beat(i),bars=int(j-i),ms=stamp(i),end_ms=stamp(j))
    sections=[dict(**span(i,j),change=label(i),next=label(j)) for i,j in zip(points,points[1:])]
    # Link only measured section edges. A 32-bar window may contain smaller sections.
    windows=[]
    for i in points[:-1]:
        if a+beat(i)*t<0:continue
        for width in LENGTHS:
            j=i+width
            if j in points and (i!=start or j!=end):
                windows.append(dict(**span(i,j),change=label(i),next=label(j),
                    steady=bool(active[i] and run[i]>=width and active[i:j].mean()>=.875)))
    # Countdowns to drops. Explicitly distinguish pure arithmetic from measured structure.
    entries=[]
    for q in cues:
        if q['pad'] not in (4,7):continue
        j=(q['beat']-first)//4
        for width in LENGTHS:
            i=j-width
            if i<start or a+beat(i)*t<0:continue
            support='both edges' if i in points and j in points else 'count only'
            entries.append(dict(**span(i,j),target=q['name'],support=support))
    # Offer a late, beat-supported handoff even if OUT is empty. Avoid crossing the final drop.
    last=max([start]+[(q['beat']-first)//4+4 for q in cues if q['pad'] in (4,7)])
    options=[]
    for w in windows:
        i=(w['beat']-first)//4
        j=i+w['bars']
        if not w['steady'] or i<max(last,start+.55*(end-start)):continue
        if j<end-20 or end-j>run[i]-w['bars']+8:continue
        if j<end and label(j) in ('Kick enters','Bass rises','Energy rises','Drums build'):continue
        if j<n and np.any(run[j:]>=8):continue
        # Prefer an exact 16-bar blend, then a longer or shorter supported window.
        rank={16:3,32:2,8:1}[w['bars']]-.09*(end-j)
        options.append((rank,dict(**w,support='both edges')))
    # If the drums cut before the reverb ends, align to the end of the rhythmic run.
    # Extrapolate only from repeated changes on the same local eight-bar cycle.
    if not options:
        for i in range(max(last,int(start+.55*(end-start))),end-7):
            if not active[i] or run[i]<8:continue
            j=i+int(run[i])
            if j>end or end-j>8 or np.any(run[j:]>=4):continue
            if run[i] not in LENGTHS or active[i:j].mean()<.875:continue
            related=[k for k in points[:-1] if 0<i-k<=48 and (i-k)%8==0]
            if i not in points and (len(related)<2 or i-related[-1]>24):continue
            if i not in points and j not in points and (i-(o-first)//4)%8:continue
            support='rhythm ending' if i in points else 'inferred start'
            w=dict(**span(i,j),change=label(i) if i in points else 'Inferred start',
                   next='Rhythm ends',steady=True,support=support)
            rank={16:3,32:2,8:1}[int(run[i])]+1.5*(i in points)
            options.append((rank,w))
    exit_window=max(options,key=lambda pair:pair[0])[1] if options else None
    return dict(sections=sections,windows=windows,entries=entries,exit=exit_window)

def matches(results, harmonic=False, *, screen=False, limit_per_track=1):
    """Rank distinct incoming tracks for each outgoing song at equal playback BPM."""
    if isinstance(limit_per_track,bool) or not isinstance(limit_per_track,int) or limit_per_track<1:
        raise ValueError('limit_per_track must be a positive integer')
    if screen:harmonic=True
    pairs=[]
    for ai,a in enumerate(results):
        out=a.get('phrases',{}).get('exit')
        if not out:continue
        candidates=[]
        for bi,b in enumerate(results):
            if ai==bi or (a.get('sha256') and a.get('sha256')==b.get('sha256')):continue
            if not b.get('phrases') or not b.get('cues'):continue
            pct=100*(a['bpm']/b['bpm']-1)
            if abs(pct)>3:continue
            for w in b['phrases']['entries']:
                if w['target']!='DROP 1' or w['support'] not in ('both edges','custom') or w['bars']!=out['bars']:continue
                if w['beat']<b['cues'][0]['beat']:continue
                pad=next((q['pad'] for q in b['cues'] if q['beat']==w['beat']),None)
                score=abs(pct)+(.65 if pad is None else 0)
                keys={}
                if harmonic:
                    keys=compatibility(a,b,out,w)
                    if not keys:continue
                    if keys['scope']=='Track keys only':score+=4
                    if keys['relation']!='Same key':score+=.35
                if screen:
                    report=blend.compare(a,b,out,w)
                    keys['blend']=report
                    risk,energy=blend.priority(report)
                    score=(risk,keys['scope']!='Both sections agree',energy,score)
                candidates.append((score,bi,dict(out_index=ai,in_index=bi,bars=w['bars'],
                    start_ms=out['ms'],end_ms=out['end_ms'],launch_ms=w['ms'],drop_ms=w['end_ms'],
                    pad=pad,tempo_change=round(pct,3),support='custom' if w['support']=='custom' else out['support'],**keys)))
        chosen=set()
        for _,bi,pair in sorted(candidates,key=lambda v:v[:2]):
            if bi in chosen:continue
            pairs.append(pair)
            chosen.add(bi)
            if len(chosen)>=limit_per_track:break
    return pairs
