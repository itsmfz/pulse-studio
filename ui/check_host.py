"""Run the actual Windows WebView2 bridge off screen with a temporary session."""
from pathlib import Path
import sys
import subprocess
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Pulse'))
from desktop import QApplication, Desktop, QTimer, model
from test_prep import track


def main():
    app=QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        session=model.Session(root/'session')
        row=track(root)
        path=root/'silence.mp3'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=44100:cl=stereo',
                        '-t','120',str(path)],check=True)
        row.update(path=str(path),signature=model.signature(path))
        session.rows.append(row)
        view=Desktop(session,testing=True)
        output=root/'check.png'
        requested=False
        positions=[]
        view.bridge.player.positionChanged.connect(positions.append)
        def poll():
            nonlocal requested
            if view.initialized and not requested:
                requested=True
                QTimer.singleShot(800,lambda:view.bridge.command('{"op":"loop","index":0,"beats":4,"start":500,"end":2500}'))
                QTimer.singleShot(4000,lambda:view.write('capture:'+str(output)))
            if view.captures:
                view.write('close')
                timer.stop()
        timer=QTimer()
        timer.timeout.connect(poll)
        timer.start(100)
        view.ended.connect(lambda status:app.exit(status))
        QTimer.singleShot(25000,lambda:view.write('close'))
        status=app.exec()
        if status or not view.initialized or not view.captures or output.stat().st_size<10000:
            raise RuntimeError('Desktop handshake or capture failed')
        if not any(a>2200 and 400<=b<800 for a,b in zip(positions,positions[1:])):
            raise RuntimeError('Loop did not return to the first beat')
        print('Native WebView2 initialization, playback loop, capture and shutdown passed')


if __name__=='__main__':
    main()
