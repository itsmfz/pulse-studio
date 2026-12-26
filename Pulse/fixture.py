"""Make a quiet, non-musical 120 BPM click test in a fresh directory."""
from pathlib import Path
import subprocess
import sys
import hashlib
import numpy as np
import prep
import tags


def generate(root):
    root.mkdir(parents=True,exist_ok=False)
    source=root/'calibration.mp3'
    rate=44100
    data=np.zeros(rate*80,dtype='<f4')
    rng=np.random.default_rng(21)
    click=rng.normal(size=1200)*np.exp(-np.arange(1200)/210)*.045
    for i in range(160):
        start=rate*i//2
        data[start:start+len(click)]=click*(1 if i%4==0 else .5)
    subprocess.run(['ffmpeg','-v','error','-f','f32le','-ar',str(rate),'-ac','1','-i','-',
                    '-metadata','title=Pulse 21 Test Clicks','-metadata','artist=Pulse QA',
                    '-id3v2_version','3','-b:a','192k',str(source)],input=data.tobytes(),check=True)
    dest=root/'Pulse 21 Test Clicks.mp3'
    cues=[dict(pad=i+1,ms=ms,name=name,color=color) for i,(ms,name,color) in enumerate([
        (2000,'IN','cc0000'),(10000,'BASS IN','00cc66'),(18000,'BUILD 1','0066ff'),
        (26000,'DROP 1','ff8800'),(34000,'BREAK','ffdd00'),(42000,'BUILD 2','bb44ff'),
        (50000,'DROP 2','ff62ac'),(66000,'OUT','30d8ec')])]
    row=dict(sha256=hashlib.sha256(source.read_bytes()).hexdigest(),cues=cues,base=cues,
             warnings=[],duration=80,bpm=120,artist='Pulse QA',title='Pulse 21 Test Clicks',path=str(dest))
    tags.export(source,dest,row)
    folder=prep.interchange([row],root)
    print(dest,folder,sep='\n')


if __name__=='__main__':
    generate(Path(sys.argv[1]).resolve())
