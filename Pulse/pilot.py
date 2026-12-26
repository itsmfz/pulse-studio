"""Read-only corpus run. Save detector predictions and timing, never audio."""
import argparse
import concurrent.futures
import time
from pathlib import Path

import studio_model as model


def analyze(path):
    start = time.monotonic()
    try:
        row = model.scan(path)
        result = {k: row[k] for k in ('file','sha256','duration','bpm','warnings','cues','profile')}
        result['existing_markers'] = len(row.get('existing_serato_cues', []))
    except Exception as exc:
        result = dict(file=path.name, warnings=[str(exc)], cues=[], failed=True)
    result['elapsed_s'] = round(time.monotonic()-start, 3)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--workers',type=int,choices=(1,2,3,4),default=1)
    args=parser.parse_args()
    files=sorted(model.music_files(args.folder))
    if not files or not model.ffmpeg():
        parser.error('MP3s and FFmpeg required')
    args.output.mkdir(parents=True,exist_ok=False)
    result=[]
    start=time.monotonic()
    with concurrent.futures.ProcessPoolExecutor(args.workers) as pool:
        for item in pool.map(analyze,files):
            result.append(item)
            model.save_json(args.output/'plan.json',result)
            print(len(result),'/',len(files),flush=True)
    counts=dict(total=len(files),failed=sum(bool(x.get('failed')) for x in result),
                held=sum(bool(x['warnings']) and not x.get('failed',False) for x in result),
                ready=sum(not x['warnings'] and bool(x['cues']) for x in result),
                existing_hot_cues=sum(bool(x.get('existing_markers')) for x in result),
                unique_files=len({x['sha256'] for x in result if 'sha256' in x}),
                wall_seconds=round(time.monotonic()-start,1))
    model.save_json(args.output/'summary.json',counts)
    print(counts)


if __name__=='__main__':
    main()
