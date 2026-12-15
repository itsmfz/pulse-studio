"""Local key estimation and conservative Camelot matching. No audio writes."""
import numpy as np

NAMES=('C','Db','D','Eb','E','F','F#','G','Ab','A','Bb','B')
# Tonic pitch classes with C=0, first the 12 major keys then the 12 minor keys.
def code(k):
    return str(1+((7*(k%12)+(7 if k<12 else 4))%12))+('B' if k<12 else 'A')

def label(k):
    return NAMES[k%12]+(' major' if k<12 else ' minor')

def relation(a,b):
    if not a or not b:return None
    if a==b:return 'Same key'
    if a[:-1]==b[:-1]:return 'Relative keys'
    if a[-1]==b[-1] and (int(a[:-1])-int(b[:-1]))%12 in (1,11):return 'Adjacent keys'
    return None

def normalize(x):
    return x/(np.linalg.norm(x,axis=-1,keepdims=True)+1e-10)

def profiles(major,minor):
    v=np.array([np.roll(p,i) for p in (major,minor) for i in range(12)],float)
    return normalize(v-v.mean(1,keepdims=True))

# Relative importance of chord tones and scale tones in candidate keys.
TONAL=profiles([6,0,2,0,4,2,0,5,0,2,0,1.5],[6,0,2,4,0,2,0,5,2,0,2.5,.5])
SCALE=profiles([3,0,1,0,2,1,0,2,0,1,0,1],[3,0,1,2,0,1,0,2,1,0,1,.15])
ROOT=profiles([5,0,0,0,1,1,0,2,0,1,0,0],[5,0,0,1,0,1,0,2,1,0,1,0])

def chroma(audio,sr=16000,offset=0):
    """Peak-interpolated spectra. Separate low and upper registers before pooling."""
    n=8192
    hop=int(.24*sr)
    if len(audio)<n+offset:return None
    blocks=np.lib.stride_tricks.sliding_window_view(audio[offset:],n)[::hop]
    taper=np.hanning(n).astype('f')
    rows=[]
    for j in range(0,len(blocks),192):
        amp=np.abs(np.fft.rfft(blocks[j:j+192]*taper))[:,:int(2520*n/sr)]
        peak=amp[:,1:-1]
        high=amp.max(axis=1,keepdims=True)
        keep=(peak>amp[:,:-2])&(peak>=amp[:,2:])&(peak>high*.012)
        ii,kk=np.where(keep)
        kk+=1
        left,center,right=[np.log(amp[ii,kk+b]+1e-12) for b in (-1,0,1)]
        hz=(kk+np.clip(.5*(left-right)/np.minimum(left-2*center+right,-1e-7),-.5,.5))*sr/n
        ok=(hz>=43)&(hz<2500)
        rows.append((ii[ok]+j,hz[ok],amp[ii[ok],kk[ok]]))
    ix,hz,mag=(np.concatenate(v) for v in zip(*rows))
    if len(mag)<50 or mag.max()<1e-4:return None
    note=69+12*np.log2(hz/440.)
    weight=mag.astype(float)**.78
    tune_w=weight*((hz>95)&(hz<1250))
    ph=(np.exp(2j*np.pi*note)*tune_w).sum()/(tune_w.sum()+1e-10)
    offset_note=np.angle(ph)/(2*np.pi) if abs(ph)>.12 else 0.
    note-=offset_note
    pc=np.rint(note).astype(int)%12
    w=weight*np.exp(-.5*((note-np.rint(note))/.285)**2)
    def fold(weights):
        return np.bincount(ix*12+pc,weights,minlength=12*len(blocks)).reshape(-1,12)
    mid=fold(w*(hz>=105)*np.minimum(1,(850/hz)**.8))
    bass=fold(w*(hz<165))
    times=(offset+n/2+np.arange(len(blocks))*hop)/sr
    return mid,bass,times,float(abs(ph)),round(float(offset_note)*100)

