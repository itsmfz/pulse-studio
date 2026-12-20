"""Narrow MP3 ID3 adapter. Untouched frames are copied as raw bytes.
Format notes: https://github.com/Holzhaus/serato-tags/tree/main/docs
"""
import struct,base64,re,hashlib,math
from pathlib import Path

def sync(n):
    if not 0<=n<2**28:raise ValueError('ID3 size out of range')
    return bytes((n>>b)&127 for b in (21,14,7,0))

def unsync(s):
    if len(s)!=4 or max(s)>127:raise ValueError('Invalid ID3 length')
    return sum(x<<b for x,b in zip(s,(21,14,7,0)))

def frame(v,name,body):
    ln=sync(len(body)) if v==4 else struct.pack('>I',len(body))
    return name+ln+b'\0\0'+body

def parse(data):
    if not data.startswith(b'ID3'):return 3,[],data
    if data[3:6] not in (b'\3\0\0',b'\4\0\0'):
        raise ValueError('Unsupported ID3 header. Leave file untouched.')
    v=data[3]
    end=10+unsync(data[6:10])
    if end>=len(data):raise ValueError('Invalid ID3 tag')
    idx=10
    items=[]
    while idx<end and data[idx]:
        header=data[idx:idx+10]
        if len(header)!=10 or not re.fullmatch(b'[A-Z0-9]{4}',header[:4]):
            raise ValueError('Malformed frame header')
        n=unsync(header[4:8]) if v==4 else int.from_bytes(header[4:8],'big')
        if idx+10+n>end or not n:raise ValueError('Invalid frame size')
        if header[8:]!=b'\0\0':raise ValueError('Unsupported frame flags')
        items.append(data[idx:idx+10+n])
        idx+=10+n
    if any(data[idx:end]):raise ValueError('Unexpected ID3 padding')
    return v,items,data[end:]

def geob(body):
    enc=body[0]
    rest=body[1:].split(b'\0',1)[1]
    def split(s):
        if enc in (0,3):
            name,tail=s.split(b'\0',1)
            return name.decode('latin1' if enc==0 else 'utf8'),tail
        if enc not in (1,2):raise ValueError('GEOB encoding')
        for j in range(0,len(s)-1,2):
            if s[j:j+2]==b'\0\0':
                codec='utf-16-be' if enc==2 else ('utf-16' if s[:2] in [b'\xff\xfe',b'\xfe\xff'] else 'utf-16-le')
                return s[:j].decode(codec),s[j+2:]
        raise ValueError('Unterminated GEOB')
    _,rest=split(rest)
    return split(rest)

def objects(items):
    result={}
    for raw in items:
        if raw[:4]!=b'GEOB':continue
        name,value=geob(raw[10:])
        if name.startswith('Serato '):
            if name in result:raise ValueError('Duplicate Serato frames')
            result[name]=value
    return result

def grid(tags):
    v=tags.get('Serato BeatGrid')
    if v is None:return None
    if len(v)<6 or v[:2]!=b'\1\0':raise ValueError('Unknown grid format')
    count=int.from_bytes(v[2:6],'big')
    if not count:return None
    # The final byte is absent on some DJ Pro 4 single-marker grids.
    if count!=1 or len(v) not in (14,15):raise ValueError('Variable or malformed grid. Review manually.')
    anchor,bpm=struct.unpack('>ff',v[6:14])
    if not all(map(math.isfinite,(anchor,bpm))) or bpm<=0:raise ValueError('Invalid grid values')
    return anchor,bpm

def markers(cues):
    buf=bytearray(b'\1\1')
    for q in sorted(cues,key=lambda c:c['pad']):
        payload=struct.pack('>BBIB3sH',0,q['pad']-1,q['ms'],0,bytes.fromhex(q['color']),0)
        payload+=q['name'].encode()+b'\0'
        buf+=b'CUE\0'+struct.pack('>I',len(payload))+payload
    txt=base64.b64encode(buf+b'\0').rstrip(b'=')
    return (b'\1\1'+b'\n'.join(txt[i:i+72] for i in range(0,len(txt),72))).ljust(470,b'\0')

