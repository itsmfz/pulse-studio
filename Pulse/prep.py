"""Local review, library recovery and non-destructive interchange."""
import base64
import copy
import hashlib
import json
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np
import studio_model as model


def wave(row):
    return np.frombuffer(base64.b64decode(row['wave']), dtype=np.uint8).reshape(-1,4)


def metrics(row):
    frames = wave(row)
    level = frames[:,0].astype(float)
    energy = round(100*np.mean(level)/(np.percentile(level,95)+1))
    scores = [q['score'] for q in row['base'] if q.get('score') is not None]
    return dict(energy=min(100,energy), confidence=round(100*np.mean(scores)) if scores else None,
                fingerprint=hashlib.sha256(frames.tobytes()).hexdigest(),
                peaks=np.maximum.reduceat(frames[:,0],np.arange(min(512,len(frames)))*len(frames)//min(512,len(frames))).tolist())


def bass_overlap(rows, pair, cache):
    signals=[]
    for idx, start, end in [('out_index','start_ms','end_ms'),('in_index','launch_ms','drop_ms')]:
        row=rows[pair[idx]]
        if pair[idx] not in cache:
            data=wave(row).astype(float)
            bass=data[:,0]*data[:,1]
            cache[pair[idx]]=bass,max(500,np.percentile(bass,65))
        bass,threshold=cache[pair[idx]]
        scale=len(data)/(row['duration']*1000)
        parts=np.array_split(bass[round(scale*pair[start]):round(scale*pair[end])],pair['bars'])
        signals.append(np.array([np.mean(p) if len(p) else 0 for p in parts])>threshold)
    return (np.flatnonzero(signals[0]&signals[1])+1).tolist()


def timing(row, bars=0):
    """Keep measured regions when unchanged. Never reuse evidence for moved windows."""
    cues=row.get('review_cues',row['cues'])
    plan=copy.deepcopy(row['phrases'])
    original={q['pad']:q['ms'] for q in row['base']}
    current={q['pad']:q['ms'] for q in cues}
    if not bars and all(current.get(p)==original.get(p) for p in (4,8)):
        return dict(row,cues=cues)
    bar=240000/row['bpm']
    def moved(pad):
        return current.get(pad)!=original.get(pad)
    out=plan.get('exit')
    if moved(8) and 8 not in current:
        plan['exit']=None
    elif out or moved(8):
        width=bars or (out or {}).get('bars',16)
        if moved(8) or width!=out['bars']:
            end=round(current[8]+bar*width) if moved(8) else out['end_ms']
            start=current[8] if moved(8) else round(end-bar*width)
            plan['exit']=dict(ms=start,end_ms=end,bars=width,support='custom') if 0<=start<end<=row['duration']*1000 else None
    if bars or moved(4):
        entries=[]
        for width in ([bars] if bars else (8,16,32)):
            if 4 not in current:
                break
            end=current[4]
            start=round(end-width*bar)
            if start>=0 and end+4*bar<=row['duration']*1000:
                entries.append(dict(ms=start,end_ms=end,bars=width,target='DROP 1',support='custom',
                                    beat=round((start-(row.get('anchor_ms') or 0))*4/bar)))
        plan['entries']=entries
    return dict(row,phrases=plan,cues=cues)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def restore(row):
    source=Path(row['path'])
    backup=Path(row['backup'])
    if (backup.parent!=source.parent/'Pulse Backups' or backup.is_symlink() or
            source.is_symlink() or source.stat().st_nlink!=1 or not model.current(row)):
        raise ValueError('Check the original and backup locations.')
    with tempfile.TemporaryDirectory(prefix='.pulse-save-',dir=source.parent) as folder:
        temp=Path(folder)/source.name
        temp.write_bytes(backup.read_bytes())
        if digest(temp)!=row['backup_hash'] or digest(source)!=row['sha256'] or not model.current(row):
            raise ValueError('File changed. Restore cancelled.')
        os.replace(temp,source)
    if digest(source)!=row['backup_hash']:
        raise IOError('Could not verify restoration. Check '+str(backup))
    return dict(signature=model.signature(source),sha256=row['backup_hash'])


def relink(session,crates,identity,path):
    if identity not in session.unavailable or not re.fullmatch(r'[a-f0-9]{64}\.json',identity):
        raise ValueError('Choose a missing track.')
    row=json.loads((session.root/identity).read_text(encoding='utf8'))
    path=Path(path).resolve()
    before=model.signature(path)
    if path.suffix.lower()!='.mp3' or digest(path)!=row['sha256'] or before!=model.signature(path):
        raise ValueError('Select an exact copy of the missing MP3.')
    row.update(path=str(path),signature=before,file=path.name)
    key=session.key(row).name
    if key!=identity and (session.root/key).exists():
        raise ValueError('This location already has saved edits.')
    previous=copy.deepcopy(crates.items)
    session.rows.append(row)
    session.unavailable.remove(identity)
    try:
        for c in crates.items:
            c['tracks']=[key if x==identity else x for x in c['tracks']]
        crates.write()
        session.save(row)
    except Exception:
        session.rows.pop()
        session.unavailable.append(identity)
        crates.items=previous
        crates.write()
        raise


def interchange(rows,folder):
    dest=Path(tempfile.mkdtemp(prefix='Pulse-Set-',dir=folder))
    root=ET.Element('DJ_PLAYLISTS',Version='1.0.0')
    ET.SubElement(root,'PRODUCT',Name='Pulse Studio',Version='2.1',Company='Pulse Studio')
    collection=ET.SubElement(root,'COLLECTION',Entries=str(len(rows)))
    playlists=ET.SubElement(root,'PLAYLISTS')
    parent=ET.SubElement(playlists,'NODE',Type='0',Name='ROOT',Count='1')
    playlist=ET.SubElement(parent,'NODE',Type='1',Name='Pulse Set',KeyType='0',Entries=str(len(rows)))
    paths=[]
    for i,r in enumerate(rows,1):
        path=Path(r['path'])
        paths.append(str(path))
        track=ET.SubElement(collection,'TRACK',TrackID=str(i),Name=r['title'],Artist=r['artist'],
            Location=path.as_uri().replace('file:///','file://localhost/',1),AverageBpm=str(r['bpm']),
            TotalTime=str(round(r['duration'])),Kind='MP3 File')
        ET.SubElement(playlist,'TRACK',Key=str(i))
        if model.state(r)=='Review':
            continue
        for c in r['cues']:
            rgb=bytes.fromhex(c['color'])
            ET.SubElement(track,'POSITION_MARK',Name=c['name'],Type='0',Start=f"{c['ms']/1000:.3f}",
                Num=str(c['pad']-1),Red=str(rgb[0]),Green=str(rgb[1]),Blue=str(rgb[2]))
    ET.ElementTree(root).write(dest/'Pulse.xml',encoding='utf-8',xml_declaration=True)
    (dest/'Pulse.m3u8').write_text('\n'.join(paths)+'\n',encoding='utf8')
    return dest