def rank(mid,bass):
    a=normalize(mid.mean(axis=0)-mid.mean())
    b=normalize(bass.mean(axis=0)-bass.mean())
    return (.59*TONAL+.25*SCALE)@a+.16*(ROOT@b)

def estimate(data):
    unknown=dict(status='uncertain',key=None,camelot=None,reason='Too little pitched audio')
    if data is None:return unknown
    mid,bass,times,purity,cents=data
    level=mid.sum(1)
    use=level>max(1e-6,np.percentile(level,85)*.18)
    if use.sum()<20:return unknown
    # Normalize frames individually so a loud passage cannot dictate the whole key.
    m=normalize(mid[use]); b=normalize(bass[use])
    scores=rank(m,b)
    winner,alt=map(int,np.argsort(-scores)[:2])
    margin=scores[winner]-scores[alt]
    chunks=(times[use]//12).astype(int)
    votes=[]
    for chunk in np.unique(chunks):
        live=chunks==chunk
        if live.sum()>=15:
            v=rank(m[live],b[live])
            if v.max()>=.35:votes.append(int(v.argmax()))
    share=votes.count(winner)/max(1,len(votes))
    distribution=m.mean(0)/m.mean(0).sum()
    strong=int((distribution>.075).sum())
    why=''
    if purity<.13 or strong<3 or distribution.max()>.62 or scores[winner]<.49:
        why='Weak tonal evidence'
    elif len(votes)<2:why='Too few tonal sections'
    elif margin<.055:why='Competing keys'
    elif share<.40:why='Key varies across sections'
    elif abs(cents)>33:why='Tuning far from standard pitch'
    return dict(status='review' if why else 'estimated',key=label(winner),camelot=code(winner),
                alternate=label(alt),alternate_code=code(alt),reason=why,margin=round(float(margin),3),
                agreement=round(share,3),windows=len(votes),tuning_cents=cents,
                pitch_focus=round(purity,3),fit=round(float(scores[winner]),3))

def analyze(audio,sr=16000):
    return estimate(chroma(audio,sr))

def attach(result, audio, sr=16000, *, observations=None):
    """Recheck the key with a half-hop offset and assess the exact blend regions."""
    if observations is None:
        observations=[chroma(audio,sr,offset) for offset in (0,round(.12*sr))]
    def assess(lo=None,hi=None):
        votes=[]
        for obs in observations:
            if obs is not None and lo is not None:
                m,b,t,p,c=obs
                ok=(t>=lo/1000)&(t<hi/1000)
                obs=(m[ok],b[ok],t[ok]-lo/1000,float(p),int(c))
            votes.append(estimate(obs))
        first,other=votes
        if first['status']=='estimated' and (other['status']!='estimated' or first['camelot']!=other['camelot']):
            first.update(status='review',reason='Estimate changed on repeat')
        return first
    result['harmony']=assess()
    regions={}
    m=result.get('phrases',{})
    for w in [m.get('exit')]+list(m.get('entries',[])):
        if w and w.get('target','DROP 1')=='DROP 1':
            regions[str(w['ms'])+'-'+str(w['end_ms'])]=assess(w['ms'],w['end_ms'])
    result['key_regions']=regions

def compatibility(a,b,out,w):
    """Do not promote an uncertain or incompatible whole-track pairing."""
    ka,kb=a.get('harmony',{}),b.get('harmony',{})
    if any(k.get('status')!='estimated' for k in (ka,kb)):return None
    how=relation(ka['camelot'],kb['camelot'])
    if not how or abs(ka.get('tuning_cents',0)-kb.get('tuning_cents',0))>25:return None
    local=[]
    for r,k,q in [(a,ka,out),(b,kb,w)]:
        section=r.get('key_regions',{}).get(str(q['ms'])+'-'+str(q['end_ms']),{})
        if section.get('status')=='estimated':
            if section['camelot']!=k['camelot']:return None
            local.append(section['camelot'])
    return dict(from_key=ka['camelot'],to_key=kb['camelot'],relation=how,
                scope='Both sections agree' if len(local)==2 else 'Track keys only')
