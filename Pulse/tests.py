import unittest, tempfile, hashlib, struct, json, base64
from pathlib import Path
import numpy as np
import tags, engine

def pattern():
    sr=engine.SR
    rng=np.random.default_rng(63)
    data=np.zeros(sr*160,dtype='f')
    v=np.arange(int(sr*.25))/sr
    kick=np.sin(2*np.pi*(55*v-3*np.exp(-35*v)))*np.exp(-17*v)
    for b in range(319):
        i=int((.083+.5*b)*sr)
        if not (96<=b<160 or 224<=b<256):
            data[i:i+len(v)]+=kick
            data[i+3600:i+4000]+=.035*rng.standard_normal(400)
        if 32<=b<96 or 160<=b<224 or 256<=b<288:
            data[i+4000:i+8000]+=.26*np.sin(2*np.pi*65*v)
        if 128<=b<160 or 240<=b<256:
            data[i:i+1400]+=.03*rng.standard_normal(1400)
    return engine.features(data)

class PhraseTests(unittest.TestCase):
    def map(self,spans,cues=None):
        x=np.vstack([np.full((4*n,13),.82 if i%2==0 else .24)
                     for i,n in enumerate(spans)])
        return engine.phrases.analyze(x,0,.5,.075,np.zeros((len(x),3)),cues or [])
    def test_standard(self):
        m=self.map([8,16,32,8])
        self.assertEqual([q['bars'] for q in m['sections']],[8,16,32,8])
        self.assertEqual({w['bars'] for w in m['windows']},{8,16,32})
        for w in m['windows']:
            self.assertEqual(w['end_ms']-w['ms'],w['bars']*2000)
    def test_odd_length_reset(self):
        m=self.map([8,9,16,8])
        self.assertEqual([q['bars'] for q in m['sections']],[8,9,16,8])
        self.assertIn(68,[q['beat'] for q in m['windows'] if q['bars']==16])
    def test_one_bar_fill(self):
        self.assertEqual(len(self.map([16,1,15])['sections']),1)
    def test_no_fake_change(self):
        m=self.map([32])
        self.assertFalse(m['windows'])
        self.assertIsNone(m['exit'])
    def test_countdown(self):
        m=self.map([8,16,32,8],[dict(name='DROP 1',pad=4,beat=96)])
        self.assertEqual([(e['bars'],e['support']) for e in m['entries']],
                         [(8,'count only'),(16,'both edges')])
        self.assertTrue(all(w['end_ms']==48075 for w in m['entries']))
    def test_no_exit_over_drop(self):
        self.assertIsNone(self.map([16,8,8],[dict(name='DROP 2',pad=7,beat=92)])['exit'])
    def test_pair_rules(self):
        a=dict(bpm=120,sha256='a',cues=[],phrases=dict(
            exit=dict(bars=16,ms=128000,end_ms=160000,support='both edges'),entries=[]))
        entry=dict(beat=0,ms=0,end_ms=32000,bars=16,target='DROP 1',support='both edges')
        b=dict(bpm=120,sha256='b',cues=[dict(beat=0,pad=1)],phrases=dict(entries=[entry]))
        self.assertEqual(engine.phrases.matches([a,b])[0]['pad'],1)
        for invalid in (dict(bpm=130),dict(sha256='a')):
            self.assertFalse(engine.phrases.matches([a,{**b,**invalid}]))
        for invalid in (dict(support='count only'),dict(bars=8),dict(target='DROP 2')):
            b['phrases']['entries']=[{**entry,**invalid}]
            self.assertFalse(engine.phrases.matches([a,b]))

    def test_multiple_ranked_matches_keep_distinct_incoming_tracks(self):
        out=dict(bars=16,ms=128000,end_ms=160000,support='both edges')
        entry=dict(beat=0,ms=0,end_ms=32000,bars=16,target='DROP 1',support='both edges')
        a=dict(bpm=120,sha256='a',cues=[],phrases=dict(exit=out,entries=[]))
        def incoming(identity,bpm):
            return dict(bpm=bpm,sha256=identity,cues=[dict(beat=0,pad=1)],
                        phrases=dict(entries=[entry,entry.copy()]))
        rows=[a,incoming('b',120),incoming('c',121),incoming('d',122)]
        self.assertEqual([p['in_index'] for p in engine.phrases.matches(rows)],[1])
        self.assertEqual([p['in_index'] for p in engine.phrases.matches(rows,limit_per_track=3)],[1,2,3])
        with self.assertRaises(ValueError):engine.phrases.matches(rows,limit_per_track=0)

class TempoSearchTests(unittest.TestCase):
    def test_fast_search_runs_when_house_search_cannot_lock(self):
        from unittest.mock import patch
        fast=(.375,.05,.4,2.0,.8)
        with patch.object(engine,'clock',side_effect=[ValueError('No stable recurring attacks'),fast]), \
             patch.object(engine,'drift',return_value=[0]*8):
            result=engine.plan(np.zeros((1,2)),np.zeros((1,2)))
        self.assertEqual(result['bpm'],160)
        self.assertTrue(result['warnings'])  # Weak beat-position evidence remains on hold.
        self.assertEqual(result['cues'],[])

    def test_both_failed_searches_preserve_failure(self):
        from unittest.mock import patch
        with patch.object(engine,'clock',side_effect=[ValueError('house failed'),ValueError('fast failed')]):
            with self.assertRaisesRegex(ValueError,'house failed'):
                engine.plan(np.zeros((1,2)),np.zeros((1,2)))

