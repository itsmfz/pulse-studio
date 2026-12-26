"""Offline shadcn desktop shell using the Windows WebView2 runtime."""
import base64
import copy
import json
import logging
import math
import queue
import subprocess
import threading
from pathlib import Path
import sys
import tempfile

from PySide6.QtCore import (QBuffer, QIODevice, QLockFile, QObject,
                            QStandardPaths, Qt, QTimer, QUrl, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QWidget

import serato_check
import import_report
import prep
import benchmark
import updates
import studio_model as model
from controls import art, icon_pix
from studio import Task


def host():
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
    return root / "ui/host/Window.exe"


def cover(row):
    if not row.get("art"):
        return ""
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    art(row, 180).save(buf, "JPEG", 88)
    return "data:image/jpeg;base64," + base64.b64encode(bytes(buf.data())).decode()


class Bridge(QObject):
    event = Signal(str)

    def __init__(self, window, session):
        super().__init__(window)
        self.window = window
        self.session = session
        self.crates = model.Crates(session)
        self.report = import_report.ImportReport(session.root)
        self.rows = session.rows
        self.index = 0
        self.history = []
        self.redo = []
        self.metrics = {}
        self.profile = "Auto"
        self.loop = None
        self.bars = 0
        self.scope = None
        self.eq = False
        self.update_flag = session.root / 'disable-update-checks.flag'
        self.checking=False
        self.installing=False
        self.release=None
        self.jobs = set()
        self.queue = []
        self.active = None
        self.failures = []
        self.batch = 0
        self.covers = {}
        self.pairs = []
        self.mixing = False
        self.generation = 0
        self.saved_position = 0
        self.exporting = False
        self.saving = False
        self.clips = tempfile.TemporaryDirectory(prefix="PulseMix-")
        self.output = QAudioOutput(self)
        self.output.setVolume(.57)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.output)
        self.pending_position = None
        self.preview_end = None
        self.player.mediaStatusChanged.connect(self.loaded)
        self.player.positionChanged.connect(self.transport)
        self.loop_timer=QTimer(self)
        self.loop_timer.setInterval(10)
        self.loop_timer.timeout.connect(self.check_loop)
        self.player.playbackStateChanged.connect(self.sync_timer)
        self.player.playbackStateChanged.connect(self.transport)
        self.player.durationChanged.connect(self.transport)
        self.player.errorOccurred.connect(lambda *_: self.notice(self.player.errorString()))

    def send(self, kind, **data):
        self.event.emit(json.dumps(dict(kind=kind, **data), ensure_ascii=False))

    def notice(self, msg):
        self.send("notice", message=str(msg))

    def loaded(self, status):
        if status == QMediaPlayer.LoadedMedia and self.pending_position is not None:
            target, self.pending_position = self.pending_position, None
            if not self.mixing:
                self.player.setPosition(target)

    def sync_timer(self,*_):
        if self.player.isPlaying() and self.loop:self.loop_timer.start()
        else:self.loop_timer.stop()

    def check_loop(self):
        if not self.loop:
            self.loop_timer.stop()
        elif self.player.position()>=self.loop[1]-5:
            self.player.setPosition(self.loop[0])

    def transport(self, *_):
        p = self.player
        if self.preview_end is not None and p.position() >= self.preview_end:
            self.preview_end = None
            p.pause()
        if p.source().isEmpty():
            self.send("time", ms=0, duration=0, playing=False)
        else:
            self.send("time", loop=self.loop[2] if self.loop else 0,volume=self.output.volume(),ms=p.position(), duration=p.duration(), playing=p.isPlaying())

    def library(self, append=False):
        items = []
        for row in (self.rows[-1:] if append else self.rows):
            if row['path'] not in self.metrics:
                self.metrics[row['path']]=prep.metrics(row)
            if row["path"] not in self.covers:
                self.covers[row["path"]] = cover(row)
            key = row["harmony"]
            items.append(dict(**self.metrics[row['path']], rating=row.get('rating',0),tags=row.get('tags',''),
                              edited=[dict(pad=c['pad'],offset=(c['ms']-b['ms'])*row['bpm']/60000)
                                      for c in row['cues'] for b in row['base']
                                      if b['pad']==c['pad'] and b['ms']!=c['ms']],
                              eligible=bool(row['cues']),id=self.session.key(row).name,title=row["title"], artist=row["artist"], bpm=model.guide(row)[0],detected_bpm=row['bpm'],
                              duration=row["duration"], art=self.covers[row["path"]],
                              key=key["camelot"] if key.get("status") == "estimated" else "—",
                              state=model.state(row),warnings=row.get('warnings',[]),
                              saved_to_file='written_cues' in row and row['written_cues']==row['cues']))
        if append:
            self.send("append_tracks",items=items)
            return
        missing=[]
        for key in self.session.unavailable:
            try:
                data=json.loads((self.session.root/key).read_text(encoding='utf8'))
                missing.append(dict(id=key,path=data['path']))
            except (OSError,ValueError,KeyError,TypeError):
                continue
        self.send("library", items=items,missing=missing,profile=self.profile,updates=not self.update_flag.exists(),version=updates.VERSION)
        self.send("crates", crates=self.crates.items)

    def report_update(self):
        # Paths remain local to the user's machine and are never sent online.
        self.send("import_report", items=self.report.items)

    def report_status(self, path, status, reason=''):
        try:
            self.report.set_status(path, status, reason)
        except OSError as exc:
            logging.exception('Could not save import report')
            self.notice('Could not save import report: ' + str(exc))
        self.report_update()

    def cancel_pending(self):
        pending, self.queue = self.queue, []
        for path in pending:
            self.report_status(path, 'cancelled', 'Stopped before analysis')

    def track(self, full=False):
        if not self.rows:
            self.send("track", row=None, index=0)
            return
        row = self.rows[self.index]
        bpm,anchor=model.guide(row)
        detail = dict(redo=bool(self.redo),restore=bool(row.get('backup_hash')),
                      sections=(row.get('phrases') or {}).get('sections',[]),base=row['base'],
                      offsets=row.get('window_offsets_ms',[]),segments=row.get('segments',[]),
                      profileUsed=row.get('profile','Auto'),cues=row.get("review_cues", row["cues"]), warnings=row["warnings"],
                      state=model.state(row), undo=bool(self.history), anchor=anchor,bpm=bpm,
                      phase=0 if row.get('local_grid') else row.get("phrase_offset_beats", 0), source='Manual guide' if row.get('local_grid') else row["source"],
                      manual_grid=bool(row.get('local_grid')), detected_bpm=row['bpm'],
                      detected_anchor=row.get('anchor_ms'),
                      saved_to_file='written_cues' in row and row['written_cues']==row['cues'],
                      existing_serato_cues=row.get('existing_serato_cues'),
                      builds=row.get("builds", []), stability=row.get("stability"),
                      periodicity=row.get("periodicity"), peak=row.get("peak_ratio"))
        if full:
            detail["wave"] = row["wave"]
        self.send("track", row=detail, index=self.index)

    def select(self, index, resume=False):
        if index < 0 or index >= len(self.rows):
            return
        self.generation += 1
        self.loop=None
        self.preview_end = None
        self.mixing = False
        if not resume:
            self.history.clear()
            self.redo.clear()
            self.saved_position = 0
        self.index = index
        self.player.stop()
        row = self.rows[index]
        self.pending_position = self.saved_position
        self.player.setSource(QUrl.fromLocalFile(row["path"]))
        if self.player.isSeekable():
            self.player.setPosition(self.saved_position)
        self.track(True)
        self.transport()

    def edit(self, action, data):
        if self.saving:
            raise ValueError('Wait until the current save finishes.')
        row = self.rows[self.index]
        review = model.state(row) == "Review"
        if action in ("undo","redo"):
            stack=self.history if action=="undo" else self.redo
            if not stack:
                return
            new = stack[-1]
        elif action == "reset":
            new = copy.deepcopy(row.get("review_original",[]) if review else row["base"])
        else:
            pad = int(data["pad"])
            change = {k: data[k] for k in ("ms", "name", "color", "remove") if k in data}
            new = model.change(row, pad, review=review, **change)
        key = "review_cues" if review else "cues"
        old = row.get(key, row["cues"])
        if old == new:
            return
        if review and "review_original" not in row:
            row["review_original"] = copy.deepcopy(old)
        row[key] = new
        try:
            self.session.save(row)
        except Exception:
            row[key] = old
            raise
        if action == "undo":
            self.history.pop()
            self.redo.append(old)
        else:
            if action=="redo":self.redo.pop()
            else:self.redo.clear()
            self.history.append(old)
        self.library()
        self.track()
        if action == "edit" and "ms" in data:
            self.loop=None
            self.player.setPosition(round(data["ms"]))

    def batch_style(self, data):
        if self.saving or self.exporting or self.jobs or self.mixing:
            raise ValueError('Finish active work before applying cue styles.')
        if data['index']!=self.index:return
        pad=int(data['pad'])
        source=self.rows[self.index]
        cue=next(c for c in source.get('review_cues',source['cues']) if c['pad']==pad)
        changes=[]
        for i in dict.fromkeys(data['indices']):
            row=self.rows[i]
            if i==self.index or model.state(row)=='Review':continue
            old=next((c for c in row['cues'] if c['pad']==pad),None)
            if not old or (old['name'],old['color'])==(cue['name'],cue['color']):continue
            changes.append((row,model.change(row,pad,name=cue['name'],color=cue['color'])))
        if not changes:
            self.notice('No eligible matching pads need a change.')
            return
        if QMessageBox.question(self.window,'Apply cue style',
                f"Copy the name and color of pad {pad} to {len(changes)} local plans? Positions and MP3s stay unchanged.")!=QMessageBox.Yes:
            return
        backup=Path(tempfile.mkdtemp(prefix='Before-style-',dir=self.session.root))
        model.save_json(backup/'cues.json',[dict(path=r['path'],cues=r['cues']) for r,_ in changes])
        try:
            for row,cues in changes:
                self.session.save(dict(row,cues=cues))
                row['cues']=cues
        finally:
            self.library()
        self.notice(f'Updated {len(changes)} plans. Previous cues in {backup.name}.')

    def run(self, fn, done, failed=None):
        job = Task(fn, self)
        self.jobs.add(job)
        job.done.connect(done, Qt.QueuedConnection)
        job.failed.connect(failed or self.notice, Qt.QueuedConnection)
        job.finished.connect(lambda: self.jobs.discard(job))
        job.finished.connect(job.deleteLater)
        job.start()

    def check_updates(self):
        if self.checking or self.installing:return
        self.checking=True
        self.release=None
        self.send('update',status='checking')
        def done(release):
            self.checking=False
            self.release=release
            self.send('update',status='available' if release else 'current',
                      tag=release['tag'] if release else '',size=release['size'] if release else 0)
        def failed(_):
            self.checking=False
            self.send('update',status='error',message='Could not reach GitHub Releases. Check your connection or try later.')
        self.run(updates.check,done,failed)

    def install_update(self):
        if not self.release or self.checking or self.installing:return
        if self.active or self.jobs or self.queue or self.saving or self.exporting or self.player.isPlaying():
            self.notice('Pause playback and finish active tasks before updating.')
            return
        self.installing=True
        self.send('update',status='downloading',percent=0)
        release=self.release
        def progress(percent):
            self.send('update',status='verifying' if percent==100 else 'downloading',percent=percent)
        def failed(message):
            self.installing=False
            self.send('update',status='error',message='Update stopped. '+message)
        def done(_):
            self.send('update',status='restarting')
            if not self.window.should_close:
                self.window.should_close=True
                self.window.finish_when_idle()
        self.run(lambda:updates.install(release,progress),done,failed)

    def enqueue(self, paths, existing_report=False):
        if self.installing:return
        known = {Path(row["path"]) for row in self.rows} | set(self.queue) | {self.active}
        before = len(self.queue)
        protected = 0
        for path in map(Path, paths):
            for item in model.music_files(path):
                file = item.resolve()
                if self.session.key({'path': str(file)}).name in self.session.unavailable:
                    protected += 1
                    continue
                if file not in known:
                    self.queue.append(file)
                    known.add(file)
        if len(self.queue) == before:
            self.notice("A saved track has changed or was unavailable. Its previous edits are protected; restore the original file and reopen Pulse." if protected else "No new MP3 files found. Existing tracks are skipped.")
            return
        if protected:
            self.notice(f"{protected} previously saved track(s) have changed or were unavailable. Their edits are protected.")
        added = self.queue[before:]
        previous_items = copy.deepcopy(self.report.items)
        try:
            if existing_report:
                pass
            elif self.active:
                self.report.append(added)
            else:
                self.report.start(added)
        except OSError as exc:
            logging.exception('Could not save import report')
            self.queue = self.queue[:before]
            self.report.items = previous_items
            self.notice('Could not save import report: ' + str(exc))
            return
        self.report_update()
        self.batch += len(self.queue) - before
        if not self.active:
            self.next_file()

    def next_file(self):
        if not self.queue:
            self.active = None
            self.batch = 0
            self.send("scan", text="")
            if self.failures:
                self.notice(f"Skipped {len(self.failures)} files. {self.failures[0]}")
                self.failures.clear()
            else:
                self.notice("Analysis complete")
            if self.mixing:
                self.matches()
            return
        path = self.active = self.queue.pop(0)
        self.report_status(path, 'analyzing')
        self.send("scan", text=f"Analyzing {self.batch-len(self.queue)} of {self.batch}", file=path.name)

        def failed(message):
            self.failures.append(f"{path.name} · {message}")
            self.report_status(path, 'failed', message)
            self.next_file()

        def done(row):
            self.rows.append(row)
            try:
                self.session.save(row)
            except Exception as exc:
                self.rows.pop()
                failed(str(exc))
                return
            self.report_status(path, 'review' if model.state(row) == 'Review' else 'ready',
                               ' '.join(row.get('warnings', [])))
            self.library(append=True)
            if len(self.rows) == 1:
                self.select(0)
            self.next_file()

        checks = self.session.checks.copy()
        self.run(lambda: model.scan(path, checks,self.profile), done, failed)

    def rescan(self, index):
        if self.active or self.jobs or self.saving:
            raise ValueError('Wait for current work to finish before reanalyzing.')
        row = self.rows[index]
        if 'written_cues' in row or row.get('segments') or row['cues'] != row.get('base',[]) or row.get('review_original') is not None or row.get('local_grid'):
            raise ValueError('This track has cue edits. Reset or keep them before reanalyzing.')
        self.send('scan', text='Reanalyzing', file=row['file'])
        checks = self.session.checks.copy()
        def done(result):
            if index>=len(self.rows) or self.rows[index] is not row or row!=snapshot:
                failed("Track changed during analysis. Kept your edits.")
                return
            for key in ('rating','tags'):
                if key in row:result[key]=row[key]
            self.metrics.pop(row['path'],None)
            self.rows[index] = result
            try:
                self.session.save(result)
            except Exception as exc:
                self.rows[index] = row
                self.send('scan',text='')
                self.notice(exc)
                return
            self.send('scan',text='')
            self.library()
            if self.index == index:
                self.select(index)
            self.notice('Analysis refreshed. Review the cues before exporting.')
        def failed(message):
            self.send('scan',text='')
            self.notice(message)
        snapshot=copy.deepcopy(row)
        self.run(lambda: model.scan(Path(row['path']), checks,self.profile),done,failed)

    def matches(self):
        self.pairs = model.matches(self.rows,self.bars,self.scope)
        cache={}
        for pair in self.pairs:
            pair['eq']=self.eq
            pair['bass']=prep.bass_overlap(self.rows,pair,cache)
        pairs = []
        for pair in self.pairs:
            pairs.append({k: pair[k] for k in ("out_index", "in_index", "start_ms", "launch_ms", "end_ms", "drop_ms",
                                                 "bars", "tempo_change", "scope", "blend","bass","support","eq")})
        self.send("pairs", pairs=pairs)

    def preview(self, i):
        if not self.mixing:
            return
        pair = self.pairs[i]
        rows = list(self.rows)
        self.player.stop()
        self.player.setSource(QUrl())
        self.generation += 1
        token = self.generation

        def done(result):
            if token != self.generation:
                return
            path, info = result
            self.player.setSource(QUrl.fromLocalFile(path))
            self.send("clip", index=i, launch=info["launch"], drop=info["drop"])
            self.player.play()

        def failed(msg):
            if token == self.generation:
                self.send("clip", index=-1)
                self.notice(msg)

        self.run(lambda: model.preview(rows, pair, self.clips.name), done, failed)

    def export(self, all_tracks,indices=None):
        if self.exporting:
            return
        tracks = [self.rows[i] for i in indices] if indices is not None else (self.rows if all_tracks else [self.rows[self.index]])
        ready = [copy.deepcopy(model.public(r) | {"path": r["path"], "base": r["base"]})
                 for r in tracks if model.state(r) != "Review" and r["cues"]]
        if not ready:
            self.notice("No eligible cues to export.")
            return
        folder = QFileDialog.getExistingDirectory(self.window, f"Export {len(ready)} MP3 copies")
        if folder:
            self.exporting = True
            self.send("export", busy=True)

            def finish(error=None):
                self.exporting = False
                self.send("export", busy=False)
                if error:
                    self.notice(error)

            def done(result):
                finish()
                self.notice(f"Saved {result[1]} verified copies")
                self.open_folder(result[0])

            self.run(lambda: model.export(ready, folder), done, finish)

    def save_one(self,restore=False):
        if self.saving or self.exporting:
            return
        row=self.rows[self.index]
        if restore:
            if not row.get('backup_hash') or QMessageBox.question(self.window,'Restore backup',
                    'Replace this MP3 with its verified pre-save backup? Local edits will stay in Pulse.')!=QMessageBox.Yes:
                return
        elif model.state(row)=='Review' or not row['cues']:
            raise ValueError('Review this track before saving cues to the MP3.')
        if not restore and row.get('written_cues')==row['cues']:
            self.notice('These cues are already saved to this MP3.')
            return
        snapshot=copy.deepcopy(row)
        position=self.player.position()
        if not self.mixing:
            self.player.stop()
            self.player.setSource(QUrl())
        self.saving=True
        self.send('saving',busy=True)
        self.loop=None
        self.notice('Restoring backup…' if restore else 'Backing up the original and saving cues.')

        def finish():
            self.saving=False
            self.send('saving',busy=False)
            if self.rows and self.rows[self.index] is row and not self.mixing:
                self.pending_position=position
                self.player.setSource(QUrl.fromLocalFile(row['path']))

        def done(result):
            if restore:
                row.update(result)
                previous=row.pop('previous_cues',None)
                row.pop('written_cues',None)
                if previous is not None:row['written_cues']=previous
                row.pop('backup_hash',None)
                row.pop('backup',None)
            else:
                row.update(**result,backup_hash=snapshot['sha256'],previous_cues=snapshot.get('written_cues'),
                           written_cues=copy.deepcopy(snapshot['cues']))
            try:
                self.session.save(row)
            except Exception as exc:
                logging.exception('Saved MP3 but could not update Pulse session')
                self.notice('MP3 changed, but Pulse could not update its session. Backup: '+result.get('backup',snapshot.get('backup',''))+' — '+str(exc))
                finish()
                return
            finish()
            self.library()
            if self.rows and self.rows[self.index] is row:self.track()
            self.notice('Backup restored and verified.' if restore else 'Cues saved to the MP3. Backup: '+result['backup'])

        def failed(message):
            finish()
            self.notice('Could not save cues: '+message)

        # Release the media decoder before replacing the MP3 on Windows.
        QTimer.singleShot(150,lambda:self.run(lambda:prep.restore(snapshot) if restore else model.save_original(snapshot),done,failed))

    def open_folder(self, folder):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def check(self, load):
        if load:
            if self.active:
                self.notice("Wait for analysis to finish first.")
                return
            path = QFileDialog.getOpenFileName(self.window, "Load Serato check", "", "Report (*.json)")[0]
            if path:
                checks = serato_check.references(Path(path))
                if not all(isinstance(q.get("status"), str) for q in checks.values()):
                    raise ValueError("Invalid report")
                self.session.checks.update(checks)
                for row in self.rows:
                    if row["sha256"] in checks and not row["warnings"]:
                        serato_check.review(row, checks)
                        self.session.save(row)
                self.session.save()
                self.history.clear()
                self.redo.clear()
                self.library()
                self.track()
                self.notice("Applied timing report to matching tracks.")
            return
        source = QFileDialog.getExistingDirectory(self.window, "Choose Serato-analyzed export")
        if not source:
            return
        dest = QFileDialog.getExistingDirectory(self.window, "Save timing report")
        if dest:
            def audit():
                folder = Path(tempfile.mkdtemp(prefix="Grid-check-", dir=dest))
                serato_check.check(Path(source), folder)
                return folder
            self.run(audit, self.open_folder)

    @Slot(str)
    def command(self, payload):
        try:
            d = json.loads(payload)
            op = d["op"]
            if self.installing:return
            if op == "init":
                self.library()
                self.report_update()
                if self.report.load_error:
                    self.notice('The previous import report could not be read. It will be backed up when you start a new import.')
                elif self.session.unavailable:
                    self.notice(f'{len(self.session.unavailable)} saved track(s) are unavailable or changed. Their library entries are protected; reconnect or restore the files and reopen Pulse.')
                if self.rows:
                    self.select(self.index)
                else:
                    self.track()
                if not model.ffmpeg():self.notice("FFmpeg missing. Install FFmpeg and reopen Pulse before importing.")
                if not self.update_flag.exists() and not self.window.testing:self.check_updates()
            elif op=="check_updates":
                self.check_updates()
            elif op=="install_update":
                self.install_update()
            elif op=="updates":
                if d['enable']:
                    self.update_flag.unlink(missing_ok=True)
                    self.check_updates()
                else:self.update_flag.touch()
                self.library()
            elif op=="releases":
                QDesktopServices.openUrl(QUrl('https://github.com/itsmfz/pulse-studio/releases'))
            elif op=="profile":
                if self.active or self.jobs:raise ValueError("Wait for analysis to finish.")
                if d['name'] not in ('Auto','House','Techno','Fast EDM'):raise ValueError('Invalid profile')
                self.profile=d['name']
                self.library()
            elif op=="relink":
                if self.jobs or self.active or self.saving:raise ValueError('Wait for active work to finish.')
                path=QFileDialog.getOpenFileName(self.window,'Locate exact MP3 copy','','MP3 (*.mp3)')[0]
                if path:
                    prep.relink(self.session,self.crates,d['id'],path)
                    self.library()
                    self.select(len(self.rows)-1)
            elif op=="blind":
                guide=(Path(sys.executable).parent/'Review.html' if getattr(sys,'frozen',False)
                       else Path(__file__).resolve().parents[1]/'docs/Review.html')
                if not guide.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(guide))):
                    self.notice('Could not open Review.html.')
            elif op=="benchmark":
                name=QFileDialog.getOpenFileName(self.window,'Reviewed cue references','','JSON (*.json)')[0]
                if name:
                    plan=[dict(file=r['file'],sha256=r.get("sha256"),cues=r['base'],warnings=r['warnings']) for r in self.rows]
                    result=benchmark.report(json.loads(Path(name).read_text(encoding='utf-8-sig')),plan)
                    dest=Path(tempfile.mkdtemp(prefix="Benchmark-",dir=self.session.root))
                    model.save_json(dest/'results.json',result)
                    self.open_folder(dest)
            elif op=="interchange":
                selected=[self.rows[int(i)] for i in d['indices']]
                if not selected:raise ValueError('Choose tracks to export.')
                folder=QFileDialog.getExistingDirectory(self.window,'Export playlist and DJ XML')
                if folder:self.open_folder(prep.interchange(selected,folder))
            elif op == "crate_create":
                self.crates.create(d["name"])
                self.library()
            elif op == "crate_delete":
                self.crates.delete(d["id"])
                self.library()
            elif op == "crate_rename":
                self.crates.rename(d["id"],d["name"])
                self.library()
            elif op == "crate_track":
                self.crates.set_track(d["id"],self.rows[int(d["index"])],bool(d["add"]))
                self.library()
            elif op == "files":
                files = QFileDialog.getOpenFileNames(self.window, "Add tracks", "", "MP3 audio (*.mp3)")[0]
                if files:
                    self.enqueue(files)
            elif op == "folder":
                folder = QFileDialog.getExistingDirectory(self.window, "Add music folder")
                if folder:
                    self.enqueue([folder])
            elif op == "stop":
                self.cancel_pending()
                self.send("scan", text="Finishing current track")
            elif op == "report_retry":
                if self.active or self.jobs:
                    raise ValueError('Wait for the current work to finish before retrying.')
                paths=self.report.retry_paths(d['indices'])
                missing=[p for p in paths if not p.is_file()]
                if missing:
                    raise ValueError(f'{len(missing)} selected file(s) are no longer available. Check their original folders.')
                if any(self.session.key({'path':str(p.resolve())}).name in self.session.unavailable for p in paths):
                    raise ValueError('A saved track has changed or was unavailable. Restore the original and reopen Pulse to protect its edits.')
                known={Path(r['path']) for r in self.rows}
                if any(p in known for p in paths):
                    raise ValueError('A selected track is already in the library.')
                self.report.requeue(d['indices'])
                self.enqueue(paths, existing_report=True)
            elif op == "report_open":
                i=int(d['index'])
                if not 0<=i<len(self.report.items):raise ValueError('Invalid report item')
                path=self.report.items[i]['path']
                index=next((n for n,r in enumerate(self.rows) if r['path']==path),None)
                if index is None:raise ValueError('That track is no longer in the library.')
                self.select(index)
            elif op == "session":
                self.open_folder(self.session.root)
            elif op == "volume":
                self.output.setVolume(max(0, min(1, float(d["value"]))))
                self.transport()
            elif op in ("load", "audit"):
                self.check(op == "load")
            elif self.rows:
                if op=="batch_style":self.batch_style(d)
                elif op=="metadata":
                    row=self.rows[d['index']]
                    changes=dict(tags=str(d['tags']).strip()[:160],rating=max(0,min(5,int(d['rating']))))
                    self.session.save(dict(row,**changes))
                    row.update(changes)
                    self.library()
                elif op=="restore" and not self.mixing and d['index']==self.index:
                    self.save_one(True)
                elif op=="segments" and not self.mixing and d['index']==self.index:
                    row=self.rows[self.index]
                    points=sorted(set(map(int,d['points'])))
                    if len(points)>256 or any(t<0 or t>=row['duration']*1000 for t in points):
                        raise ValueError('Invalid downbeat position.')
                    self.session.save(dict(row,segments=points))
                    row['segments']=points
                    self.track()
                elif op=="loop" and not self.mixing and d['index']==self.index:
                    self.loop=None
                    self.transport()
                    if d.get('beats') in (4,8,16,32):
                        start,end=round(d['start']),round(d['end'])
                        if not 0<=start<end<=self.rows[self.index]['duration']*1000:
                            raise ValueError('Choose a loop inside this track.')
                        self.loop=start,end,d["beats"]
                        self.preview_end=None
                        self.player.setPosition(start)
                        self.player.play()
                        self.sync_timer()
                        self.transport()
                elif op == "select":
                    self.select(int(d["index"]))
                elif op == "toggle" and not self.player.source().isEmpty():
                    self.preview_end = None
                    self.player.pause() if self.player.isPlaying() else self.player.play()
                elif op == "cue_preview" and not self.mixing:
                    self.loop=None
                    cue = next((c for c in self.rows[self.index].get("review_cues",self.rows[self.index]["cues"]) if c['pad']==int(d['pad'])),None)
                    if cue:
                        bars=int(d.get('bars',1))
                        if bars not in (1,2,4):raise ValueError('Choose 1, 2 or 4 bars.')
                        duration=bars*240000/model.guide(self.rows[self.index])[0]
                        self.preview_end = min(round(self.rows[self.index]['duration']*1000),round(cue['ms']+duration))
                        self.player.setPosition(max(0,round(cue['ms']-duration)))
                        self.player.play()
                elif op in ("review_grid", "grid_reset") and not self.mixing and int(d['index']) == self.index:
                    row=self.rows[self.index]
                    before=copy.deepcopy(row.get('local_grid'))
                    if op == 'grid_reset':row.pop('local_grid',None)
                    else:model.set_guide(row,d['bpm'],d['anchor'])
                    try:self.session.save(row)
                    except Exception:
                        if before is None:row.pop('local_grid',None)
                        else:row['local_grid']=before
                        raise
                    self.library()
                    self.track()
                    self.notice('Local grid guide saved. Serato beatgrids and transition analysis are unchanged.')
                elif op == "seek":
                    self.preview_end = None
                    target = max(0, round(d["ms"]))
                    if self.loop and not self.loop[0]<=target<self.loop[1]:self.loop=None
                    if not self.player.isSeekable() and not self.mixing:
                        self.pending_position = target
                    self.player.setPosition(target)
                elif op == "mix":
                    if not self.mixing:
                        self.saved_position = self.player.position()
                    self.loop=None
                    self.preview_end=None
                    self.bars=int(d.get('bars',0))
                    self.eq=bool(d.get('eq'))
                    self.scope=set(d['indices']) if 'indices' in d else None
                    self.mixing = True
                    self.generation += 1
                    self.player.stop()
                    self.player.setSource(QUrl())
                    self.transport()
                    self.matches()
                elif op == "editor":
                    self.select(self.index, resume=True)
                elif op == "preview":
                    self.preview(int(d["index"]))
                elif op == "export":
                    self.export(d["all"],d.get("indices"))
                elif op == "save_one" and not self.mixing and int(d['index']) == self.index:
                    self.save_one()
                elif op == "rescan":
                    self.rescan(int(d["index"]))
                elif op == "reveal":
                    self.open_folder(Path(self.rows[d["index"]]["path"]).parent)
                elif op == "remove":
                    if self.saving:raise ValueError('Wait for the save to finish.')
                    i = int(d["index"])
                    row = self.rows[i]
                    if QMessageBox.question(self.window, "Remove track",
                            f"Remove {row['title']} and its cue edits from Pulse? The MP3 stays in place.") == QMessageBox.Yes:
                        self.rows.pop(i)
                        self.session.save()
                        self.session.key(row).unlink(missing_ok=True)
                        self.metrics.pop(row["path"],None)
                        self.covers.pop(row["path"], None)
                        self.library()
                        self.player.stop()
                        self.player.setSource(QUrl())
                        if self.rows:
                            self.select(min(i, len(self.rows)-1))
                        else:
                            self.index = 0
                            self.mixing = False
                            self.track()
                elif op in ("edit", "undo", "redo", "reset") and not self.mixing and d["index"] == self.index:
                    self.edit(op, d)
        except Exception as exc:
            logging.exception("Desktop command")
            self.notice(str(exc))


