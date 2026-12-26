"""Run with python pulse.py PATH [--copies]. No write access to source files."""
from engine import *
import tags, harmony, blend, serato_check, argparse, hashlib, csv, datetime, tempfile

def analyze(path,checks=None,visual=None,profile="Auto"):
    data=path.read_bytes()
    _,frames,_=tags.parse(data)
    meta=tags.objects(frames)
    grid_issue=None
    try:
        grid=tags.grid(meta)
    except ValueError as exc:
        grid=None
        grid_issue=str(exc)
    x=audio(path)
    p,f=features(x)
    result=checked_plan(p,f,grid,profile)
    result["profile"]=profile
    if grid_issue:
        result['warnings'].append(grid_issue)
        if result['cues']:
            result['review_cues']=result['cues']
            result['cues']=[]
    if visual:visual(result,p,frames)
    result.update(file=path.name,sha256=hashlib.sha256(data).hexdigest(),duration=round(len(x)/SR,3))
    if checks:serato_check.review(result,checks)
    harmony.attach(result,x,SR)
    blend.attach(result,x,SR)
    if any(k.startswith('Serato Markers') for k in meta):
        if 'Serato Markers2' in meta and not any(k.startswith('Serato Markers') and k!='Serato Markers2' for k in meta):
            try:
                result['existing_serato_cues']=tags.inspect_cues(meta['Serato Markers2'])
            except (ValueError,UnicodeError,IndexError):
                pass  # Unknown formats remain protected and are never partially displayed.
        result['warnings'].append('Existing Serato markers are protected; saving cues is unavailable for this track.')
    return result

def main():
    ap=argparse.ArgumentParser(description='House cue preview. Originals are read only.')
    ap.add_argument('source',type=Path,help='One MP3 or folder')
    ap.add_argument('--copies',action='store_true',help='Make separate tagged MP3s for eligible tracks')
    ap.add_argument('--auditions',action='store_true',help='Render local stereo WAV crossfades for screened pairs')
    ap.add_argument('--recursive',action='store_true')
    ap.add_argument('--grid-check',type=Path,help='Apply a prior serato-check.json to identical sources')
    ap.add_argument('--out',type=Path,default=Path.home()/'Music'/'Pulse Previews')
    args=ap.parse_args()
    checks=serato_check.references(args.grid_check) if args.grid_check else None
    if args.source and args.source.is_file() and args.source.suffix.lower()=='.mp3':
        batch=[args.source.resolve()]
    elif args.source and args.source.is_dir():
        batch=sorted(p.resolve() for p in args.source.glob('**/*' if args.recursive else '*')
                     if p.is_file() and p.suffix.lower()=='.mp3' and not p.name.startswith('Pulse - ')
                     and not any(part.casefold()=='pulse backups' or part.casefold().startswith('.pulse-save-')
                                 for part in p.relative_to(args.source).parts[:-1]))
    else:ap.error('Select a file or folder')
    if not batch:ap.error('No MP3s found')
    args.out.mkdir(parents=True,exist_ok=True)
    dest=Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-'),dir=args.out))
    print('Results:',dest,flush=True)
    results=[]
    for i,path in enumerate(batch,1):
        print(i,'/',len(batch),path.name,flush=True)
        try:
            r=analyze(path,checks)
        except Exception as exc:
            r=dict(file=path.name,warnings=[str(exc)],cues=[])
        if args.copies and not r['warnings'] and r['cues']:
            target=dest/f'Pulse - {i:03} - {path.name}'
            try:
                tags.export(path,target,r)
                r['copy']=target.name
            except Exception as exc:
                r['warnings'].append(str(exc))
        results.append(r)
        k=r.get('harmony',{})
        print(r.get('bpm','?'),'BPM',len(r['cues']),'cues',
              k['camelot'] if k.get('status')=='estimated' else 'Key needs review',*r['warnings'],flush=True)
        (dest/'plan.json').write_text(json.dumps(results,indent=2),encoding='utf8')
    with (dest/'review.csv').open('w',newline='',encoding='utf-8-sig') as fp:
        w=csv.writer(fp)
        w.writerow(['Track','BPM','Pad','Cue','Time','Milliseconds','Evidence score','Reason','Review notes'])
        for r in results:
            name=r['file']
            if name.lstrip().startswith(('=','+','-','@')):name="'"+name
            for q in r['cues'] or [{}]:
                ms=q.get('ms',0)
                time=f'{ms//60000}:{ms%60000/1000:06.3f}' if q else ''
                w.writerow([name,r.get('bpm'),q.get('pad'),q.get('name'),time,q.get('ms'),q.get('score'),q.get('reason'),' '.join(r['warnings'])])
    with (dest/'builds.csv').open('w',newline='',encoding='utf-8-sig') as fp:
        w=csv.writer(fp)
        w.writerow(['Track','Build','Pad','Decision','Listen at','Bars before drop','Reason','Track notes'])
        for r in results:
            name=r['file']
            if name.lstrip().startswith(('=','+','-','@')):name="'"+name
            for b in r.get('builds') or [dict(status='not assessed',reason='Track on hold')]:
                ms=b.get('ms')
                time=f'{ms//60000}:{ms%60000/1000:06.3f}' if ms is not None else ''
                w.writerow([name,b.get('name'),b.get('pad'),b['status'],time,b.get('bars'),
                            b['reason'],' '.join(r['warnings'])])
    with (dest/'mixouts.csv').open('w',newline='',encoding='utf-8-sig') as fp:
        w=csv.writer(fp)
        w.writerow(['Track','Decision','Pad 8 planned','Listen at','Rhythmic bars','Reason','Notes'])
        for r in results:
            name=r['file']
            if name.lstrip().startswith(('=','+','-','@')):name="'"+name
            out=r.get('mixout',dict(status='not assessed',reason='Track on hold'))
            ms=out.get('ms')
            time=f'{ms//60000}:{ms%60000/1000:06.3f}' if ms is not None else ''
            w.writerow([name,out['status'],'Yes' if out['status']=='detected' else 'No',
                        time,out.get('bars'),out['reason'],' '.join(r['warnings'])])
    with (dest/'returns.csv').open('w',newline='',encoding='utf-8-sig') as fp:
        w=csv.writer(fp)
        w.writerow(['Track','Gradual return','Pad','Play from','Check at','Pattern','Reason'])
        for r in results:
            name=r['file']
            if name.lstrip().startswith(('=','+','-','@')):name="'"+name
            if not r.get('returns'):
                reason='Track on hold' if not r['cues'] else (
                    'Both drop pads filled' if any(q['pad']==7 for q in r['cues'])
                    else 'No additional sustained return found')
                w.writerow([name,'No addition','','','','',reason])
                continue
            for z in r['returns']:
                start=max(0,z['ms']-round(960000/r['bpm']))
                def stamp(ms):return f'{ms//60000}:{ms%60000/1000:06.3f}'
                w.writerow([name,z['status'],z.get('pad'),stamp(start),stamp(z['ms']),z['kind'],z['reason']])
    import listening
    listening.save(dest,results,preview_paths=batch if args.auditions else None)
    print('Finished. Originals untouched.')
if __name__=='__main__':main()