class ExistingCueInspectionTests(unittest.TestCase):
    def blob(self,records):
        raw=b'\1\1'+b''.join(name+b'\0'+struct.pack('>I',len(data))+data for name,data in records)+b'\0'
        return (b'\1\1'+base64.b64encode(raw).rstrip(b'=')).ljust(470,b'\0')

    def test_cues_are_read_among_unchanged_non_cue_records(self):
        cue=struct.pack('>BBIB3sH',0,3,123456,0,bytes.fromhex('ff8800'),0)+'Drop'.encode()+b'\0'
        blob=self.blob([(b'COLOR',b'\0\xff\xff\xff'),(b'CUE',cue),(b'LOOP',b'opaque loop data')])
        before=bytes(blob)
        self.assertEqual(tags.inspect_cues(blob),[dict(pad=4,ms=123456,color='ff8800',name='Drop')])
        self.assertEqual(blob,before)

    def test_ambiguous_or_malformed_data_is_not_partially_displayed(self):
        cue=struct.pack('>BBIB3sH',0,0,10,0,b'\xff\0\0',0)+b'In\0'
        with self.assertRaises(ValueError):tags.inspect_cues(self.blob([(b'CUE',cue),(b'CUE',cue)]))
        with self.assertRaises(ValueError):tags.inspect_cues(self.blob([(b'CUE',cue[:-1])]))
        with self.assertRaises(ValueError):tags.inspect_cues(b'\2\1bad')

    def test_analysis_exposes_only_unambiguous_existing_markers(self):
        import pulse
        from unittest.mock import patch
        cue=struct.pack('>BBIB3sH',0,0,200,0,b'\xff\0\0',0)+b'In\0'
        def geob(name,data):
            return tags.frame(3,b'GEOB',b'\0application/octet-stream\0\0'+name+b'\0'+data)
        with tempfile.TemporaryDirectory() as root:
            file=Path(root)/'track.mp3'
            def write(frames):
                content=b''.join(frames)
                file.write_bytes(b'ID3\3\0\0'+tags.sync(len(content))+content+b'\xff\xfb'+bytes(50))
            plan=dict(bpm=120,source='audio',cues=[],warnings=[])
            with patch.object(pulse,'audio',return_value=np.ones(16000)), \
                 patch.object(pulse,'features',return_value=(None,None)), \
                 patch.object(pulse,'checked_plan',side_effect=lambda *a:dict(plan)), \
                 patch.object(pulse.harmony,'attach'),patch.object(pulse.blend,'attach'):
                marker=geob(b'Serato Markers2',self.blob([(b'CUE',cue)]))
                write([marker]); result=pulse.analyze(file)
                self.assertEqual(result['existing_serato_cues'][0]['ms'],200)
                self.assertTrue(result['warnings'])
                write([marker,geob(b'Serato Markers_',b'legacy')]); result=pulse.analyze(file)
                self.assertNotIn('existing_serato_cues',result)
                self.assertTrue(result['warnings'])

class ReturnTests(unittest.TestCase):
    def setUp(self):
        self.x=np.full((384,4),.82)
        self.x[96:160]=[.52,.26,.54,.6]
        self.c=np.zeros(len(self.x))
        self.c[160]=.23
    def detect(self,existing=()):
        return engine.returns.find(self.x,self.c,0,0,existing)
    def test_bass_led(self):
        self.x[160:,0]=.66
        r=self.detect()
        self.assertEqual((r['kind'],r['beat'],r['status']),('bass return',160,'detected'))
    def test_gradual_kick(self):
        self.x[96:160]=[.08,.78,.66,.47]
        self.x[128:160,0]=np.linspace(.1,.65,32)
        r=self.detect()
        self.assertEqual((r['kind'],r['beat']),('gradual kick return',160))
    def test_bass_swell_without_kick(self):
        self.x[96:,0]=.12
        self.assertIsNone(self.detect())
    def test_brief_fill(self):
        self.x[96:156]=.82
        self.assertIsNone(self.detect())
    def test_short_return(self):
        self.x[176:]=.16
        self.assertIsNone(self.detect())
    def test_intro_only(self):
        self.x[:96]=.22
        self.assertIsNone(self.detect())
    def test_pad_order(self):
        self.assertEqual(self.detect([280])['status'],'review')
        self.assertEqual(self.detect([64])['status'],'detected')
        self.assertIsNone(self.detect([64,280]))
        self.assertIsNone(self.detect([144]))
    def test_off_phrase(self):
        x=np.pad(self.x,((4,0),(0,0)),mode='edge')
        c=np.pad(self.c,(4,0))
        self.assertEqual(engine.returns.find(x,c,0,0,[])['beat'],164)

