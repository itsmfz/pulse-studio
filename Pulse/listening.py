"""Offline listening guide and structured export. No audio or external resources."""
from html import escape
import json
if __package__:
    from . import blend
    from .phrases import matches
else:
    import blend
    from phrases import matches

def stamp(ms):
    return f'{ms//60000}:{ms%60000/1000:06.3f}'

def title(row):
    return escape(row['file'].rsplit('.',1)[0])

def at(r,ms):
    return next((q['pad'] for q in r['cues'] if q['ms']==ms),None)

def position(r,ms):
    pad=at(r,ms)
    return stamp(ms)+(f' <em>Pad {pad}</em>' if pad else '')

def pair_html(rows,p):
    a,b=rows[p['out_index']],rows[p['in_index']]
    keys=''
    if 'relation' in p:
        badge='ok' if p['scope']=='Both sections agree' else 'warn'
        keys=f"""<td><b>{p['from_key']} &rarr; {p['to_key']}</b><br>{p['relation']}<br><span class="{badge}">{p['scope']}</span></td>"""
    return f"""<tr><td><strong>{title(a)}</strong><br>{position(a,p['start_ms'])}</td>
    <td><strong>{title(b)}</strong><br>{position(b,p['launch_ms'])}</td>{keys}
    <td>{p['bars']} bars at {a['bpm']:.2f} BPM<br>B {p['tempo_change']:+.2f}%</td>
    <td>{stamp(p['end_ms'])} on A<br>{stamp(p['drop_ms'])} on B</td>
    <td>{escape(p['support'])}</td></tr>"""

def key_text(r):
    k=r.get('harmony',{})
    if k.get('status')!='estimated':return '<span class="warn">Review key</span>'
    return f"<em>{k['camelot']}</em> {k['key']}"

def key_note(r):
    k=r.get('harmony',{})
    if not k.get('key'):return escape(k.get('reason','Key unavailable'))
    vote=f"{k['agreement']:.0%} agreement across {k['windows']} tonal sections"
    if k['status']=='estimated':return vote
    return f"{escape(k['reason'])}. Check {k['key']} ({k['camelot']}) or {k['alternate']} ({k['alternate_code']}). {vote}"

def table(labels,rows):
    return '<div class="scroll"><table><thead><tr>'+''.join(f'<th>{v}</th>' for v in labels)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'

def detail(r):
    m=r.get('phrases')
    warnings=' '.join(r.get('warnings',[]))
    msg=f'<p>{key_note(r)}</p>'
    if warnings:msg+=f'<p class="warn">{escape(warnings)}</p>'
    if not m or not m['sections']:
        return '<details class=track><summary>'+title(r)+' '+key_text(r)+' · Check grid</summary>'+msg+'</details>'
    bars=sum(q['bars'] for q in m['sections'])
    out=m['exit']
    note='No qualifying late blend'
    if out:note=f"{out['bars']}-bar blend at {stamp(out['ms'])}"
    h=f"<details class=track><summary>{title(r)} {key_text(r)} <span>{r['bpm']:.2f} BPM · {note}</span></summary>"+msg
    lines=[]
    for q in m['sections']:
        kind=q['bars'] if q['bars'] in (8,16,32) else 0
        label=escape(f"{stamp(q['ms'])} · {q['change']} · {q['bars']} bars")
        lines.append(f"""<div class="c{kind}" style="flex:{q['bars']}" title="{label}">{q['bars'] if q['bars']/bars>.04 else ''}</div>""")
    h+='<div class="strip">'+''.join(lines)+'</div>'
    if out:
        h+=f"<p><b>Try blending</b> from {position(r,out['ms'])} to {stamp(out['end_ms'])} · {out['bars']} bars · {out['support']}</p>"
    if m['entries']:
        lines=[]
        for q in m['entries']:
            lines.append(f"<tr><td>{q['target']} · {stamp(q['end_ms'])}</td><td>{q['bars']} bars</td><td>{position(r,q['ms'])}</td><td>{q['support']}</td></tr>")
        h+=table(['Aim for','Lead','Launch at','Evidence'],lines)
    h+='<h3>Section map</h3>'
    lines=[]
    for q in m['sections']:
        spans=', '.join(str(w['bars']) for w in m['windows'] if w['beat']==q['beat'])
        lines.append(f"<tr><td>{position(r,q['ms'])}</td><td>{q['change']}</td><td>{q['bars']}</td><td>{stamp(q['end_ms'])}</td><td>{spans or '—'}</td></tr>")
    h+=table(['From','Change','Bars','To','Windows from here (bars)'],lines)
    return h+'</details>'