class Desktop(QWidget):
    """The WebView2 process owns the visible window. Qt handles audio and native dialogs."""
    received = Signal(str)
    ended = Signal(int)

    def __init__(self, session, testing=False):
        super().__init__()
        self.setWindowTitle("Pulse Studio")
        self.setWindowIcon(QIcon(icon_pix()))
        self.testing = testing
        self.bridge = Bridge(self, session)
        if testing:
            self.bridge.output.setMuted(True)
        self.outbox = queue.Queue()
        self.received.connect(self.receive, Qt.QueuedConnection)
        self.ended.connect(self.finished, Qt.QueuedConnection)
        self.bridge.event.connect(self.write)
        self.captures = 0
        self.initialized = False
        self.args = []
        self.should_close = False
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.process = subprocess.Popen(
            [str(host())] + (["--check"] if testing else []),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, encoding="utf8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW)
        threading.Thread(target=self.read_loop, daemon=True).start()
        threading.Thread(target=self.write_loop, daemon=True).start()

    def write(self, message):
        self.outbox.put(message)

    def read_loop(self):
        for line in self.process.stdout:
            self.received.emit(line.rstrip("\r\n"))
        self.outbox.put(None)
        self.ended.emit(self.process.wait())

    def write_loop(self):
        try:
            while True:
                message = self.outbox.get()
                if message is None:
                    return
                self.process.stdin.write(message + "\n")
                self.process.stdin.flush()
        except OSError:
            logging.exception("Window closed")

    @Slot(str)
    def receive(self, line):
        if line.startswith("file:"):
            self.bridge.enqueue([line[5:]])
            return
        if self.testing and line == "captured":
            self.captures += 1
            return
        if not line.startswith("{"):
            return
        op = json.loads(line)["op"]
        if op == "close":
            if self.should_close:
                return
            self.should_close = True
            self.bridge.cancel_pending()
            self.finish_when_idle()
            return
        if self.should_close:
            return
        self.bridge.command(line)
        if op == "init":
            self.initialized = True
            if self.args:
                self.bridge.enqueue(self.args)
                self.args = []
        if op in ("files","folder","load","audit","remove","relink","restore","benchmark","interchange","batch_style"):
            self.write("activate")


    def finish_when_idle(self):
        if self.bridge.jobs or self.bridge.active or self.bridge.saving:
            self.bridge.notice("Finishing the current task before closing…")
            QTimer.singleShot(350, self.finish_when_idle)
        else:
            self.write("close")

    def finished(self, status, *args):
        self.bridge.queue.clear()
        if self.bridge.jobs or self.bridge.saving:
            QTimer.singleShot(200, lambda: self.finished(status))
            return
        self.bridge.player.stop()
        self.bridge.player.setSource(QUrl())
        self.bridge.clips.cleanup()
        if not self.testing:
            if status or not self.initialized:
                QMessageBox.warning(self, "Pulse Studio", "Could not start the desktop window. Check Microsoft Edge WebView2 Runtime and the session log.")
            QApplication.exit(status)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Pulse Studio")
    app.setQuitOnLastWindowClosed(False)
    root = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    if not (root / "portable.flag").exists():
        root = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    session = model.Session(root / "Session")
    logging.basicConfig(filename=str(session.root / "studio.log"), level=logging.ERROR)
    lock = QLockFile(str(session.root / "studio.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "Pulse Studio", "This session is already open.")
        return 1
    if not host().is_file() or not (host().parent / "dist/index.html").is_file():
        QMessageBox.warning(None, "Pulse Studio", "Build the desktop interface first. See the README.")
        return 1
    session.load()
    try:
        view = Desktop(session)
    except (RuntimeError, OSError) as exc:
        QMessageBox.warning(None, "Pulse Studio", str(exc))
        return 1
    view.args = [p for p in sys.argv[1:] if Path(p).exists()]
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