class MixOutTests(unittest.TestCase):
    def setUp(self):
        self.x=np.full((256,13),.85)
        self.c=np.zeros(256)
        self.rhythm=np.zeros((256,3))
        self.cues=[dict(name='IN',beat=0),dict(name='DROP 2',beat=144)]
    def select(self):
        return engine.mixout.decide(self.x,self.c,0,.5,0,self.cues,self.rhythm)
    def thin(self,j):
        self.x[j:,1]=.22
        self.x[j:,2]=.55
        self.c[j]=.32
    def test_gradual(self):
        self.x[176:208,1]=np.linspace(.85,.20,32)
        self.x[208:,1]=.2
        m=self.select()
        self.assertEqual((m['status'],m['beat'],m['bars']),('detected',192,16))
    def test_quiet_kick(self):
        self.thin(224)
        self.x[224:,0]=.24
        self.rhythm[224:,2]=1.6
        m=self.select()
        self.assertEqual((m['ms'],m['bars'],m['status']),(112000,8,'detected'))
        self.rhythm[:]=0
        self.assertNotEqual(self.select()['status'],'detected')
    def test_repeating_hats(self):
        self.thin(192)
        self.x[192:,0]=.02
        self.rhythm[192:,1]=1.2
        self.assertEqual(self.select()['status'],'detected')
    def test_rebound_is_not_exit(self):
        self.thin(160)
        self.x[196:]=.85
        self.assertNotEqual(self.select()['status'],'detected')
    def test_short_and_silent_tail(self):
        self.thin(224)
        self.x[244:]=0
        self.assertNotEqual(self.select()['status'],'detected')
    def test_flat(self):
        self.assertEqual(self.select()['status'],'review')
    def test_late_drop(self):
        self.thin(192)
        self.cues[-1]['beat']=216
        self.assertEqual(self.select()['status'],'no clear exit')
    def test_no_rhythm(self):
        self.x[128:]=0
        self.assertNotIn('ms',self.select())

