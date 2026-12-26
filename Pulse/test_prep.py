"""Pulse 2.0 regression cases. No connection to a real session."""
import base64
import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree
import numpy as np
import audition
import prep
import studio_model as model
import tags


def track(folder):
    path=Path(folder)/'A & B.mp3'
    path.write_bytes(b'ID3'+bytes([3,0,0])+tags.sync(0)+b'\xff\xfb'+bytes(512))
    cues=[dict(name='IN',color='cc0000',pad=1,ms=100,beat=0),
          dict(name='DROP 1',color='ff8800',pad=4,ms=40000,beat=80)]
    return dict(path=str(path),file=path.name,artist='Test',title='A & B',harmony={},
                sha256=prep.digest(path),signature=model.signature(path),duration=120,
                cues=cues,base=cues.copy(),bpm=120,anchor_ms=0,warnings=[],source='audio',
                wave=base64.b64encode(bytes([250,127,100,28])*15000).decode())


class Preparation(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.row=track(self.root)

    def test_restore_and_verify(self):
        r=self.row
        original=Path(r['path']).read_bytes()
        changed=model.save_original(r)
        r.update(backup_hash=r['sha256'],written_cues=r['cues'],**changed)
        self.assertEqual(model.export([r],self.root)[1],1)
        backup=Path(r['backup'])
        backup.write_bytes(b'changed')
        with self.assertRaises(ValueError):prep.restore(r)
        self.assertEqual(prep.digest(Path(r['path'])),changed['sha256'])
        backup.write_bytes(original)
        prep.restore(r)
        self.assertEqual(Path(r['path']).read_bytes(),original)

    def test_relocation_preserves_crates(self):
        session=model.Session(self.root/'session')
        session.rows.append(self.row)
        session.save(self.row)
        crates=model.Crates(session)
        playlist=crates.create('Set')
        crates.set_track(playlist['id'],self.row,True)
        new=self.root/'moved.mp3'
        Path(self.row['path']).rename(new)
        session.load()
        wrong=self.root/'wrong.mp3'
        wrong.write_bytes(b'bad')
        with self.assertRaises(ValueError):prep.relink(session,crates,session.unavailable[0],wrong)
        prep.relink(session,crates,session.unavailable[0],new)
        session.load()
        self.assertEqual(Path(session.rows[0]['path']),new)
        self.assertEqual(playlist['tracks'],[session.key(session.rows[0]).name])

    def test_interchange_held_cues_excluded(self):
        folder=prep.interchange([self.row,dict(self.row,warnings=['hold'])],self.root)
        xml=ElementTree.parse(folder/'Pulse.xml')
        tracks=xml.findall('COLLECTION/TRACK')
        self.assertEqual(len(tracks[0].findall('POSITION_MARK')),2)
        self.assertEqual(len(tracks[1].findall('POSITION_MARK')),0)
        self.assertIn('%26',tracks[0].get('Location'))
        self.assertEqual((folder/'Pulse.m3u8').read_text().splitlines(),[self.row['path']]*2)

    def test_custom_windows_do_not_reuse_analysis(self):
        r=self.row
        r['phrases']=dict(exit=dict(ms=70000,end_ms=102000,bars=16),entries=[])
        r['cues']=model.change(r,4,ms=44000)
        r['cues']=model.change(r,8,ms=84000)
        custom=prep.timing(r,8)
        self.assertEqual(custom['phrases']['exit']['end_ms'],100000)
        self.assertEqual(custom['phrases']['entries'][0]['ms'],28000)
        self.assertEqual(r['phrases']['exit']['ms'],70000)
        self.assertIsNone(prep.timing(r,32)['phrases']['exit'])

    def test_bass_filter(self):
        t=np.arange(32000)/32000
        tone=np.sin(t*2*np.pi*50)[:,None].repeat(2,axis=1)
        a,b=audition.bass_swap(tone,tone,0,len(tone))
        self.assertLess(np.std(b[2000:9000]),.02)
        self.assertLess(np.std(a[-9000:-2000]),.02)
        np.testing.assert_allclose(a[:9000],tone[:9000])

    def test_review_edit_history(self):
        from desktop import Bridge
        from PySide6.QtCore import QCoreApplication
        app=QCoreApplication.instance() or QCoreApplication([])
        session=model.Session(self.root/'session')
        self.row['warnings']=['Protected']
        session.rows.append(self.row)
        bridge=Bridge(None,session)
        self.addCleanup(bridge.clips.cleanup)
        events=[]
        bridge.event.connect(lambda raw:events.append(json.loads(raw)))
        bridge.track(True)
        bridge.edit('edit',dict(pad=1,name='Start'))
        self.assertEqual(len(self.row['review_cues']),2)
        bridge.edit('undo',{})
        self.assertEqual(self.row['review_cues'][0]['name'],'IN')
        bridge.edit('redo',{})
        self.assertEqual(self.row['review_cues'][0]['name'],'Start')
        self.assertEqual(self.row['cues'][0]['name'],'IN')
        self.assertEqual(events[-1]['row']['state'],'Review')
        self.assertFalse(events[-1]['row']['redo'])


if __name__=='__main__':unittest.main()
