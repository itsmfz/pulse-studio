"""Local Pulse studio data. Sources are opened read-only."""
import os, json, hashlib, shutil, tempfile, copy, re, base64
from pathlib import Path
import numpy as np
import pulse, tags, engine, audition, listening

ROLES=list(engine.PADS)

def ffmpeg():
    if shutil.which('ffmpeg'):return True
    for root in [Path.home()/'AppData/Local/Microsoft/WinGet/Packages',Path('C:/ffmpeg')]:
        if root.is_dir():
            exe=next(root.glob('Gyan.FFmpeg*/**/bin/ffmpeg.exe' if root.name=='Packages' else 'bin/ffmpeg.exe'),None)
            if exe:
                os.environ['PATH']=str(exe.parent)+os.pathsep+os.environ.get('PATH','')
                return True
    return False

def stamp(ms,precise=True):
    ms=max(0,int(ms))
    return f'{ms//60000:02d}:{ms//1000%60:02d}'+(f'.{ms%1000:03d}' if precise else '')

def visual(r,p,frames):
    for raw in frames:
        try:
            if raw[:4] in (b'TPE1',b'TIT2'):
                t=raw[11:].decode(['latin1','utf16','utf-16-be','utf8'][raw[10]]).strip('\0 ')
                if t:r['artist' if raw[:4]==b'TPE1' else 'title']=t.split('\0')[0]
            elif raw[:4]==b'APIC' and 'art' not in r and len(raw)<6000000:
                j=min([i for i in [raw.find(b'\xff\xd8\xff',11),raw.find(b'\x89PNG\r\n',11)] if i>=0],default=-1)
                if j>0:r['art']=base64.b64encode(raw[j:]).decode()
        except (UnicodeError,IndexError):pass
    bands=np.stack([p[:,:3].sum(1),p[:,3:6].sum(1),p[:,6:].sum(1)],axis=1)
    energy=np.sqrt(bands.sum(1))
    level=np.clip(energy/(np.percentile(energy,99.8)+1e-9),0,1)**.69
    tone=np.sqrt(bands/(np.percentile(bands,96,axis=0)+1e-9))
    mix=tone/(tone.sum(1,keepdims=True)+1e-7)
    spectrum=np.column_stack([level,mix])
    r['wave']=base64.b64encode((spectrum*255).astype('uint8').tobytes()).decode()

def scan(path,checks=None):
    path=Path(path).resolve()
    if not ffmpeg():raise RuntimeError('FFmpeg was not found. Add it to PATH and reopen Pulse.')
    before=path.stat()
    r=pulse.analyze(path,checks,visual)
    if (before.st_size,before.st_mtime_ns)!=signature(path):raise ValueError('Source changed during scan')
    r.update(path=str(path),signature=signature(path),base=copy.deepcopy(r['cues']))
    r.setdefault('title',path.stem)
    r.setdefault('artist','Unknown artist')
    return r

def signature(path):
    s=path.stat()
    return (s.st_size,s.st_mtime_ns)

def current(r):
    try:return signature(Path(r['path']))==tuple(r['signature'])
    except (OSError,KeyError):return False

def state(r):
    if r.get('warnings') or not r.get('base'):return 'Review'
    if r['cues']!=r['base']:return 'Edited'
    return 'Ready'

def change(r,pad,ms=None,name=None,color=None,remove=False,review=False):
    if state(r)=='Review' and not review:raise ValueError('This track is on hold')
    if pad not in range(1,9):raise ValueError('Choose a pad from 1 to 8')
    cues=copy.deepcopy(r.get('review_cues',[]) if review else r['cues'])
    old=next((q for q in cues if q['pad']==pad),None)
    if remove:
        if old:cues.remove(old)
    else:
        if not old:
            if ms is None:raise ValueError('Choose a position first')
            old=dict(name=ROLES[pad-1],color=engine.COLORS[pad-1],pad=pad)
            cues.append(old)
        if name is not None:
            if not name.strip() or len(name)>32 or any(ord(x)<32 for x in name):raise ValueError('Use a cue name of 1 to 32 characters')
            old['name']=name.strip()
        if color is not None:
            if not re.fullmatch('[a-fA-F0-9]{6}',color):raise ValueError('Invalid cue color')
            old['color']=color.lower()
        if ms is not None:
            ms=round(ms)
            if not 0<=ms<round(r['duration']*1000):raise ValueError('Outside the track')
            if any(q!=old and abs(q['ms']-ms)<10 for q in cues):raise ValueError('Another pad occupies this position')
            old.update(ms=ms,beat=round((ms-r.get('anchor_ms',0))*r['bpm']/60000))
        old.update(score=None,reason='Manual edit')
    return sorted(cues,key=lambda q:q['ms'])