class Tests(unittest.TestCase):
    def artificial_build(self,gain,span=32,occupied=()):
        x=np.tile([.04,.2,.5,.35],(120,1))
        x[64:64+span,3]+=gain
        x[96:]=[.8,.9,.9,.9]
        c=np.zeros(len(x))
        c[64]=gain
        return engine.build_decision(x,c,0,.5,0,0,96,2,occupied)
    def test_flat_section(self):
        b=self.artificial_build(0)
        self.assertEqual(b['status'],'no clear build')
        self.assertNotIn('ms',b)
    def test_transient_is_not_a_build(self):
        self.assertNotEqual(self.artificial_build(.7,4)['status'],'detected')
    def test_borderline(self):
        b=self.artificial_build(.11)
        self.assertEqual((b['status'],b['ms'],b['pad']),('review',32000,6))
    def test_sustained(self):
        b=self.artificial_build(.5)
        self.assertEqual((b['status'],b['bars'],b['pad']),('detected',8,6))
    def test_pad_collision(self):
        self.assertEqual(self.artificial_build(.5,occupied=[{'beat':64}])['status'],'review')
    @classmethod
    def setUpClass(cls):cls.p,cls.f=pattern()
    def test_timing(self):
        r=engine.plan(self.p,self.f)
        self.assertFalse(r['warnings'])
        self.assertAlmostEqual(r['bpm'],120,delta=.035)
        self.assertAlmostEqual(r['anchor_ms'],83,delta=20)
        self.assertEqual([q['beat'] for q in r['cues'] if q['name'].startswith('DROP')],[160,256])
    def test_grid(self):
        r=engine.plan(self.p,self.f,(.083,120))
        self.assertEqual(r['anchor_ms'],83)
        self.assertFalse(engine.plan(self.p,self.f,(.583,120))['cues'])
        self.assertFalse(engine.plan(self.p,self.f,(.083,121))['cues'])

    def test_disagreeing_grid_gives_non_writable_audio_review_cues(self):
        import studio_model as model
        r=engine.checked_plan(self.p,self.f,(.583,120))
        self.assertTrue(r['warnings'])
        self.assertEqual(r['cues'],[])
        self.assertTrue(r['review_cues'])
        self.assertAlmostEqual(r['anchor_ms'],83,delta=20)
        self.assertIn('Audio-only suggestions',r['warnings'][0])
        r.update(base=[],path='unused.mp3')
        self.assertEqual(model.state(r),'Review')
        with self.assertRaises(ValueError):model.save_original(r)
        invalid=engine.plan(self.p,self.f,(.1,45))
        self.assertTrue(invalid['review_cues'])
        self.assertEqual(invalid['cues'],[])
    def test_silence(self):
        with self.assertRaises(ValueError):engine.features(np.zeros(61*engine.SR))
    def test_tags(self):
        blob=b'\1\0'+struct.pack('>IffB',1,.125,120,55)
        for enc,blank,name in [(0,b'\0',b'Serato BeatGrid\0'),(1,bytes(2),'Serato BeatGrid\0'.encode('utf16'))]:
            for v in [3,4]:
                raw=tags.frame(v,b'GEOB',bytes([enc])+b'application/octet-stream\0'+blank+name+blob)
                self.assertEqual(tags.grid(tags.objects([raw])),(.125,120))
    def test_copies(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'in.mp3'
            out=Path(d)/'out.mp3'
            data=b'\xff\xfb'+bytes(128)
            path.write_bytes(data)
            r=engine.plan(self.p,self.f)
            r['sha256']=hashlib.sha256(data).hexdigest()
            tags.export(path,out,r)
            self.assertEqual(path.read_bytes(),data)
            with self.assertRaises(FileExistsError):tags.export(path,out,r)
            r['sha256']=hashlib.sha256(out.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError,'Existing markers'):tags.export(out,Path(d)/'again.mp3',r)
    def test_variable(self):
        with self.assertRaises(ValueError):tags.grid({'Serato BeatGrid':b'\1\0\0\0\0\2'+bytes(17)})

import harmony
def progression(k,cents=0):
 sr=16000
 t=np.arange(sr)/sr
 rng=np.random.default_rng(81)
 pattern=([0,4,7],[5,9,12],[7,11,14],[0,4,7]) if k<12 else ([0,3,7],[5,8,12],[7,10,14],[0,3,7])
 parts=[]
 for j in range(24):
  chord=pattern[j%4]
  freqs=[36+k%12+chord[0]]+[48+k%12+n for n in chord]
  a=0
  for n in freqs:
   f=440*2**((n-69+cents/100)/12)
   a+=np.sin(2*np.pi*f*t)+.25*np.sin(4*np.pi*f*t)
  parts.append((a*np.minimum(1,t*80)*np.minimum(1,(1-t)*50)+rng.normal(0,.02,len(t)))*.16)
 return np.concatenate(parts).astype('f')

class KeyTests(unittest.TestCase):
    def test_major_and_minor(self):
        codes='8B 3B 10B 5B 12B 7B 2B 9B 4B 11B 6B 1B 5A 12A 7A 2A 9A 4A 11A 6A 1A 8A 3A 10A'.split()
        for i,code in enumerate(codes):
            with self.subTest(key=code):
                r={}
                harmony.attach(r,progression(i))
                self.assertEqual((r['harmony']['status'],r['harmony']['camelot']),('estimated',code))

    def test_tuning(self):
        for cents in (-18,23):
            v=harmony.analyze(progression(21,cents))
            self.assertEqual(v['camelot'],'8A')
            self.assertAlmostEqual(v['tuning_cents'],cents,delta=2)

    def test_withhold(self):
        for audio in (np.zeros(100),np.zeros(400000),np.random.default_rng(31).normal(0,1,400000),
                      np.sin(2*np.pi*110*np.arange(400000)/16000),np.r_[progression(0),progression(6)]):
            r={}
            harmony.attach(r,audio)
            self.assertNotEqual(r['harmony']['status'],'estimated')

    def test_disagreement(self):
        r={}
        harmony.attach(r,None,observations=[harmony.chroma(progression(k)) for k in (0,6)])
        self.assertEqual(r['harmony']['reason'],'Estimate changed on repeat')

    def test_wheel(self):
        for x,y,how in [('12A','1A','Adjacent keys'),('1B','12B','Adjacent keys'),
                        ('8A','8B','Relative keys'),('9B','9B','Same key'),
                        ('8B','9A',None),('2A','12A',None),(None,'1A',None)]:
            self.assertEqual(harmony.relation(x,y),how)
            self.assertEqual(harmony.relation(y,x),how)

    def test_blend_regions(self):
        w=dict(ms=0,end_ms=32000)
        a=dict(harmony=dict(camelot='8A',status='estimated'))
        b=dict(harmony=dict(camelot='9A',status='estimated'))
        self.assertEqual(harmony.compatibility(a,b,w,w)['scope'],'Track keys only')
        for r in (a,b):r['key_regions']={'0-32000':r['harmony'].copy()}
        self.assertEqual(harmony.compatibility(a,b,w,w)['scope'],'Both sections agree')
        b['key_regions']['0-32000']['camelot']='5B'
        self.assertIsNone(harmony.compatibility(a,b,w,w))

    def test_match_filter(self):
        exit=dict(bars=16,ms=128000,end_ms=160000,support='both edges')
        entry=dict(beat=0,ms=0,end_ms=32000,bars=16,target='DROP 1',support='both edges')
        k=dict(camelot='8A',status='estimated')
        a=dict(bpm=120,cues=[],harmony=k,phrases=dict(exit=exit,entries=[]))
        b=dict(bpm=120,cues=[dict(beat=0,pad=1)],phrases=dict(entries=[entry]))
        for bad in ({},dict(k,status='review'),dict(k,camelot='5A'),dict(k,tuning_cents=26)):
            b['harmony']=bad
            self.assertTrue(engine.phrases.matches([a,b]))
            self.assertFalse(engine.phrases.matches([a,b],harmonic=True))
        b['harmony']=k
        self.assertTrue(engine.phrases.matches([a,b],harmonic=True))
        self.assertFalse(engine.phrases.matches([a,dict(b,bpm=140)],harmonic=True))

    def test_guide_handles_failed_analysis(self):
        import listening,json
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)
            listening.save(path,[dict(file='<demo>.mp3',cues=[],warnings=['No audio'])])
            page=(path/'Pulse-Blend-Guide.html').read_text(encoding='utf8')
            self.assertIn('&lt;demo&gt;',page)
            self.assertNotIn('<demo>',page)
            self.assertEqual(json.loads((path/'harmonic-transitions.json').read_text()),[])

