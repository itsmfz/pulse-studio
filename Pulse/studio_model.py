"""Local Pulse studio data. Sources are opened read-only."""
import os, json, hashlib, shutil, tempfile, copy, re, base64, datetime, uuid
from pathlib import Path
import numpy as np
import pulse, tags, engine, audition, listening

ROLES=list(engine.PADS)

def music_files(path,recursive=True):
    """Avoid importing Pulse's own backups during a normal folder scan."""
    path=Path(path)
    if not path.is_dir():
        if path.is_file() and path.suffix.lower()=='.mp3':yield path
        return
    files=path.rglob('*') if recursive else path.glob('*')
    for f in files:
        if f.is_file() and f.suffix.lower()=='.mp3' and not any(
                part.casefold()=='pulse backups' or part.casefold().startswith('.pulse-save-')
                for part in f.relative_to(path).parts[:-1]):
            yield f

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

def scan(path,checks=None,profile="Auto"):
    path=Path(path).resolve()
    if not ffmpeg():raise RuntimeError('FFmpeg was not found. Add it to PATH and reopen Pulse.')
    before=path.stat()
    r=pulse.analyze(path,checks,visual,profile)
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

def guide(r):
    """Return the editable local guide without changing the detected analysis."""
    manual=r.get('local_grid')
    return (manual['bpm'],manual['anchor_ms']) if manual else (r['bpm'],r.get('anchor_ms'))

def set_guide(r,bpm,anchor):
    bpm,anchor=float(bpm),float(anchor)
    if not (np.isfinite(bpm) and 60<=bpm<=220 and np.isfinite(anchor) and 0<=anchor<r['duration']*1000):
        raise ValueError('Enter a BPM from 60 to 220 and a beat inside the track.')
    r['local_grid']=dict(bpm=bpm,anchor_ms=round(anchor))

def change(r,pad,ms=None,name=None,color=None,remove=False,review=False):
    if state(r)=='Review' and not review:raise ValueError('This track is on hold')
    if pad not in range(1,9):raise ValueError('Choose a pad from 1 to 8')
    cues=copy.deepcopy(r.get('review_cues',r['cues']) if review else r['cues'])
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
            bpm,anchor=guide(r)
            old.update(ms=ms,beat=round((ms-(anchor or 0))*bpm/60000))
        old.update(score=None,reason='Manual edit')
    return sorted(cues,key=lambda q:q['ms'])

def save_json(path,data):
    path=Path(path)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,encoding='utf8',delete=False) as fp:
        json.dump(data,fp,ensure_ascii=False)
    os.replace(fp.name,path)

def public(r):
    return {k:v for k,v in r.items() if k not in ('path','base','wave','art','signature','backup','backup_hash','previous_cues','tags','rating')}

def save_original(row):
    """Back up and verify one original before replacing it with a tagged file."""
    if state(row)=='Review' or not row['cues']:
        raise ValueError('This track is on hold or has no cues to save.')
    source=Path(row['path'])
    if source.is_symlink() or not source.is_file():
        raise ValueError('Choose an available regular MP3 file.')
    before=source.stat()
    if before.st_nlink>1:
        raise ValueError('This file has multiple hard links. Make a separate copy first.')
    if (before.st_size,before.st_mtime_ns)!=tuple(row['signature']):
        raise ValueError('Source changed since analysis. Reimport it before saving.')
    backup_folder=source.parent/'Pulse Backups'
    backup_folder.mkdir(exist_ok=True)
    backup=backup_folder/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:8]+'-'+source.name)
    digest=hashlib.sha256()
    with source.open('rb') as src,backup.open('xb') as dst:
        while True:
            block=src.read(1024*1024)
            if not block:break
            dst.write(block)
            digest.update(block)
        dst.flush()
        os.fsync(dst.fileno())
    if digest.hexdigest()!=row['sha256'] or hashlib.sha256(backup.read_bytes()).hexdigest()!=row['sha256']:
        raise ValueError('Source changed during backup. The original was not replaced.')
    with tempfile.TemporaryDirectory(prefix='.pulse-save-',dir=source.parent) as temp:
        candidate=Path(temp)/source.name
        tags.export(source,candidate,row,owned_cues=row.get('written_cues'))
        with candidate.open('rb+') as fp:
            fp.flush()
            os.fsync(fp.fileno())
        shutil.copystat(source,candidate)
        current=source.stat()
        if (current.st_size,current.st_mtime_ns)!=(before.st_size,before.st_mtime_ns) or hashlib.sha256(source.read_bytes()).hexdigest()!=row['sha256']:
            raise ValueError('Source changed during saving. The original was not replaced.')
        expected=hashlib.sha256(candidate.read_bytes()).hexdigest()
        os.replace(candidate,source)
    try:
        actual=hashlib.sha256(source.read_bytes()).hexdigest()
    except OSError as exc:
        raise IOError('Cues may have been saved, but the file could not be verified. Original backup: '+str(backup)) from exc
    if actual!=expected:
        raise IOError('Saved file did not verify. Original backup: '+str(backup))
    return dict(sha256=actual,signature=signature(source),backup=str(backup))

def export(rows,root):
    dest=Path(tempfile.mkdtemp(prefix='Pulse-',dir=root))
    manifest=[]
    for i,r in enumerate(rows,1):
        if state(r)=='Review' or not r['cues']:continue
        src=Path(r['path'])
        target=dest/f'Pulse - {i:03} - {src.name}'
        tags.export(src,target,r,owned_cues=r.get("written_cues"))
        manifest.append(dict(public(r),copy=target.name))
        save_json(dest/'plan.json',manifest)
    return dest,len(manifest)

def matches(rows,bars=0,scope=None):
    import prep
    # Existing markers block writing, but do not invalidate otherwise sound,
    # read-only audio analysis. All other warnings still block transitions.
    marker_warnings={'Existing markers protected. No copy exported.',
                     'Existing Serato markers are protected; saving cues is unavailable for this track.'}
    def eligible(r):
        return bool(r.get('base') and r.get('phrases') and
                    all(w in marker_warnings for w in r.get('warnings',[])))
    if bars not in (0,8,16,32):raise ValueError('Invalid blend length')
    return listening.guided_pairs([prep.timing(r,bars) if eligible(r) and (scope is None or i in scope) else {}
                                   for i,r in enumerate(rows)])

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
        self.unavailable=[]
    def key(self,r):
        return self.root/(hashlib.sha256(r['path'].encode()).hexdigest()+'.json')
    def save(self,r=None):
        if r:
            if self.key(r).name in self.unavailable:
                raise ValueError('The previous session entry is protected because its track is unavailable or changed.')
            save_json(self.key(r),r)
        names=[self.key(x).name for x in self.rows]
        save_json(self.index,dict(version=1,tracks=names+[n for n in self.unavailable if n not in names],checks=self.checks))
    def load(self):
        if not self.index.exists():return
        info=json.loads(self.index.read_text(encoding='utf8'))
        self.checks=info.get('checks',{})
        self.rows.clear()
        self.unavailable=[]
        for filename in info['tracks']:
            if not re.fullmatch('[a-f0-9]{64}.json',filename):continue
            try:
                row=json.loads((self.root/filename).read_text(encoding='utf8'))
                if current(row):self.rows.append(row)
                else:self.unavailable.append(filename)
            except (OSError,ValueError,KeyError,TypeError):self.unavailable.append(filename)