def export_pairs(path,rows,pairs):
    output=[]
    for p in pairs:
        v=p.copy()
        for side in ('out','in'):
            v[side+'_track']=rows[v.pop(side+'_index')]['file']
        output.append(v)
    path.write_text(json.dumps(output,indent=2),encoding='utf8')

def guided_pairs(rows,limit_per_track=3):
    pairs=matches(rows,screen=True,limit_per_track=limit_per_track)
    def ordering(p):
        risk,energy=blend.priority(p['blend'])
        return (risk,p['scope']!='Both sections agree',energy,p['support']!='both edges',
                p['pad'] is None,abs(p['tempo_change']))
    return sorted(pairs,key=ordering)

def blend_html(rows,p,num):
    a,b=rows[p['out_index']],rows[p['in_index']]
    d=p['blend']
    flags=d['overlap_bars']
    review=d['risk']!='Low signal'
    overlap='No simultaneous signal found'
    if d['risk']=='Unavailable':overlap='Overlap could not be measured'
    if flags:
        bars=', '.join(map(str,flags))
        overlap=f"""{d['risk']} in {'bar' if len(flags)==1 else 'bars'} {bars}. First signal at {stamp(d['listen_a_ms'])} on A and {stamp(d['listen_b_ms'])} on B."""
    strip=''.join(f'<span class="{"hit" if i in flags else ""}">{i}</span>' for i in range(1,p['bars']+1))
    energy=d['energy']
    if energy!='Unknown':
        energy+=f""" · A {d['out_start']} → {d['out_end']} · B {d['in_start']} → {d['in_end']} · Drop {d['in_drop']}"""
    audio=''
    if p.get('preview'):
        clip=p['preview']
        cue=f"""Launch at {clip['launch']:.1f}s · Drop at {clip['drop']:.1f}s"""
        if flags:cue+=f""" · Check at {clip['launch']+(d['listen_a_ms']-p['start_ms'])/1000:.1f}s"""
        audio=f"""<div class="listen"><audio controls preload="none" src="{escape(clip['file'])}"></audio><span>{cue}</span></div>"""
    return f"""<article><div class="line"><b>{num:02d} &nbsp; {p['bars']} bars at {a['bpm']:.2f} BPM</b>
    <span>{p['from_key']} → {p['to_key']} · {p['scope']}</span></div>
    <div class="decks"><div><strong>A &nbsp; {title(a)}</strong><br>{position(a,p['start_ms'])} → {stamp(p['end_ms'])} · {p['support']}</div>
    <div><strong>B &nbsp; {title(b)}</strong><br>{position(b,p['launch_ms'])} → {stamp(p['drop_ms'])} · {p['tempo_change']:+.2f}%</div></div>
    <div class="barline" aria-hidden="true">{strip}</div><div class="line"><span class="{'warn' if review else 'ok'}">{overlap}</span>
    <span>{energy}</span></div>{audio}</article>"""

