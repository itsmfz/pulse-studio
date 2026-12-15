"""Beat-aligned voice-like activity and energy estimates. No model or tag writes."""
import numpy as np

def spectrum(x,sr):
    n=round(.064*sr)
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(x,n//2),n)[::n//2]
    win=np.hanning(n).astype('f')
    return np.vstack([abs(np.fft.rfft(frames[j:j+512]*win)) for j in range(0,len(frames),512)]).astype('f')

def foreground(spec,beat):
    """Suppress periodic backing at the same location in nearby bars."""
    raw=spec[:,:241]
    near=np.zeros_like(raw)
    ix=np.arange(len(raw))
    available=np.zeros(len(raw))
    for bars in (-4,-2,-1,1,2,4):
        j=ix+round(bars*4*beat/.032)
        ok=(j>=0)&(j<len(raw))
        near[ok]+=raw[j[ok]]
        available+=ok
    near/=np.maximum(1,available[:,None])
    return np.maximum(0,raw-.85*near)

def voiced(spec,beat):
    """Look for a stack of partials spanning multiple vocal bands."""
    residual=foreground(spec,beat)
    pitches=np.arange(6.,31.,.4)[:,None]
    harmonics=np.arange(1,16)
    bins=pitches*harmonics
    mid=(bins>=16)&(bins<=222)
    upper=mid&(bins>=62)
    lower=mid&(bins<62)
    def offsets(x):
        return np.clip(np.rint(x).astype(int),0,240)
    center=offsets(bins)
    left=offsets(bins-pitches*.5)
    right=offsets(bins+pitches*.5)
    baseline=np.percentile(np.linalg.norm(spec[:,16:223],axis=1),85)
    out=[]
    for i in range(0,len(spec),224):
        m=residual[i:i+224]
        peaks=m[:,center]
        contrast=np.maximum(0,peaks-.8*(m[:,left]+m[:,right]))*mid
        strength=np.sqrt((contrast**2).sum(2))
        total=np.linalg.norm(spec[i:i+224,16:223],axis=1)
        high=np.sqrt(((contrast*upper)**2).sum(2))
        low=np.sqrt(((contrast*lower)**2).sum(2))
        # A single loud note or bass harmonic cannot supply all the evidence.
        spread=contrast.sum(2)/(strength+1e-7)
        quality=np.minimum(1,high/(.24*strength+1e-7))*np.minimum(1,low/(.35*strength+1e-7))
        quality*=np.clip((spread-1.25)/.85,0,1)
        score=(quality*strength).max(1)/(np.maximum(total,baseline*.43)+1e-7)
        out.append(score)
    return np.concatenate(out)

def extract(x,sr,bpm):
    spec=spectrum(x,sr)
    voice=voiced(spec,60/bpm)
    power=spec**2
    bands=np.column_stack([power[:,2:11].sum(1),power[:,11:128].sum(1),power[:,128:385].sum(1)])
    return voice,bands

def window_id(w):
    return str(w['ms'])+'-'+str(w['end_ms'])

def energy_levels(bands,bpm):
    """One level per beat, relative to this track's energetic passages."""
    span=60/bpm/.032
    boundaries=np.round(np.arange(0,len(bands)-.5,span)).astype(int)
    power=np.add.reduceat(bands.astype(float),boundaries,axis=0)/span
    ref=np.percentile(power,90,axis=0)
    # Do not amplify residual noise in a band with almost no content.
    ref=np.maximum(ref,ref.max()*.0005)
    return ref

def window(w,voice,bands,ref,after):
    n=w['bars']*8
    step=(w['end_ms']-w['ms'])/n
    edges=np.rint((w['ms']+np.arange(n+33)*step)/32).astype(int)
    if edges[0]<0 or edges[n]>len(voice)+1:return None
    # Require support in multiple frames to reduce isolated drum triggers.
    activity=[]
    for i in range(n):
        v=voice[edges[i]:edges[i+1]]
        if len(v)<4:return None
        activity.append(int(v.mean()>=.215 and np.count_nonzero(v>=.28)>=2))
    def level(i):
        if edges[i+2]>len(bands)+1:return None
        p=bands[edges[i]:edges[i+2]].mean(0)
        db=10*np.log10((p+1e-12)/(ref+1e-12))
        return float(np.clip(1+db/18,0,1)@[.45,.30,.25])*100
    def average(start,stop):
        values=[level(j) for j in range(start,stop,2)]
        if None in values:return None
        return round(sum(values)/len(values))
    return dict(voice=''.join(map(str,activity)),start_energy=average(0,32),
                end_energy=average(n-32,n),drop_energy=average(n,n+32) if after else None)

def attach(r,x,sr=16000,observations=None):
    r['blend_regions']={}
    m=r.get('phrases',{})
    if not m:return
    windows=[w for w in m.get('entries',[]) if w['target']=='DROP 1' and w['support']=='both edges']
    if m.get('exit'):windows.append(m['exit'])
    if not windows:return
    if observations is None:observations=extract(x,sr,r['bpm'])
    v,b=observations
    ref=energy_levels(b,r['bpm'])
    if ref.max()<1e-6:return
    for w in windows:
        q=window(w,v,b,ref,w.get('target')=='DROP 1')
        if q:r['blend_regions'][window_id(w)]=q

def compare(a,b,out,w):
    """Compare equal musical times after tempo matching. Counts are within the overlap."""
    x=a.get('blend_regions',{}).get(window_id(out))
    y=b.get('blend_regions',{}).get(window_id(w))
    if not x or not y or len(x['voice'])!=len(y['voice']) or len(x['voice'])!=8*out['bars']:
        return dict(risk='Unavailable',energy='Unknown',overlap_bars=[])
    together=[i for i,(l,r) in enumerate(zip(x['voice'],y['voice'])) if l==r=='1']
    bars=sorted({1+i//8 for i in together})
    sustained=any(j-i<=2 for i,j in zip(together,together[1:])) or len(together)>=4
    risk='Check overlap' if sustained else 'Brief overlap' if bars else 'Low signal'
    start,end,drop=x['start_energy'],x['end_energy'],y['drop_energy']
    delta=drop-start if start is not None and drop is not None else None
    energy='Unknown' if delta is None else 'Lift' if delta>=12 else 'Dip' if delta<=-12 else 'Steady'
    def pos(q,idx):
        return round(q['ms']+(q['end_ms']-q['ms'])*idx/(q['bars']*8))
    return dict(risk=risk,overlap_bars=bars,overlap_beats=len(together)/2,
                out_voice_beats=x['voice'].count('1')/2,in_voice_beats=y['voice'].count('1')/2,
                listen_a_ms=pos(out,together[0]) if together else None,
                listen_b_ms=pos(w,together[0]) if together else None,
                energy=energy,energy_change=delta,out_start=start,out_end=end,
                in_start=y['start_energy'],in_end=y['end_energy'],in_drop=drop)

def priority(report):
    return ({'Low signal':0,'Brief overlap':1,'Check overlap':2,'Unavailable':3}[report['risk']],
            {'Steady':0,'Lift':1,'Dip':2,'Unknown':3}[report['energy']])
