"""Find sustained returns that a single-bar kick detector can miss."""
import numpy as np

def find(x,change,origin,start,existing):
    """Rank one candidate for a free slot. No sharp drop changes pad here."""
    if len(existing)>=2:return None
    n=len(x)
    # Bar windows are relative to inferred downbeats, not file time.
    first=origin%4
    bars=x[first:first+4*((n-first)//4),:4].reshape(-1,4,4).mean(1)
    strength=bars@np.array([.37,.28,.27,.08])
    options=[]
    for i in range(16,len(bars)-12):
        j=first+4*i
        if j<start+64 or any(abs(j-q)<96 for q in existing):continue
        # Require a previous groove, four or more low bars, and eight full bars after.
        pre=bars[i-8:i].mean(0)
        post=bars[i:i+8].mean(0)
        if post[0]<.45 or post[1]<.45 or post[2]<.62:continue
        if min(strength[i:i+8].reshape(4,2).mean(1))<.54:continue
        before=strength[max(0,(start-first)//4):i-8]
        if len(before)<8:continue
        peak=np.convolve(before,np.ones(8)/8,'valid').max()
        if peak<.59:continue
        # Compare both halves so a one-bar fill cannot define the trough.
        low=max(strength[i-8:i-4].mean(),strength[i-4:i].mean())
        gain=post-pre
        edge=bars[i:i+2].mean(0)-bars[i-2:i].mean(0)
        recovery=strength[i:i+8].mean()-low
        loss=peak-low
        if loss<.09 or recovery<.07:continue
        phrase=(j-origin)%32==0
        half=(j-origin)%16==0
        # A bass-led return requires more than the kick continuing under a build.
        bass=(gain[1]>.19 and gain[2]>.095 and gain[0]>.055 and
              edge[1]>.10 and bars[i,0]>.35 and change[j]>.105)
        # A ramp may finish just after the kick has already started to recover.
        # Look back up to 16 bars for a quieter beat, then require a full groove.
        kick=bars[i-16:i,0].reshape(4,4).mean(1)
        ramp=(kick.min()<.34 and post[0]-kick.min()>.36 and
              gain[0]>.17 and post[0]>.57 and bars[i,0]>.44 and
              (edge[0]>.08 or edge[3]>.12) and (half or change[j]>.11))
        if not (bass or ramp):continue
        kind='bass return' if bass else 'gradual kick return'
        score=(.14+min(.24,recovery)+min(.12,loss*.55)+min(.17,change[j]*.65)
               +.07*half+.065*phrase+.12*min(1.,max(edge[0],edge[1],edge[3])/.34))
        right=bars[i:i+8,0].reshape(4,2).mean(1)
        strong=(score>=.56 and loss>.13 and recovery>.105 and
                right.min()>.34 and (change[j]>.13 or phrase))
        options.append((bool(strong),float(score),j,kind))
    if not options:return None
    # An optional earlier return must not mask a later qualified second drop.
    eligible=[opt for opt in options if opt[0] and (not existing or opt[2]>existing[0])]
    clear,score,j,kind=max(eligible or options)
    if existing and j<existing[0]:
        clear=False
        why='Earlier return would renumber the existing drop'
    elif not clear:
        why='Possible '+kind+' with limited contrast'
    else:
        why='Eight bars of sustained rhythm after a '+kind
    return dict(beat=int(j),score=round(min(score,.99),3),kind=kind,
                status='detected' if clear else 'review',reason=why)
