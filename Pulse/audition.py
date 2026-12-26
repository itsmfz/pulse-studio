"""Optional local stereo listening copies of proposed transitions."""
import subprocess
import wave
import numpy as np

RATE=32000

def decode(path,start_ms,length,ratio=1.):
    args=['ffmpeg','-nostdin','-v','error','-ss',str(start_ms/1000),'-i',str(path),
          '-map','0:a:0','-t',str(length/RATE+.15),'-ac','2','-ar',str(RATE)]
    if abs(ratio-1)>1e-6:args+=['-af',f'atempo={ratio:.9f}']
    raw=subprocess.check_output(args+['-f','f32le','-'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return np.frombuffer(raw,'<f4').reshape(-1,2)[:length]

def bass_swap(a,b,lead,n):
    # Complementary 120 Hz low-pass. Exchange lows over the middle tenth.
    a,b=a.copy(),b.copy()
    phase=np.linspace(0,1,n,dtype='f')[:,None]
    swap=np.clip((phase-.45)*10,0,1)
    for signal,gain in ((a[lead:lead+n],1-swap),(b[:n],swap)):
        width=round(RATE*.04)
        t=np.arange(-width,width+1)
        kernel=np.sinc(240*t/RATE)*np.hanning(len(t))
        kernel/=kernel.sum()
        size=1<<(len(signal)+len(kernel)-1).bit_length()
        low=np.fft.irfft(np.fft.rfft(signal,size,axis=0)*np.fft.rfft(kernel,size)[:,None],axis=0)
        signal-=low[width:width+len(signal)]*(1-gain[:len(signal)])
    return a,b

def crossfade(a,b,lead,n,post):
    if len(a)<lead+n-round(.08*RATE) or len(b)<n+round(.9*post):
        raise ValueError('Preview extends past available audio')
    lead=max(0,lead)
    size=lead+n+post
    y=np.zeros((size,2),dtype='f')
    # A continuous crossfade exposes both parts in the center of the phrase.
    # Neither side gets boosted above unity.
    phase=np.linspace(0,np.pi/2,n,dtype='f')[:,None]
    y[:len(a)]=a
    y[lead:lead+n]*=np.cos(phase)
    y[lead:lead+len(b)]+=b
    y[lead:lead+n]-=b[:n]*(1-np.sin(phase))
    fade=min(round(.025*RATE),size//2)
    y[:fade]*=np.linspace(0,1,fade)[:,None]
    y[-fade:]*=np.linspace(1,0,fade)[:,None]
    if not np.isfinite(y).all() or np.max(abs(y))<1e-6:raise ValueError('No usable audio')
    return (y*(30000/max(1,np.max(abs(y))))).astype('<i2')

def render(folder,paths,pair,number):
    if pair['bars'] <= 0 or pair['end_ms'] <= pair['start_ms'] or pair['drop_ms'] <= pair['launch_ms']:
        raise ValueError('Invalid transition timing')
    n=round((pair['end_ms']-pair['start_ms'])*RATE/1000)
    bar=n/pair['bars']
    begin=max(0,pair['start_ms']-round(2000*bar/RATE))
    lead=round((pair['start_ms']-begin)*RATE/1000)
    post=round(4*bar)
    ratio=(pair['drop_ms']-pair['launch_ms'])*RATE/(1000*n)
    if not np.isfinite(ratio) or not .95 <= ratio <= 1.05:
        raise ValueError('Transition tempo is outside the preview range')
    a=decode(paths[pair['out_index']],begin,lead+n)
    b=decode(paths[pair['in_index']],pair['launch_ms'],n+post,ratio)
    if pair.get('eq'):a,b=bass_swap(a,b,lead,n)
    y=crossfade(a,b,lead,n,post)
    name=f'blend-{number:02d}.wav'
    with (folder/name).open('xb') as file:
        with wave.open(file,'wb') as fp:
            fp.setnchannels(2)
            fp.setsampwidth(2)
            fp.setframerate(RATE)
            fp.writeframes(y.tobytes())
    return dict(file=name,launch=round(lead/RATE,2),drop=round((lead+n)/RATE,2))