class BlendTests(unittest.TestCase):
    def setUp(self):
        import blend
        self.blend=blend
        self.win=dict(ms=0,end_ms=16000,bars=8,support='both edges')
        self.entry=dict(ms=1000,end_ms=17000,bars=8,target='DROP 1',support='both edges',beat=0)
    def track(self,active=(),incoming=False,drop=78):
        s=self.entry if incoming else self.win
        reg=dict(voice=''.join('1' if i in active else '0' for i in range(64)),
                 start_energy=80,end_energy=65,drop_energy=drop)
        m=dict(entries=[self.entry] if incoming else [],exit=None if incoming else self.win)
        return dict(blend_regions={self.blend.window_id(s):reg},bpm=120,
                    cues=[dict(beat=0,pad=1)],phrases=m,harmony=dict(status='estimated',camelot='9B'))
    def pair(self,a,b):
        return self.blend.compare(a,b,self.win,self.entry)
    def test_voice_timing(self):
        r=self.pair(self.track([3,4,8,9,63]),self.track([8,9,63],True))
        self.assertEqual((r['risk'],r['overlap_bars'],r['overlap_beats']),('Check overlap',[2,8],1.5))
        self.assertEqual((r['listen_a_ms'],r['listen_b_ms']),(2000,3000))
    def test_separate_voices(self):
        self.assertEqual(self.pair(self.track([3,4]),self.track([5,6],True))['risk'],'Low signal')
        self.assertEqual(self.pair(self.track([3,4]),self.track([4,5],True))['risk'],'Brief overlap')
    def test_missing_regions(self):
        self.assertEqual(self.pair({},self.track(incoming=True))['risk'],'Unavailable')
        self.assertEqual(self.pair(self.track(),self.track(incoming=True,drop=None))['energy'],'Unknown')
    def test_ranked_blends(self):
        a=self.track([1,2,3,4])
        b=self.track([1,2,3],True)
        c=self.track([],True,drop=58)
        d=self.track([],True)
        self.assertEqual(engine.phrases.matches([a,b,c,d],harmonic=True)[0]['in_index'],1)
        self.assertEqual(engine.phrases.matches([a,b,c,d],screen=True)[0]['in_index'],3)
        d['harmony']['status']='review'
        self.assertEqual(engine.phrases.matches([a,b,c,d],screen=True)[0]['in_index'],2)
    def test_energy_direction(self):
        for drop,expected in [(92,'Lift'),(68,'Dip'),(79,'Steady')]:
            self.assertEqual(self.pair(self.track(),self.track([],True,drop))['energy'],expected)
    def test_level_scale(self):
        b=np.ones((1000,3))
        b[:250]*=.08
        def measure(b):
            ref=self.blend.energy_levels(b,120)
            return self.blend.window(self.win,np.zeros(len(b)),b,ref,True)
        self.assertEqual(measure(b),measure(.01*b))
        self.assertLess(measure(b)['start_energy'],measure(b)['end_energy'])
        self.assertIsNone(measure(b[:550])['drop_energy'])
    def test_foreground(self):
        t=np.arange(16000*10)/16000
        phase=t%.5
        beat=np.sin(2*np.pi*55*phase)*np.exp(-12*phase)
        fixed=sum(np.sin(2*np.pi*220*i*t)/i for i in range(1,12))
        phi=2*np.pi*np.cumsum(182+5*np.sin(t*31))/16000
        singer=sum((.055+.02*np.sin(t*i*2))*np.sin(i*phi) for i in range(1,14))*(.5+.4*np.sin(t*13))
        def count(x):
            v,b=self.blend.extract(x.astype('f'),16000,120)
            w=dict(ms=0,end_ms=8000,bars=4)
            r=self.blend.window(w,v,b,self.blend.energy_levels(b,120),False)
            return r['voice'].count('1')
        self.assertEqual(count(beat),0)
        self.assertEqual(count(fixed+beat),0)
        self.assertEqual(count(np.random.default_rng(43).normal(size=len(t))),0)
        self.assertGreater(count(singer+.35*beat),8)
    def test_audition(self):
        import audition
        a=np.tile([.6,0],(64000,1))
        b=np.tile([0,.6],(64000,1))
        y=audition.crossfade(a,b,16000,48000,16000)
        self.assertEqual(y.shape,(80000,2))
        self.assertGreater(y[10000,0],y[10000,1])
        self.assertLess(y[70000,0],y[70000,1])
        self.assertLess(abs(y).max(),32767)
        with self.assertRaises(ValueError):audition.crossfade(a,b[:3],16000,48000,16000)

    def test_preview_rejects_unusable_timing_before_decoding(self):
        import audition
        p=dict(start_ms=0,end_ms=16000,launch_ms=0,drop_ms=16000,bars=8)
        for updates in (dict(bars=0),dict(end_ms=0),dict(drop_ms=0),dict(drop_ms=32000)):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                audition.render(Path('.'),[],dict(p,**updates),1)

