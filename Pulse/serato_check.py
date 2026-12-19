"""Compare Pulse copies after Serato analysis. Optional fresh copies from clean sources."""
from pathlib import Path
import argparse, hashlib, json, tempfile
if __package__:
    from . import tags
else:
    import tags

def offsets(cues,grid):
    g,bpm=grid
    if not 95<=bpm<=190 or g<0:raise ValueError('Grid outside supported range')
    period=60000/bpm
    entries=[]
    for q in cues:
        beat=round((q['ms']-g*1000)/period)
        aim=round(g*1000+beat*period)
        entries.append(dict(pad=q['pad'],name=q['name'],ms=q['ms'],grid_ms=aim,
                            offset_ms=q['ms']-aim,beat_in_bar=1+beat%4))
    return entries

def decision(entries):
    if not entries:return 'No cues'
    diffs=[e['offset_ms'] for e in entries]
    if any(e['beat_in_bar']!=1 or e['grid_ms']<0 for e in entries):return 'Downbeat conflict'
    if max(map(abs,diffs))>50:return 'Large offset'
    if max(diffs)-min(diffs)>12:return 'Drift'
    if max(map(abs,diffs))<=5:return 'Aligned'
    return 'Consistent offset'

def read_copy(path,plan):
    _,items,audio=tags.parse(path.read_bytes())
    meta=tags.objects(items)
    grid=tags.grid(meta)
    if not grid:raise ValueError('No analyzed grid')
    if 'Serato Markers2' not in meta:raise ValueError('Missing cue container')
    got=tags.read_new_cues(meta['Serato Markers2'])
    expected=sorted((q['pad'],q['ms'],q['color'],q['name']) for q in plan['cues'])
    if sorted(got)!=expected:raise ValueError('Markers differ from the saved plan')
    entries=offsets(plan['cues'],grid)
    return dict(status=decision(entries),cues=entries,grid=grid),audio

def check(folder,dest,originals=None):
    plans=json.loads((folder/'plan.json').read_text(encoding='utf8'))
    sources={}
    if originals is not None:
        for f in originals.rglob('*.mp3'):
            if not f.is_symlink() and f.is_file():sources.setdefault(f.name,[]).append(f)
    report=[]
    for i,plan in enumerate(plans,1):
        if not plan.get('copy'):continue
        item=dict(file=plan['file'],sha256=plan['sha256'])
        report.append(item)
        try:
            path=(folder/plan['copy']).resolve()
            if path.parent!=folder.resolve() or path.suffix.lower()!='.mp3':raise ValueError('Expected a local MP3 copy')
            result,audio=read_copy(path,plan)
            item.update(result)
            if originals is None:continue
            files=sources.get(plan['file'],[])
            if len(files)!=1:raise ValueError('Missing or ambiguous original')
            f=files[0]
            raw=f.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=plan['sha256'] or tags.parse(raw)[2]!=audio:
                raise ValueError('Original hash or audio mismatch')
            item['audio_verified']=True
            if result['status']!='Consistent offset':continue
            if plan.get('warnings') or not plan.get('cues'):raise ValueError('Plan held for review')
            corrected=[dict(q,ms=row['grid_ms']) for q,row in zip(plan['cues'],result['cues'])]
            target=dest/f'Pulse - Aligned {i:03} - {f.name}'
            tags.export(f,target,dict(plan,cues=corrected))
            item['new_copy']=target.name
        except (OSError,ValueError,IndexError,KeyError,TypeError) as exc:
            item.update(status='Review',reason=str(exc))
    (dest/'serato-check.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report

def references(path):
    entries=json.loads(path.read_text(encoding='utf8'))
    result={}
    for entry in entries:
        key=entry['sha256']
        if key in result:raise ValueError('Duplicate track in grid check')
        result[key]=entry
    return result

def review(r,checks):
    """Only block suspect exports. Never take a new timestamp from a report."""
    ref=checks.get(r['sha256'])
    if not ref or not r['cues']:return
    status=ref['status']
    if status!='Review' and ref.get('grid'):
        status=decision(offsets(r['cues'],ref['grid']))
    r['serato_review']=status
    if status=='Aligned':return
    r['warnings'].append('Serato check: '+status+'. See serato-check.json before exporting.')
    r['review_cues']=r['cues']
    r['cues']=[]
    for key in ('phrases','builds','returns','mixout'):r.pop(key,None)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path,help='Pulse output containing original plan.json and Serato-analyzed copies')
    ap.add_argument('--align-from',type=Path,help='Optional clean backup folder. Make new copies only for small consistent offsets')
    ap.add_argument('--out',type=Path,default=Path.home()/'Music'/'Pulse Previews')
    args=ap.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    dest=Path(tempfile.mkdtemp(prefix='Grid-check-',dir=args.out))
    print('Results',dest)
    for item in check(args.folder,dest,args.align_from):
        print(item['file'],item['status'],item.get('reason',''),item.get('new_copy',''))