def save_json(path,data):
    path=Path(path)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,encoding='utf8',delete=False) as fp:
        json.dump(data,fp,ensure_ascii=False)
    os.replace(fp.name,path)

def public(r):
    return {k:v for k,v in r.items() if k not in ('path','base','wave','art','signature')}

def export(rows,root):
    dest=Path(tempfile.mkdtemp(prefix='Pulse-',dir=root))
    manifest=[]
    for i,r in enumerate(rows,1):
        if state(r)=='Review' or not r['cues']:continue
        src=Path(r['path'])
        target=dest/f'Pulse - {i:03} - {src.name}'
        tags.export(src,target,r)
        manifest.append(dict(public(r),copy=target.name))
        save_json(dest/'plan.json',manifest)
    return dest,len(manifest)

def matches(rows):
    # Analyze using the detected structure, never imply that manual edits re-segment audio.
    return listening.guided_pairs([dict(r,cues=r['base']) if state(r)!='Review' else {} for r in rows])

def preview(rows,pair,root):
    for k in ('out_index','in_index'):
        if not current(rows[pair[k]]):raise ValueError('Source changed. Reimport the track.')
    folder=Path(tempfile.mkdtemp(prefix='mix-',dir=root))
    clip=audition.render(folder,[Path(r['path']) for r in rows],pair,1)
    return str(folder/clip['file']),clip

class Crates:
    """Pulse-only playlists. Paths are identified by the session's stable keys."""
    def __init__(self, session):
        self.session=session
        self.path=session.root/'crates.json'
        self.items=[]
        if self.path.exists():
            data=json.loads(self.path.read_text(encoding='utf8'))
            if data.get('version')!=1 or not isinstance(data.get('crates'),list):
                raise ValueError('Unsupported crates file')
            self.items=data['crates']

    def write(self):
        save_json(self.path,dict(version=1,crates=self.items))

    def create(self,name):
        name=name.strip()
        if not name or len(name)>60 or any(ord(c)<32 for c in name):
            raise ValueError('Crate name must be 1 to 60 characters')
        if any(c['name'].casefold()==name.casefold() for c in self.items):
            raise ValueError('A crate already has that name')
        import uuid
        c=dict(id=uuid.uuid4().hex,name=name,tracks=[])
        self.items.append(c)
        try:self.write()
        except Exception:self.items.pop();raise
        return c

    def rename(self,identity,name):
        name=name.strip()
        if not name or len(name)>60 or any(ord(c)<32 for c in name):
            raise ValueError('Crate name must be 1 to 60 characters')
        if any(c['id']!=identity and c['name'].casefold()==name.casefold() for c in self.items):
            raise ValueError('A crate already has that name')
        c=self.find(identity)
        before=c['name']
        c['name']=name
        try:self.write()
        except Exception:c['name']=before;raise

    def find(self,identity):
        return next(c for c in self.items if c['id']==identity)

    def set_track(self,identity,row,add):
        c=self.find(identity)
        key=self.session.key(row).name
        before=c['tracks'][:]
        if add and key not in c['tracks']:c['tracks'].append(key)
        if not add and key in c['tracks']:c['tracks'].remove(key)
        try:self.write()
        except Exception:c['tracks']=before;raise

    def delete(self,identity):
        c=self.find(identity)
        index=self.items.index(c)
        self.items.pop(index)
        try:self.write()
        except Exception:self.items.insert(index,c);raise

class Session:
    def __init__(self,root):
        self.root=Path(root)
        self.root.mkdir(parents=True,exist_ok=True)
        self.index=self.root/'session.json'
        self.rows=[]
        self.checks={}
    def key(self,r):
        return self.root/(hashlib.sha256(r['path'].encode()).hexdigest()+'.json')
    def save(self,r=None):
        if r:save_json(self.key(r),r)
        save_json(self.index,dict(version=1,tracks=[self.key(x).name for x in self.rows],checks=self.checks))
    def load(self):
        if not self.index.exists():return
        info=json.loads(self.index.read_text(encoding='utf8'))
        self.checks=info.get('checks',{})
        for filename in info['tracks']:
            if not re.fullmatch('[a-f0-9]{64}.json',filename):continue
            try:
                row=json.loads((self.root/filename).read_text(encoding='utf8'))
                if current(row):self.rows.append(row)
            except (OSError,ValueError,KeyError):continue