class Serato08Tests(unittest.TestCase):
    def test_single_grid_lengths(self):
        packet=bytes([1,0])+struct.pack('>Iff',1,.125,120)
        for b in (packet,packet+bytes([47])):
            self.assertEqual(tags.grid({'Serato BeatGrid':b}),(.125,120))
        for b in (packet[:-1],packet+bytes(2),packet[:-4]+struct.pack('>f',float('nan'))):
            with self.assertRaises(ValueError):tags.grid({'Serato BeatGrid':b})

    def test_alignment_limits(self):
        from serato_check import decision,offsets
        def outcome(start,end):
            cues=[dict(pad=1,name='IN',ms=start),dict(pad=4,name='DROP 1',ms=end)]
            return decision(offsets(cues,(.1,120)))
        self.assertEqual(outcome(100,32100),'Aligned')
        self.assertEqual(outcome(60,32059),'Consistent offset')
        self.assertEqual(outcome(99,32061),'Drift')
        self.assertEqual(outcome(150,32151),'Large offset')
        self.assertEqual(outcome(100,32600),'Downbeat conflict')

    def test_review_matches_content(self):
        from serato_check import review
        r=dict(sha256='abc',cues=[dict(name='IN',pad=1,ms=200)],warnings=[],phrases={})
        ref=dict(grid=(.1,120),status='Aligned')
        review(r,{'other':ref})
        self.assertTrue(r['cues'])
        review(r,{'abc':ref})
        self.assertFalse(r['cues'])
        self.assertNotIn('phrases',r)
        self.assertEqual(r['review_cues'][0]['ms'],200)

    def test_partial_bar(self):
        x=np.ones((128,13))
        cues=engine.select(x,np.zeros(128),0,.5,-.1)
        self.assertEqual(cues[0]['ms'],1900)

    def test_repeat_check(self):
        p,f=pattern()
        r=engine.checked_plan(p,f)
        self.assertTrue(r['cues'])
        self.assertFalse(r['stability']['review_pads'])

    def test_unstable_downbeat(self):
        from unittest.mock import patch
        a=dict(cues=[dict(pad=4,ms=32000)],phrases={'exit':{}},warnings=[],bpm=120)
        b=dict(cues=[dict(pad=4,ms=32684)],warnings=[])
        with patch.object(engine,'plan',side_effect=[a,b]):
            z=engine.checked_plan(np.zeros((1,2)),np.zeros((1,2)))
        self.assertFalse(z['cues'])
        self.assertEqual(z['stability']['review_pads'],['4'])
        self.assertNotIn('phrases',z)

    def test_roundtrip_guard(self):
        import serato_check as sc,json
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name)
            source=folder/'source.mp3'
            source.write_bytes(b'\xff\xfb'+bytes(128))
            q=dict(name='DROP 1',ms=32060,color='ff8800',pad=4)
            plan=dict(file='source.mp3',copy='tagged.mp3',sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                      cues=[q],warnings=[])
            (folder/'plan.json').write_text(json.dumps([plan]))
            copy=folder/'tagged.mp3'
            tags.export(source,copy,plan)
            grid=tags.frame(3,b'GEOB',b'\0application/octet-stream\0\0Serato BeatGrid\0'+bytes([1,0])+struct.pack('>Iff',1,.1,120))
            _,items,data=tags.parse(copy.read_bytes())
            frames=b''.join(items)+grid
            copy.write_bytes(b'ID3'+bytes([3,0,0])+tags.sync(len(frames))+frames+data)
            original=copy.read_bytes()
            result=sc.check(folder,folder,folder)[0]
            self.assertEqual(result['status'],'Consistent offset')
            self.assertEqual(copy.read_bytes(),original)
            corrected=tags.objects(tags.parse((folder/result['new_copy']).read_bytes())[1])
            self.assertEqual(tags.read_new_cues(corrected['Serato Markers2'])[0][1],32100)
            source.write_bytes(b'changed')
            self.assertEqual(sc.check(folder,folder,folder)[0]['status'],'Review')
            q['ms']=32123
            with self.assertRaises(ValueError):sc.read_copy(copy,plan)

class SingleSaveTests(unittest.TestCase):
    def test_folder_scan_skips_generated_backups_but_allows_explicit_choice(self):
        import studio_model as model
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            song=root/'song.mp3';song.write_bytes(b'a')
            backup=root/'Pulse Backups';backup.mkdir()
            copied=backup/'saved.mp3';copied.write_bytes(b'b')
            temp=root/'.pulse-save-example';temp.mkdir()
            (temp/'unfinished.mp3').write_bytes(b'c')
            self.assertEqual(list(model.music_files(root)),[song])
            self.assertEqual(list(model.music_files(backup)),[copied])
            self.assertEqual(list(model.music_files(copied)),[copied])

    def make_row(self,path):
        import studio_model as model
        data=path.read_bytes()
        cue=dict(name='IN',pad=1,ms=100,color='cc0000')
        return dict(path=str(path),sha256=hashlib.sha256(data).hexdigest(),signature=model.signature(path),
                    cues=[cue],base=[cue.copy()],warnings=[],duration=60,bpm=120,anchor_ms=0)

    def test_original_save_backup_and_owned_marker_update(self):
        import studio_model as model
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'song.mp3'
            beatgrid=tags.frame(3,b'GEOB',b'\0application/octet-stream\0\0Serato BeatGrid\0'+bytes([1,0])+struct.pack('>Iff',1,.1,120))
            original=b'ID3'+bytes([3,0,0])+tags.sync(len(beatgrid))+beatgrid+b'\xff\xfb'+bytes(128)
            source.write_bytes(original)
            row=self.make_row(source)
            result=model.save_original(row)
            self.assertEqual(Path(result['backup']).read_bytes(),original)
            _,frames,audio=tags.parse(source.read_bytes())
            self.assertEqual(audio,b'\xff\xfb'+bytes(128))
            self.assertIn(beatgrid,frames)
            self.assertEqual(tags.read_new_cues(tags.objects(frames)['Serato Markers2'])[0][1],100)
            first=source.read_bytes()
            row.update(sha256=result['sha256'],signature=result['signature'],written_cues=[c.copy() for c in row['cues']])
            row['cues'][0]['ms']=500
            result=model.save_original(row)
            self.assertEqual(Path(result['backup']).read_bytes(),first)
            _,frames,audio=tags.parse(source.read_bytes())
            self.assertEqual(tags.read_new_cues(tags.objects(frames)['Serato Markers2'])[0][1],500)
            self.assertEqual(audio,b'\xff\xfb'+bytes(128))
            self.assertIn(beatgrid,frames)

    def test_foreign_markers_and_replacement_failure_preserve_original(self):
        import studio_model as model
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'song.mp3'
            source.write_bytes(b'\xff\xfb'+bytes(128))
            row=self.make_row(source)
            with patch('studio_model.os.replace',side_effect=PermissionError('file in use')):
                with self.assertRaises(PermissionError):model.save_original(row)
            self.assertEqual(source.read_bytes(),b'\xff\xfb'+bytes(128))
            saved=model.save_original(row)
            foreign=self.make_row(source)
            before=source.read_bytes()
            with self.assertRaisesRegex(ValueError,'Existing markers protected'):
                model.save_original(foreign)
            self.assertEqual(source.read_bytes(),before)
            self.assertTrue(Path(saved['backup']).exists())

    def test_changed_file_is_never_replaced(self):
        import studio_model as model
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'song.mp3'
            source.write_bytes(b'\xff\xfb'+bytes(128))
            row=self.make_row(source)
            source.write_bytes(b'new bytes')
            with self.assertRaisesRegex(ValueError,'Source changed'):
                model.save_original(row)
            self.assertEqual(source.read_bytes(),b'new bytes')

    def test_manual_guide_does_not_change_analysis(self):
        import studio_model as model
        row=dict(bpm=120,anchor_ms=100,duration=90,cues=[],base=[],warnings=[])
        model.set_guide(row,128,500)
        self.assertEqual(model.guide(row),(128,500))
        self.assertEqual((row['bpm'],row['anchor_ms']),(120,100))
        with self.assertRaises(ValueError):model.set_guide(row,0,0)