def save(folder,rows,preview_paths=None,clips=None):
    screened=guided_pairs(rows)
    if preview_paths is not None:
        if len(preview_paths)!=len(rows):raise ValueError('Need one path per input row')
        if __package__:from . import audition
        else:import audition
        for num,p in enumerate(screened,1):
            try:p['preview']=audition.render(folder,preview_paths,p,num)
            except (OSError,ValueError,audition.subprocess.CalledProcessError) as exc:
                print('Preview unavailable',num,exc)
    elif clips:
        for p in screened:
            p['preview']=clips.get(str((p['out_index'],p['in_index'])))
    export_pairs(folder/'blend-transitions.json',rows,screened)
    pairs=matches(rows)
    harmonic=matches(rows,harmonic=True)
    def order(p):
        return (p.get('scope')=='Track keys only',p['support']!='both edges',
                at(rows[p['out_index']],p['start_ms']) is None,p['pad'] is None,abs(p['tempo_change']))
    harmonic.sort(key=order)
    pairs.sort(key=order)
    export_pairs(folder/'transitions.json',rows,pairs)
    export_pairs(folder/'harmonic-transitions.json',rows,harmonic)
    catalog=[dict(file=r['file'],**r.get('harmony',dict(status='unavailable'))) for r in rows]
    (folder/'keys.json').write_text(json.dumps(catalog,indent=2),encoding='utf8')
    accepted=sum(k['status']=='estimated' for k in catalog)
    flagged=sum(bool(p['blend']['overlap_bars']) for p in screened)
    measured=sum(bool(r.get('blend_regions')) for r in rows)
    mapped=sum(bool(r.get('phrases',{}).get('sections')) for r in rows)
    exits=sum(bool(r.get('phrases',{}).get('exit')) for r in rows)
    h="""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Pulse 0.8 · Blend guide</title>
<style>
*{box-sizing:border-box}body{background:#edf2f5;color:#12293d;margin:0;font:16px/1.5 'Segoe UI',Arial,sans-serif}
main{max-width:1140px;margin:auto;padding:28px 4%}header{background:#102638;color:white;padding:26px 30px;border-radius:12px}
header b{color:#80e2cd;font-size:12px;letter-spacing:2px}h1{font-size:clamp(26px,4vw,39px);margin:6px 0;line-height:1.15;letter-spacing:-1px}h2{font-size:23px;margin:26px 0 7px}h3{font-size:16px;margin:16px 0 6px}p{margin:6px 0 12px;max-width:88ch}
header p{margin-bottom:0;color:#d4e0ed}a{color:#164f81}em{border-radius:4px;font-style:normal;font-weight:bold;background:#d2f1e9;color:#064f49;padding:2px 6px;font-size:12px;white-space:nowrap}
.scroll{overflow:auto;background:white;border-radius:8px}table{border-collapse:collapse;width:100%;font:14px/1.55 'Segoe UI',Arial,sans-serif;font-variant-numeric:tabular-nums}th,td{padding:10px 12px;text-align:left;border-bottom:1px solid #dce5eb;min-width:110px}
th{background:#223e56;color:white;white-space:nowrap}tr:nth-child(even){background:#f4f8fa}td strong{font-weight:600}details{border:1px solid #d9e3eb;background:white;padding:12px 18px;margin:7px 0;border-radius:8px}summary{font-weight:600;cursor:pointer}summary > span{display:block;color:#455c70;font-size:14px;font-weight:400}summary::marker{color:#087563}
.strip{display:flex;gap:2px;margin:15px 0;height:28px}.strip div,.legend span{font-weight:bold;text-align:center;line-height:28px;font-size:12px;overflow:hidden}.legend span{display:inline-block;padding:0 12px;border-radius:4px}
.c8{background:#bce7f3}.c16{background:#1c756b;color:white}.c32{background:#5746a6;color:white}.c0{background:#d8dfe5}.warn,summary .warn{color:#963e00}.ok{color:#096458;font-weight:600}summary .warn{display:inline}td{vertical-align:top}tr[hidden]{display:none}
small{font-size:14px;color:#455c70;display:block;margin-top:12px}nav{margin:14px 0}nav a{margin-right:18px}input{font:inherit;width:100%;border:1px solid #bacbd7;border-radius:7px;margin:10px 0;padding:9px 12px}
article{background:white;padding:18px 21px;border:1px solid #d4dfe5;border-radius:10px;margin:14px 0;break-inside:avoid}
.line,.listen{display:flex;justify-content:space-between;flex-wrap:wrap;align-items:center;gap:6px 14px;font-size:14px;color:#415975}
.decks{display:grid;grid-template-columns:1fr 1fr;gap:14px;font-size:14px;margin:12px 0;font-variant-numeric:tabular-nums}
.decks strong{font-size:17px}.line b{color:#164f55}.barline{display:flex;gap:2px;flex-wrap:wrap;margin:12px 0}.barline span{flex:1 0 20px;border-radius:3px;font:600 12px/24px 'Segoe UI',sans-serif;text-align:center;background:#e3edf0;color:#405669}
.barline span:nth-child(4n+1){background:#c2dada}.barline span.hit{color:white;background:#ab4307}
.listen{margin-top:12px}audio{height:36px;max-width:100%}@media(max-width:640px){.decks{grid-template-columns:1fr}.barline span{flex:1 0 11%}}
@media print{.listen{display:none}body,header,th{color:#193651;background:white}header p,header b{color:#193651}main{padding:0}input,nav{display:none}tr{break-inside:avoid}.scroll{overflow:visible}td,th{padding:5px;min-width:0;font-size:11px}}
</style></head><body><main><header><b>PULSE &nbsp; / &nbsp; 0.8 &nbsp; &nbsp; BLEND GUIDE</b><h1>Hear the handoff</h1>"""
    h+=f'<p>{len(rows)} tracks &nbsp; · &nbsp; {accepted} key estimates &nbsp; · &nbsp; {len(rows)-accepted} keys to review &nbsp; · &nbsp; {len(screened)} transitions</p></header>'
    h+='<nav><a href="#blends">Transitions</a> <a href="#tracks">Keys and track maps</a> <a href="#method">How it works</a></nav>'
    h+='<h2 id="blends">Practice transitions</h2>'
    if screened:
        h+=f"""<p><b>{flagged} of {len(screened)} transitions have possible vocal overlap.</b> Orange bars show where both parts sound voice-like at the same time. The first bar begins when you launch B. Synths can trigger a warning and quiet voices may slip through.</p>
<p>Energy runs from 0 to 100 relative to each track. The numbers show each deck's first and last four bars, then the four bars after B drops. Lift and dip compare the drop with the start of A's blend.</p>"""
        if any(p.get('preview') for p in screened):
            h+='<p>Local clips start up to two bars before launch and play through four bars of the drop. They use a simple crossfade. Check timing and EQ in Serato.</p>'
    else:
        h+='<p>No pairs passed the key and timing checks in this selection.</p>'
    labels=['A · Playing','B · Launch','Blend','End of blend','Exit evidence']
    if harmonic or pairs:
        h+="""<p>Enable <a href="https://support.serato.com/hc/en-us/articles/234962528-Keylock">Keylock</a> on both decks. Match B to A's BPM. Cue B at the launch position, then start it on the listed downbeat of A. B's first drop should land at the end of the blend.</p>
<p>Pad numbers refer to Pulse copies. Use the track time where no pad is shown. Check the beatgrid, vocals and chord changes in your headphones.</p>"""
    if harmonic:
        h+=''.join(blend_html(rows,p,i) for i,p in enumerate(screened,1))
        h+='<details><summary>Key and timing only · original rankings</summary>'
        h+=table(labels[:2]+['Key estimates']+labels[2:],[pair_html(rows,p) for p in harmonic])+'</details>'
    if pairs:
        h+=f'<details><summary>Timing only · {len(pairs)} exercises</summary><p>This separate list ignores key. Some pairs may also appear above.</p>'
        h+=table(labels,[pair_html(rows,p) for p in pairs])+'</details>'
    h+=f"""<h2 id="method">How it works</h2>
<p>Pulse checked {measured} tracks with eligible entry or exit windows for repeating accompaniment and changing stacks of harmonics. It compares half beats at the matched tempo. Two nearby flagged half beats or four in total trigger a stronger warning. A blank strip cannot rule out vocals.</p>
<p>Energy compares bass, mids and treble against each track's own strong beats. A change of 12 points or more counts as a lift or dip. These scores describe the source tracks, before mixing, EQ or gain adjustments.</p>
<p>Pulse checks pitch twice, compares 12-second sections and holds uncertain keys for review. The <a href="https://mixedinkey.com/book/how-to-use-harmonic-mixing/interview-with-mark-davis/">Camelot wheel</a> uses A for minor and B for major. Pulse tries the same code, the same number with the other letter, or neighboring numbers with the same letter, including 12 and 1. It skips pairs with conflicting section estimates. Both sections agree means each section supports its own track key. Track keys only means one or both local estimates are uncertain.</p>
<p>Section agreement measures how often tonal sections voted for the leading key. A track can change key even when most sections agree. The estimates are unverified. Pulse leaves key tags and beatgrids untouched.</p>
<p>{mapped} tracks have timing maps and {exits} have a possible exit. The screened list offers up to three different incoming tracks per outgoing track and requires equal phrase lengths.</p>
<p><b>Both edges</b> means both ends match detected changes or the audible track edges. <b>Rhythm ending</b> starts on a measured change and ends where the pulse stops. <b>Inferred start</b> follows a repeating eight-bar pattern. <b>Count only</b> is a countdown without a confirmed change at both ends.</p>
<p>Windows may overlap or span several sections. A suggested blend can differ from pad 8. Pulse keeps these suggestions separate from the MP3 tags. Timing matches assume steady 4/4 and a tempo change of at most 3%.</p>
<h2 id="tracks">Keys and track maps</h2><p>Search for a title, Camelot code or “review”. Expand a title for key evidence, drop countdowns and section times. The strip shows estimated section lengths in bars. Hover for start times.</p>
<div class="legend"><span class="c8">8 bars</span> <span class="c16">16 bars</span> <span class="c32">32 bars</span> <span class="c0">Other length</span></div>
<input type="search" placeholder="Search by track or key" aria-label="Search by track or key" hidden>"""
    h+=''.join(detail(r) for r in rows)
    h+="""<small>Timing estimates use the current audio analysis. Short fills, tempo changes and quiet endings can shift boundaries. Verify against the beatgrid before a live set.</small></main>
<script>const f=document.querySelector('input');f.hidden=false;f.oninput=()=>{let s=f.value.toLowerCase().trim();for(let d of document.querySelectorAll('details.track')){let t=d.querySelector('summary');d.hidden=/^([1-9]|1[0-2])[ab]$/.test(s)?t.querySelector('em')?.textContent.toLowerCase()!==s:!t.textContent.toLowerCase().includes(s)}}</script></body></html>"""
    (folder/'Pulse-Blend-Guide.html').write_text(h,encoding='utf8')
