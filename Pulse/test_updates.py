"""Offline release selection, download boundaries and desktop commands."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
import updates


def release(version='2.2.0',suffix='-unsigned'):
    name=f'Pulse-Setup-{version}{suffix}.exe'
    return dict(tag_name='v'+version,prerelease='beta' in version,assets=[
        dict(name=name,size=100,state='uploaded'),
        dict(name=name+'.sig',size=384,state='uploaded')])


class UpdaterTests(unittest.TestCase):
    def test_channel_order(self):
        entries=[release('2.10.0-beta.3'),release('2.9.0'),release('2.10.0-beta.12')]
        self.assertEqual(updates.choose(entries)['tag'],'v2.10.0-beta.12')
        self.assertEqual(updates.choose(entries,'2.1.0')['tag'],'v2.9.0')
        self.assertEqual(updates.choose([release('2.1.0')])['tag'],'v2.1.0')
        self.assertIsNone(updates.choose([release('2.1.0-beta.2'),release('2.0.0')]))

    def test_reject_bad_assets_and_tags(self):
        for item in [dict(release(),draft=True),dict(release(),tag_name='../wrong'),
                     dict(release(),assets=release()['assets'][:1]),dict(release(),prerelease=True)]:
            self.assertIsNone(updates.choose([item]))
        for addr in ('http://github.com/a','https://github.com.example.com/a','https://other.invalid/'):
            with self.assertRaises(ValueError):
                updates.GitHubRedirect().redirect_request(None,None,302,'',{},addr)

    def test_download_size_and_progress(self):
        for size in [2,3,4]:
            with tempfile.TemporaryDirectory() as d, patch.object(updates,'request',return_value=io.BytesIO(b'abc')):
                dest=Path(d)/'asset'
                callback=Mock()
                if size==3:
                    updates.download('url',dest,size,callback)
                    self.assertEqual(dest.read_bytes(),b'abc')
                    callback.assert_called_with(100)
                else:
                    with self.assertRaises(ValueError):updates.download('url',dest,size,callback)

    def test_no_install_during_playback(self):
        from desktop import Bridge
        bridge=Mock()
        bridge.active=bridge.saving=bridge.checking=bridge.installing=bridge.exporting=False
        bridge.jobs=set()
        bridge.queue=[]
        bridge.player.isPlaying.return_value=True
        Bridge.install_update(bridge)
        bridge.run.assert_not_called()
        bridge.notice.assert_called_once()


if __name__=='__main__':
    unittest.main()