class ImportReportTests(unittest.TestCase):
    def test_decoder_error_includes_useful_reason(self):
        import subprocess
        from unittest.mock import patch
        failure=subprocess.CalledProcessError(1,['ffmpeg'],stderr=b'Invalid data found when processing input\n')
        with patch('engine.subprocess.check_output',side_effect=failure):
            with self.assertRaisesRegex(ValueError,'could not decode.*Invalid data'):
                engine.audio(Path('invalid.mp3'))

    def test_corrupt_report_does_not_block_startup_and_is_backed_up(self):
        import import_report
        with tempfile.TemporaryDirectory() as root:
            file=Path(root)/'import-report.json'
            file.write_text('{broken',encoding='utf8')
            report=import_report.ImportReport(root)
            self.assertIsNotNone(report.load_error)
            report.start([Path(root)/'song.mp3'])
            backup=list(Path(root).glob('import-report-recovery-*.json'))
            self.assertEqual(len(backup),1)
            self.assertEqual(backup[0].read_text(encoding='utf8'),'{broken')
            self.assertEqual(import_report.ImportReport(root).items[0]['status'],'cancelled')

    def test_report_survives_restart_and_retries_only_skipped_tracks(self):
        import import_report
        with tempfile.TemporaryDirectory() as root:
            first,second,third=[Path(root)/name for name in ('good.mp3','bad.mp3','wait.mp3')]
            report=import_report.ImportReport(root)
            report.start([first,second,third])
            report.set_status(first,'analyzing')
            report.set_status(first,'ready')
            report.set_status(second,'analyzing')
            report.set_status(second,'failed','Unsupported format')
            loaded=import_report.ImportReport(root)
            self.assertEqual([x['status'] for x in loaded.items],['ready','failed','cancelled'])
            self.assertEqual(loaded.retry_paths([1,2]),[second,third])
            with self.assertRaises(ValueError):loaded.retry_paths([0])
            with self.assertRaises(ValueError):loaded.retry_paths([-1])
            with self.assertRaises(ValueError):loaded.retry_paths([1,1])
            loaded.requeue([1])
            loaded.set_status(second,'analyzing')
            loaded.set_status(second,'ready')
            after=import_report.ImportReport(root)
            self.assertEqual([x['status'] for x in after.items],['ready','ready','cancelled'])
            self.assertEqual(after.items[2]['reason'],'Import interrupted before completion')

    def test_review_and_cancelled_reasons_are_kept(self):
        import import_report
        with tempfile.TemporaryDirectory() as root:
            a,b=Path(root)/'a.mp3',Path(root)/'b.mp3'
            report=import_report.ImportReport(root)
            report.start([a])
            report.append([b])
            report.set_status(a,'review','Check beatgrid')
            report.set_status(b,'cancelled','Stopped before analysis')
            loaded=import_report.ImportReport(root)
            self.assertEqual(loaded.items[0]['reason'],'Check beatgrid')
            self.assertEqual(loaded.retry_paths([1]),[b])

