"""Release validation without using a DJ's library or MP3 collection."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree
from urllib.parse import unquote, urlparse
from unittest.mock import patch
import benchmark
import fixture
import tags
import studio_model
import shutil
from test_prep import track


class ReleaseTests(unittest.TestCase):
    def test_blind_report(self):
        a,b,c='0'*64,'1'*64,'2'*64
        refs=[dict(sha256=a,genre='house',pads={str(i):None if i!=4 else 8000 for i in range(1,9)}),
              dict(sha256=b,genre='techno',pads={'4':8000}),dict(sha256=c,pads={'1':1000})]
        plan=[dict(sha256=a,file='same.mp3',cues=[dict(pad=4,ms=8100)]),
              dict(sha256=b,file='same.mp3',warnings=['review'],cues=[])]
        r=benchmark.report(refs,plan)
        self.assertEqual(r['coverage'],dict(references=3,found=2,fully_reviewed=1,held=1,held_rate=.5))
        self.assertEqual(r['breakdown']['pad']['4']['median_abs_ms'],100)
        self.assertEqual(r['breakdown']['genre']['techno']['counts']['held'],1)
        self.assertEqual(r['breakdown']['split']['holdout']['counts']['matched'],1)
        self.assertEqual(r['missing_from_plan'],[c])
        with self.assertRaises(ValueError):benchmark.report(refs+refs,plan)
        with self.assertRaises(ValueError):benchmark.report(refs,plan+plan)
        with self.assertRaises(ValueError):benchmark.report([{'file':'a','pads':{}}],plan)

    def test_synthetic_corpus(self):
        refs=[]
        plan=[]
        for i in range(1000):
            uid=f'{i:08x}'+'a'*56
            refs.append(dict(sha256=uid,pads={'4':10000,'7':None},genre=str(i%4)))
            plan.append(dict(sha256=uid,cues=[dict(pad=4,ms=10000+i)]))
        r=benchmark.report(refs,plan)
        self.assertEqual(r['counts']['matched'],251)
        self.assertEqual(r['counts']['misplaced'],749)
        self.assertEqual(r['overall']['p95_abs_ms'],949)
        self.assertEqual(r['breakdown']['split']['holdout']['tracks'],200)

    def test_summary_append(self):
        from desktop import Bridge
        from PySide6.QtCore import QCoreApplication
        app=QCoreApplication.instance() or QCoreApplication([])
        with TemporaryDirectory() as d:
            root=Path(d)
            session=studio_model.Session(root/'session')
            row=track(root)
            session.rows.extend([row,dict(row,path='another.mp3')])
            bridge=Bridge(None,session)
            self.addCleanup(bridge.clips.cleanup)
            with patch.object(bridge,'send') as send:
                bridge.library(append=True)
            self.assertEqual(send.call_args.args,('append_tracks',))
            items=send.call_args.kwargs['items']
            self.assertEqual(len(items),1)
            self.assertEqual(len(items[0]['peaks']),512)
            self.assertEqual(items[0]['id'],session.key(session.rows[-1]).name)

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg required')
    def test_interchange_round_trip(self):
        with TemporaryDirectory() as d:
            folder=Path(d)/'Fixture & space'
            fixture.generate(folder)
            mp3=folder/'Pulse 21 Test Clicks.mp3'
            _,frames,audio=tags.parse(mp3.read_bytes())
            self.assertEqual(audio,tags.parse((folder/'calibration.mp3').read_bytes())[2])
            cues=tags.inspect_cues(tags.objects(frames)['Serato Markers2'])
            xml=next(folder.glob('Pulse-*/Pulse.xml'))
            doc=ElementTree.parse(xml)
            song=doc.find('COLLECTION/TRACK')
            self.assertEqual(doc.find('PLAYLISTS/NODE/NODE/TRACK').get('Key'),song.get('TrackID'))
            path=unquote(urlparse(song.get('Location')).path)
            self.assertEqual(path,'/'+mp3.as_posix().lstrip('/'))
            self.assertEqual(xml.with_suffix('.m3u8').read_text(encoding='utf8').strip(),str(mp3))
            markers=song.findall('POSITION_MARK')
            self.assertEqual(len(markers),8)
            self.assertEqual([(int(p.get('Num'))+1,round(float(p.get('Start'))*1000),p.get('Name')) for p in markers],
                             [(q['pad'],q['ms'],q['name']) for q in cues])


if __name__=='__main__':
    unittest.main()
