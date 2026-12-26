"""Compare reviewed cue references with an offline Pulse plan, without changing audio.

Only pads explicitly listed in the reference are scored. A null reference means
the reviewer confirmed that pad should be empty. Tracks on hold are reported
separately rather than being silently counted as correct or as ordinary misses.
"""
import argparse
import re
import statistics
import json
import math
from pathlib import Path


def evaluate(reference, plan, tolerance_ms=250):
    if not isinstance(tolerance_ms, (int, float)) or not math.isfinite(tolerance_ms) or tolerance_ms < 0:
        raise ValueError('Tolerance must be a non-negative number of milliseconds')
    if not isinstance(reference, list) or not isinstance(plan, list):
        raise ValueError('Reference and plan must each be a JSON list')
    by_file = {}
    for row in plan:
        if not isinstance(row, dict):
            raise ValueError('Each plan entry must be an object')
        name = row.get('file')
        if not isinstance(name, str) or not name or name in by_file:
            raise ValueError('Plan must contain a unique file name for each track')
        by_file[name] = row
    details, missing, seen = [], [], set()
    for ref in reference:
        if not isinstance(ref, dict):
            raise ValueError('Each reference entry must be an object')
        name, pads = ref.get('file'), ref.get('pads')
        if not isinstance(name, str) or not name or name in seen or not isinstance(pads, dict):
            raise ValueError('Each reference needs a unique file name and a pads object')
        seen.add(name)
        for pad, ms in pads.items():
            if pad not in tuple(str(i) for i in range(1, 9)) or (ms is not None and
                    (isinstance(ms, bool) or not isinstance(ms, (int, float)) or not math.isfinite(ms) or ms < 0)):
                raise ValueError(f'Invalid reference pad or timestamp in {name}')
        row = by_file.get(name)
        if row is None:
            missing.append(name)
            continue
        if row.get('warnings'):
            details.append(dict(file=name, status='held', reason='; '.join(row['warnings'])))
            continue
        cues = {}
        for cue in row.get('cues', []):
            pad, ms = cue.get('pad'), cue.get('ms')
            if isinstance(pad, bool) or not isinstance(pad, int) or pad not in range(1, 9) or pad in cues or isinstance(ms, bool) or not isinstance(ms, (int, float)) or not math.isfinite(ms) or ms < 0:
                raise ValueError(f'Invalid or duplicate predicted cue in {name}')
            cues[pad] = ms
        for pad, expected in pads.items():
            actual = cues.get(int(pad))
            if expected is None:
                outcome = 'correctly_empty' if actual is None else 'extra'
            elif actual is None:
                outcome = 'missed'
            elif abs(actual-expected) <= tolerance_ms:
                outcome = 'matched'
            else:
                outcome = 'misplaced'
            details.append(dict(file=name, pad=int(pad), status=outcome, expected_ms=expected,
                                actual_ms=actual, error_ms=None if expected is None or actual is None else actual-expected))
    counts = {key: sum(x['status'] == key for x in details) for key in
              ('matched', 'correctly_empty', 'extra', 'missed', 'misplaced', 'held')}
    by_pad = {str(pad): {status: sum(x.get('pad') == pad and x['status'] == status for x in details)
                        for status in ('matched', 'correctly_empty', 'extra', 'missed', 'misplaced')}
              for pad in range(1, 9) if any(x.get('pad') == pad for x in details)}
    true_positive = counts['matched']
    false_positive = counts['extra'] + counts['misplaced']
    false_negative = counts['missed'] + counts['misplaced']
    precision = true_positive/(true_positive+false_positive) if true_positive+false_positive else None
    recall = true_positive/(true_positive+false_negative) if true_positive+false_negative else None
    return dict(tolerance_ms=tolerance_ms, counts=counts, by_pad=by_pad, precision=precision, recall=recall,
                missing_from_plan=missing, details=details)


def summarize(details):
    from math import ceil
    counts={s:sum(d['status']==s for d in details) for s in
            ('matched','missed','extra','misplaced','correctly_empty','held')}
    errors=sorted(abs(d['error_ms']) for d in details if d.get('error_ms') is not None)
    tp=counts['matched']
    predicted=tp+counts['extra']+counts['misplaced']
    expected=tp+counts['missed']+counts['misplaced']
    return dict(counts=counts,precision=tp/predicted if predicted else None,
                recall=tp/expected if expected else None,
                median_abs_ms=statistics.median(errors) if errors else None,
                p95_abs_ms=errors[ceil(.95*len(errors))-1] if errors else None)


def report(reference,plan,tolerance_ms=250):
    """Use exact file identity for blind reviews, retaining the original filename API."""
    if not isinstance(reference,list) or not reference or not all(isinstance(r,dict) for r in reference):
        raise ValueError('Choose a non-empty review list.')
    hashed=any('sha256' in r for r in reference)
    if hashed:
        if not all(isinstance(r.get('sha256'),str) and re.fullmatch('[0-9a-f]{64}',r['sha256']) for r in reference):
            raise ValueError('All blind reviews must include a valid file hash.')
        reference=[dict(r,file=r['sha256']) for r in reference]
        requested={r['file'] for r in reference}
        plan=[dict(p,file=p['sha256']) for p in plan if p.get('sha256') in requested]
    if any(not r.get('pads') for r in reference):
        raise ValueError('Mark at least one pad per reviewed track.')
    result=evaluate(reference,plan,tolerance_ms)
    by_id={r['file']:r for r in reference}
    missing=set(result['missing_from_plan'])
    held={d['file'] for d in result['details'] if d['status']=='held'}
    groups={'genre':{},'split':{},'pad':{}}
    full=0
    for name,r in by_id.items():
        if name in missing:continue
        complete=len(r['pads'])==8
        full+=complete
        genre=str(r.get('genre') or 'Unspecified').strip() or 'Unspecified'
        split=('holdout' if int(name[:8],16)%5==0 else 'development') if hashed else 'unsplit'
        for field,label in [('genre',genre),('split',split)]:
            groups[field].setdefault(label,set()).add(name)
    for field in ('genre','split'):
        for label,names in groups[field].items():
            details=[d for d in result['details'] if d['file'] in names]
            groups[field][label]=dict(tracks=len(names),**summarize(details))
    for pad in result['by_pad']:
        groups['pad'][pad]=summarize([d for d in result['details'] if d.get('pad')==int(pad)])
    covered=len(reference)-len(missing)
    result.update(coverage=dict(references=len(reference),found=covered,fully_reviewed=full,
                                held=len(held),held_rate=len(held)/covered if covered else None),
                  breakdown=groups,overall=summarize(result['details']),identity='sha256' if hashed else 'filename')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path, help='Manually reviewed cue references (JSON)')
    parser.add_argument('plan', type=Path, help='Pulse plan.json from local analysis')
    parser.add_argument('--tolerance-ms', type=float, default=250)
    args = parser.parse_args()
    result = report(json.loads(args.reference.read_text(encoding='utf8')),
                      json.loads(args.plan.read_text(encoding='utf8')), args.tolerance_ms)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