class BenchmarkTests(unittest.TestCase):
    def test_reviewed_pads_absence_misplacement_and_held_tracks(self):
        import benchmark
        refs=[{'file':'a.mp3','pads':{'3':None,'4':10000,'6':20000,'7':30000}},
              {'file':'b.mp3','pads':{'4':2000}}, {'file':'missing.mp3','pads':{'1':0}}]
        plan=[{'file':'a.mp3','warnings':[],'cues':[{'pad':4,'ms':10100},{'pad':6,'ms':21000}]},
              {'file':'b.mp3','warnings':['Review grid'],'cues':[]}]
        result=benchmark.evaluate(refs,plan,250)
        self.assertEqual(result['counts'],dict(matched=1,correctly_empty=1,extra=0,missed=1,misplaced=1,held=1))
        self.assertEqual(result['by_pad']['6']['misplaced'],1)
        self.assertEqual(result['missing_from_plan'],['missing.mp3'])
        self.assertEqual(result['precision'],.5)
        self.assertAlmostEqual(result['recall'],1/3)

    def test_extra_cues_and_invalid_references(self):
        import benchmark
        ref=[{'file':'a.mp3','pads':{'6':None}}]
        plan=[{'file':'a.mp3','warnings':[],'cues':[{'pad':6,'ms':500}]}]
        self.assertEqual(benchmark.evaluate(ref,plan)['counts']['extra'],1)
        with self.assertRaises(ValueError):benchmark.evaluate(ref,plan+plan)
        with self.assertRaises(ValueError):benchmark.evaluate([{'file':'a.mp3','pads':{'6':True}}],plan)
        with self.assertRaises(ValueError):benchmark.evaluate(ref,plan,float('nan'))

class SessionRecoveryTests(unittest.TestCase):
    def test_unavailable_track_survives_saving_another_and_reappears(self):
        import studio_model as model
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            song=root/'track.mp3'; song.write_bytes(b'original')
            row={'path':str(song),'signature':model.signature(song),'cues':[{'pad':1,'ms':1234}]}
            session=model.Session(root/'session');session.rows.append(row);session.save(row)
            original=session.key(row).read_bytes()
            moved=root/'temporarily-offline.mp3';song.rename(moved)
            offline=model.Session(root/'session');offline.load()
            self.assertEqual(offline.rows,[])
            self.assertEqual(offline.unavailable,[session.key(row).name])
            offline.save()
            self.assertEqual(session.key(row).read_bytes(),original)
            moved.rename(song)
            restored=model.Session(root/'session');restored.load()
            self.assertEqual(restored.rows[0]['cues'],row['cues'])
            self.assertEqual(restored.unavailable,[])

    def test_changed_track_keeps_its_previous_entry(self):
        import studio_model as model
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);song=root/'track.mp3';song.write_bytes(b'first')
            row={'path':str(song),'signature':model.signature(song),'cues':[{'pad':1,'ms':99}]}
            session=model.Session(root/'session');session.rows.append(row);session.save(row)
            song.write_bytes(b'changed contents')
            loaded=model.Session(root/'session');loaded.load();loaded.save()
            self.assertEqual(loaded.unavailable,[session.key(row).name])
            with self.assertRaisesRegex(ValueError,'protected'):loaded.save(row)
            self.assertEqual(model.Session(root/'session').key(row).read_bytes(),session.key(row).read_bytes())
            self.assertIn(session.key(row).name,json.loads(loaded.index.read_text(encoding='utf8'))['tracks'])

class ReadOnlyTransitionTests(unittest.TestCase):
    def test_marker_only_warning_can_be_used_for_read_only_matches(self):
        import studio_model as model
        from unittest.mock import patch
        base=[dict(pad=1,beat=0,ms=0)]
        protected=dict(base=base,cues=base,phrases={'exit':{}},warnings=[
            'Existing Serato markers are protected; saving cues is unavailable for this track.'])
        unsafe=dict(protected,warnings=['Serato grid and audio disagree. Check downbeat in Serato.'])
        old=dict(protected,warnings=['Existing markers protected. No copy exported.'])
        with patch.object(model.listening,'guided_pairs',side_effect=lambda rows:rows):
            got=model.matches([protected,unsafe,old])
        self.assertEqual(got[0]['cues'],base)
        self.assertEqual(got[1],{})
        self.assertEqual(got[2]['cues'],base)
        self.assertEqual(model.state(protected),'Review')

class CrateTests(unittest.TestCase):
    def test_crates_persist_membership_and_preserve_tracks(self):
        import studio_model as model
        with tempfile.TemporaryDirectory() as root:
            session=model.Session(root)
            row={'path':str(Path(root)/'song.mp3')}
            crates=model.Crates(session)
            crate=crates.create('Deep House')
            crates.set_track(crate['id'],row,True)
            crates.set_track(crate['id'],row,True)
            loaded=model.Crates(session)
            self.assertEqual(loaded.items[0]['tracks'],[session.key(row).name])
            with self.assertRaises(ValueError):loaded.create('deep house')
            loaded.rename(crate['id'],'After hours')
            self.assertEqual(model.Crates(session).items[0]['name'],'After hours')
            loaded.set_track(crate['id'],row,False)
            self.assertEqual(model.Crates(session).items[0]['tracks'],[])
            loaded.delete(crate['id'])
            self.assertEqual(model.Crates(session).items,[])

    def test_review_edits_remain_blocked_from_export(self):
        import studio_model as model
        row=dict(path='missing.mp3',cues=[],base=[],review_cues=[],warnings=['Timing uncertain'],duration=120,bpm=128)
        with self.assertRaises(ValueError):model.change(row,1,ms=500)
        row['review_cues']=model.change(row,1,ms=500,review=True)
        self.assertEqual(row['review_cues'][0]['ms'],500)
        self.assertEqual(model.state(row),'Review')
        with tempfile.TemporaryDirectory() as root:
            _,count=model.export([row],root)
            self.assertEqual(count,0)

if __name__=='__main__':unittest.main(verbosity=2)