def read_new_cues(blob):
    txt=b''.join(blob[2:].rstrip(b'\0').split())
    raw=base64.b64decode(txt+b'='*(-len(txt)%4),validate=True)
    if blob[:2]!=b'\1\1' or raw[:2]!=b'\1\1':raise ValueError('Malformed markers')
    pos=2
    cues=[]
    while raw[pos:pos+4]==b'CUE\0':
        n=int.from_bytes(raw[pos+4:pos+8],'big')
        q=raw[pos+8:pos+8+n]
        cues.append((q[1]+1,int.from_bytes(q[2:6],'big'),q[7:10].hex(),q[12:-1].decode()))
        pos+=8+n
    if raw[pos:]!=b'\0':raise ValueError('Malformed marker trailer')
    return cues

def inspect_cues(blob):
    """Read supported Markers2 cue records without changing any Serato data.

    Other records (including loops) are skipped by their declared length. Reject
    malformed or ambiguous cue records instead of presenting partial results.
    """
    if blob[:2]!=b'\1\1':raise ValueError('Unsupported marker version')
    text=b''.join(blob[2:].rstrip(b'\0').split())
    if len(text)%4==1:text+=b'A'  # Some Serato versions emit an incomplete final base64 group.
    raw=base64.b64decode(text+b'='*(-len(text)%4),validate=True)
    if raw[:2]!=b'\1\1':raise ValueError('Unsupported marker data')
    pos=2
    cues=[]
    while pos<len(raw) and raw[pos]:
        end=raw.find(b'\0',pos)
        if end<0 or end==pos or end+5>len(raw):raise ValueError('Invalid marker record')
        name=raw[pos:end]
        size=int.from_bytes(raw[end+1:end+5],'big')
        start=end+5
        if size<1 or start+size>len(raw):raise ValueError('Invalid marker length')
        data=raw[start:start+size]
        if name==b'CUE':
            if len(data)<13 or data[-1:]!=b'\0' or b'\0' in data[12:-1] or data[1]>=8:
                raise ValueError('Unsupported cue record')
            pad=data[1]+1
            if any(c['pad']==pad for c in cues):raise ValueError('Duplicate cue pad')
            cues.append(dict(pad=pad,ms=int.from_bytes(data[2:6],'big'),
                             color=data[7:10].hex(),name=data[12:-1].decode('utf8')))
        pos=start+size
    if raw[pos:]!=b'\0':raise ValueError('Invalid marker trailer')
    return sorted(cues,key=lambda c:c['pad'])

def export(path,out,result,owned_cues=None):
    """Create a verified copy, replacing only a marker block Pulse can identify."""
    if not result['cues'] or result['warnings']:raise ValueError('Track on hold')
    src=path.read_bytes()
    if hashlib.sha256(src).hexdigest()!=result['sha256']:raise ValueError('Source changed')
    v,items,audio=parse(src)
    tags=objects(items)
    existing=[k for k in tags if k.startswith('Serato Markers')]
    if existing:
        # Unknown Serato containers may include loops, flips and other data.
        # Only replace the exact block previously written by this Pulse session.
        if existing!=['Serato Markers2'] or owned_cues is None or tags['Serato Markers2']!=markers(owned_cues):
            raise ValueError('Existing markers protected. Pulse cannot safely replace these Serato markers.')
        items=[raw for raw in items if not (raw[:4]==b'GEOB' and geob(raw[10:])[0]=='Serato Markers2')]
    if audio.startswith(b'ID3'):raise ValueError('Stacked tags')
    block=frame(v,b'GEOB',b'\0application/octet-stream\0\0Serato Markers2\0'+markers(result['cues']))
    content=b''.join(items)+block+bytes(1024)
    new=b'ID3'+bytes([v,0,0])+sync(len(content))+content+audio
    _,frames,sound=parse(new)
    got=read_new_cues(objects(frames)['Serato Markers2'])
    expected=sorted((q['pad'],q['ms'],q['color'],q['name']) for q in result['cues'])
    if frames[:-1]!=items or sound!=audio or got!=expected:raise ValueError('Verification failed')
    with out.open('xb') as fp:fp.write(new)
    if out.read_bytes()!=new:raise IOError('Disk copy failed verification')
