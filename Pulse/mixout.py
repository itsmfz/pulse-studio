"""Conservative mix-out selector. Work in whole bars on the existing beat clock."""
import numpy as np

def percussion(flux,t,a,n,step):
    # Compare the percussive attacks near beats and offbeats with the background.
    top=flux[:,5:].mean(axis=1)
    pos=a+np.arange(n)[:,None]*t+np.array([0.,.5])*t
    idx=np.rint(pos/step).astype(int)[:,:,None]+np.arange(-4,5)
    pulses=top[idx.clip(0,len(top)-1)].max(axis=2)
    # A quieter kick can still be distinct against its local background.
    low=flux[:,:2].sum(1)
    whole=(a+(np.arange(n)[:,None]+np.arange(32)/32)*t)/step
    ids=np.rint(whole).astype(int).clip(0,len(top)-1)
    hats=pulses/(np.maximum(2.3*top[ids].mean(1,keepdims=True),np.percentile(top,90))+.001)
    kick=low[idx[:,0,:].clip(0,len(top)-1)].max(1)/(4*low[ids].mean(1)+.001)
    return np.column_stack([hats,kick])

def rhythm_profile(beats,ticks):
    """One row per bar. Return the measured pulse and length of each usable run."""
    n=len(beats)
    bars=beats.mean(1)
    kick,_,level,top=bars[:,:4].T
    # A disappearing kick is acceptable only with repeated time-locked percussion.
    lock=(ticks[:,:,:2]>=.85).mean(1).max(1)
    soft=(kick>=.19)&((ticks[:,:,2]>=1).mean(1)>=.75)
    drums=soft|((kick>=.39)&((beats[:,:,0]>.28).mean(1)>=.5))|((top>=.39)&(lock>=.75))
    active=drums & (level>=.21)
    # Bridge a single bar with a drum fill. Never bridge silence.
    steady=active.copy()
    steady[1:-1] |= active[:-2]&active[2:]&(level[1:-1]>.29)&(top[1:-1]>.27)
    remaining=np.zeros(n,int)
    for i in range(n-1,-1,-1):
        if steady[i]:remaining[i]=1+(remaining[i+1] if i+1<n else 0)
    return active,remaining,soft,lock

def decide(x,c,o,t,a,cues,hats):
    """Return an OUT or a listening suggestion. Never fill the pad just for coverage."""
    held={'status':'no clear exit','reason':'No continuous eight-bar rhythm late enough after the final cue'}
    if not cues:return held
    first=o%4
    n=(len(x)-first)//4
    if n<16:return held
    b=first+4*np.arange(n)
    window=slice(first,first+4*n)
    beats=x[window].reshape(n,4,-1)
    bars=beats.mean(1)
    kick,bass,level,top=bars[:,:4].T
    mids=bars[:,6:10].mean(1)
    active,remaining,soft,lock=rhythm_profile(beats,hats[window].reshape(n,4,3))
    last=max(q['beat']+(16 if q['name'].startswith('DROP') else 8) for q in cues)
    earliest=max(last,cues[0]['beat']+.60*(len(x)-cues[0]['beat']))
    def row(i,status,reason,score):
        return dict(status=status,reason=reason,beat=int(b[i]),ms=max(0,round((a+b[i]*t)*1000)),
                    bars=int(remaining[i]),score=round(float(min(score,.99)),2))
    choices=[]
    review=[]
    for i in range(8,n-7):
        run=remaining[i]
        if b[i]<earliest or run<8 or not active[i] or active[i:i+8].sum()<7:continue
        # Avoid placing an exit just before a break and another sustained section.
        if np.any(remaining[i+run:]>=4):continue
        if np.mean(kick[i:i+8])<.30 and soft[i:i+8].sum()<6 and (np.mean(lock[i:i+8])<.78 or np.mean(top[i:i+8])<.45):continue
        phrase=(b[i]-o)%32==0
        half=(b[i]-o)%16==0
        # Offer a countdown only as an audition point, never an automatic cue.
        if 8<=run<=19 and half:
            rank=(.10*phrase+.22*(run>=16)-.055*min(abs(run-16),abs(run-8)))
            review.append((rank,i))
        before=slice(i-8,i)
        after=slice(i,i+8)
        lb=bass[before].mean()-bass[after].mean()
        lm=mids[before].mean()-mids[after].mean()
        le=level[before].mean()-level[after].mean()
        # Reject temporary low-end holes, especially builds that return at full strength.
        mix=.55*bass+.25*mids+.20*level
        prior=mix[before].mean()
        thin=prior-mix[after].mean()
        if thin<.085 or (lb<.12 and lm<.14):continue
        if (mix[after]<prior-.045).sum()<6:continue
        if i+8<n and max((mix[j:j+4].mean() for j in range(i+8,n-3)),default=0)>prior-.035:continue
        # Abrupt change or persistent reduction across two four-bar blocks.
        edge=mix[i-2:i].mean()-mix[i:i+2].mean()
        gradual=mix[i-4:i].mean()-mix[i:i+4].mean()>.04 and mix[i+4:i+8].mean()<mix[i:i+4].mean()-.022
        if not ((edge>.055 and c[b[i]]>.07) or (gradual and half)):continue
        score=.24+min(.24,thin)+.11*phrase+.045*half+.075*(run>=16)+.30*min(.42,c[b[i]])+.17*min(.45,edge)
        if score>=.50:
            reason='Bass thins' if lb>=lm else 'Midrange thins'
            if gradual and edge<=.055:reason+=' gradually'
            choices.append((score,i,reason))
    if choices:
        score,i,reason=max(choices)
        return row(i,'detected',f'{reason} with about {remaining[i]} bars of rhythm left',score)
    if review:
        _,i=max(review)
        return row(i,'review','Rhythm continues but no clear thinning was confirmed',0.)
    return held
