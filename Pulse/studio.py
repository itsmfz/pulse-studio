"""Pulse desktop"""
import sys,os,shutil,traceback,tempfile,json,copy,logging
from pathlib import Path
from PySide6.QtCore import Qt,QObject,QUrl,QTimer,QThread,Signal,QStandardPaths,QLockFile,QSize,Slot
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QPushButton,QLabel,QFrame,QHBoxLayout,
    QVBoxLayout,QGridLayout,QSizePolicy,QListWidget,QListWidgetItem,QAbstractItemView,QLineEdit,
    QSlider,QToolButton,QMenu,QFileDialog,QMessageBox,QStackedWidget,QScrollArea,QDialog,QComboBox,
    QColorDialog,QDialogButtonBox,QCheckBox,QInputDialog,QStyle)
from PySide6.QtGui import QDesktopServices,QKeySequence,QShortcut,QIcon,QFont,QCursor
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from controls import *
import studio_model as model
import serato_check

STYLE="""
QMainWindow,QWidget {background:#101216;color:#edf1f5;font:14px "Segoe UI"}
QFrame#top,QFrame#side,QFrame#deck,QFrame#tile{background:#16191e;border:1px solid #2a2e35}
QFrame#deck,QFrame#tile{border-radius:12px}
QLabel,QCheckBox{background:transparent;border:none}
QLabel#muted{color:#9ea7b2;font-size:13px}
QLabel#hint{color:#939eaa;font-size:12px}
QLabel#title{font-weight:700;font-size:25px}
QLabel#head{font-weight:600;font-size:18px}
QLabel#small{font:600 11px 'Segoe UI';color:#939ca7;letter-spacing:1.3px}
QLabel#brand{font:italic 900 22px 'Segoe UI Black';letter-spacing:1px}
QLabel#time{font:600 17px 'Cascadia Mono'}
QLabel#value{font:600 21px 'Cascadia Mono'}
QPushButton, QToolButton, QComboBox{border:1px solid #343a43;background:#20242b;font:600 13px 'Segoe UI';border-radius:7px;padding:8px 13px}
QPushButton:hover,QToolButton:hover,QComboBox:hover{background:#2e343e;border-color:#505864}
QPushButton:pressed{background:#404752}
QPushButton:disabled{color:#636c77;background:#181b20;border-color:#292d35}
QPushButton#primary:enabled,QPushButton#play:enabled{color:#101609;background:#c1fa63;border-color:#c1fa63}
QPushButton#primary:hover,QPushButton#play:hover{background:#d7ff93}
QPushButton#play{border-radius:20px;padding:0px;font:16px 'Segoe MDL2 Assets'}
QPushButton#flat,QPushButton#tab{background:transparent;border:none;color:#a7b0bb;padding:7px 11px}
QPushButton#flat:hover,QPushButton#tab:hover{background:#272b32;color:#f6f8fa}
QPushButton#flat:checked{color:#c1fa63;background:#2b3725}
QPushButton#tab:checked{background:#2a2f36;color:white}
QPushButton#tab{font-size:14px;padding:9px 16px}
QPushButton#glyph{font:14px 'Segoe MDL2 Assets';padding:5px 8px;background:transparent;border:none;color:#c1cad4}
QPushButton#glyph:hover{background:#323944}
QPushButton#glyph:disabled{color:#555f6a}
QLineEdit{border-radius:7px;background:#101216;border:1px solid #30353c;padding:8px 10px;selection-color:#101216;selection-background-color:#c1fa63}
QLineEdit:focus{border-color:#91b85a}
QListWidget,QScrollArea{border:none;background:transparent;outline:none}
QScrollBar:vertical{width:7px;background:transparent;margin:0px}
QScrollBar::handle:vertical{background:#3a4049;min-height:28px;border-radius:3px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0px}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:none}
QSlider::groove:horizontal{height:4px;border-radius:2px;background:#444b54}
QSlider::sub-page:horizontal{background:#c1fa63;border-radius:2px}
QSlider::handle:horizontal{background:#e4e9ee;border-radius:6px;width:12px;margin:-4px 0}
QMenu{background:#1f232a;border:1px solid #383f48;padding:6px}
QMenu::item{padding:8px 24px 8px 14px;border-radius:5px}
QMenu::item:selected{background:#323941}
QToolTip{background:#282f38;color:#fff;border:1px solid #505966;padding:5px}
"""
def txt(value='',kind=''):
    lab=QLabel(value);lab.setTextFormat(Qt.PlainText);lab.setObjectName(kind);return lab
def button(value,fn,kind='',tip=''):
    b=QPushButton(value);b.setObjectName(kind);b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda _=False:fn());b.setFocusPolicy(Qt.NoFocus)
    if tip:b.setToolTip(tip);b.setAccessibleName(tip)
    return b
def row(parent=None,m=(0,0,0,0),gap=8,vertical=False):
    lay=(QVBoxLayout if vertical else QHBoxLayout)(parent)
    lay.setContentsMargins(*m);lay.setSpacing(gap);return lay
def col(parent=None,m=(0,0,0,0),gap=8):return row(parent,m,gap,True)
def frame(name):
    f=QFrame();f.setObjectName(name);return f
def line(lay,*items):
    for x in items:
        if x is None:lay.addStretch()
        elif isinstance(x,int):lay.addSpacing(x)
        elif isinstance(x,(QHBoxLayout,QVBoxLayout,QGridLayout)):lay.addLayout(x)
        else:lay.addWidget(x)
    return lay

class Task(QThread):
    done=Signal(object)
    failed=Signal(str)
    def __init__(self,fn,parent):
        super().__init__(parent);self.fn=fn
    def run(self):
        try:self.done.emit(self.fn())
        except Exception as e:
            logging.exception('Background task')
            self.failed.emit(str(e) or type(e).__name__)

class Editor(QDialog):
    def __init__(self,win,q):
        super().__init__(win);self.setWindowTitle('Edit hot cue');self.setMinimumWidth(360)
        l=col(self,(22,20,22,20),12)
        self.name=QLineEdit(q['name']);self.name.setMaxLength(32)
        self.color=QColor('#'+q['color']);self.swatches=[]
        line(l,txt(f"Pad {q['pad']}  /  {model.stamp(q['ms'])}",'head'),txt('CUE NAME','small'),self.name,txt('COLOR','small'))
        pal=row()
        for c in PALETTE:
            b=button('',lambda c=c:self.choose(QColor(c)))
            b.setFixedSize(29,29);pal.addWidget(b);self.swatches.append((b,c))
        self.custom=button('Custom color',self.pick)
        self.choose(self.color)
        line(l,pal,self.custom,8,line(row(),button('Cancel',self.reject),button('Apply',self.accept,'primary')))
    def pick(self):
        c=QColorDialog.getColor(self.color,self)
        if c.isValid():self.choose(c)
    def choose(self,c):
        self.color=c
        for b,v in self.swatches:b.setStyleSheet(f'background:{v};border:2px solid {"white" if v==c.name() else v}; border-radius:14px;padding:0px')
        self.custom.setText('Custom color   '+c.name().upper())
        self.custom.setStyleSheet('border-color:'+c.name())

class Studio(QMainWindow):
    def __init__(self,root):
        super().__init__()
        self.setWindowTitle('Pulse  •  Cue Studio');self.setWindowIcon(QIcon(icon_pix()))
        area=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1380,area.width()-30),min(870,area.height()-55));self.setMinimumSize(990,645)
        self.src=model.Session(root);self.src.load()
        self.rows=self.src.rows;self.r=None;self.pad=1;self.undo=[];self.pos=0
        self.jobs=set();self.pending=[];self.scanning=False;self.batch=0;self.failures=[]
        self.previewing=False;self.mixFile=None;self.mixToken=0;self.busyExport=False
        self.clips=tempfile.TemporaryDirectory(prefix='PulseMix-')
        self.output=QAudioOutput(self);self.output.setVolume(.57)
        self.player=QMediaPlayer(self);self.player.setAudioOutput(self.output)
        self.player.positionChanged.connect(self.progress)
        self.player.playbackStateChanged.connect(self.showPlay)
        self.player.errorOccurred.connect(lambda *args:self.notice('Playback unavailable. '+self.player.errorString()))
        self.setAcceptDrops(True)
        panel=QWidget();self.setCentralWidget(panel)
        main=col(panel,gap=0);top=frame('top');top.setFixedHeight(70)
        bar=row(top,(23,0,22,0),10)
        logo=txt();logo.setPixmap(icon_pix(35))
        self.tabs=[button(t,lambda i=i:self.tab(i),'tab') for i,t in enumerate(['Cue editor','Transitions'])]
        for b in self.tabs:b.setCheckable(True)
        self.tabs[0].setChecked(True)
        self.exportButton=button('Export copies',self.exportMenu,'primary')
        line(bar,logo,txt('PULSE','brand'),26,*self.tabs,None,
             button('+  Add music',self.addMenu),self.exportButton,button('\ue712',self.more,'glyph','Options'))
        main.addWidget(top)
        body=row(gap=0);main.addLayout(body,1)
        side=frame('side');side.setFixedWidth(306);body.addWidget(side);s=col(side,(12,18,10,11),10)
        self.count=txt('','muted')
        self.search=QLineEdit();self.search.setPlaceholderText('Search title or artist');self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filterList)
        self.library=QListWidget();self.library.setItemDelegate(Tracks(self.library))
        self.library.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.library.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.library.currentRowChanged.connect(self.selectRow)
        self.library.itemDoubleClicked.connect(lambda _:self.toggle())
        self.library.setMouseTracking(True);self.library.setAcceptDrops(False)
        self.library.setContextMenuPolicy(Qt.CustomContextMenu)
        self.library.customContextMenuRequested.connect(self.trackMenu)
        self.filterBtns=[button(t,lambda i=i:self.filterState(i),'flat') for i,t in enumerate(['All','Edited','Review'])]
        for b in self.filterBtns:b.setCheckable(True)
        self.filterIndex=0;self.filterBtns[0].setChecked(True)
        line(s,line(row(m=(8,0,8,0)),txt('Library','head'),None,self.count),self.search,line(row(gap=4),*self.filterBtns,None))
        s.addWidget(self.library,1)
        self.status=txt('Drop MP3s or folders here','hint');self.status.setWordWrap(True)
        self.cancel=button('Stop',self.cancelQueue,'flat');self.cancel.hide()
        line(s,line(row(m=(7,0,4,0)),self.status,self.cancel))
        self.views=QStackedWidget();body.addWidget(self.views,1)
        self.editor=QWidget();self.views.addWidget(self.editor);self.makeEditor()
        self.transition=QWidget();self.views.addWidget(self.transition);self.makeTransitions()
        self.empty=QWidget();self.views.addWidget(self.empty);self.makeEmpty()
        self.note=txt('','hint');self.note.setFixedHeight(30);self.note.setContentsMargins(20,0,12,0)
        self.note.setStyleSheet('background:#121519;border-top:1px solid #252b31;color:#abb4c0')
        main.addWidget(self.note)
        self.notice('Space   Play / pause       •       1–8   Jump to pad       •       Ctrl+Z   Undo       •       Edits saved locally')
        self.keys=[]
        for k,fn in [('Space',self.toggle),('Ctrl+Z',self.undoEdit),('Ctrl+O',self.pickFiles),('Ctrl+F',self.search.setFocus)]:
            self.shortcut(k,fn)
        for i in range(1,9):self.shortcut(str(i),lambda i=i:self.selectPad(i))
        self.refreshList(0)
        self.library.setFocus()
        QApplication.instance().focusChanged.connect(self.focusChanged)
    def focusChanged(self,old,new):
        for sh in self.keys:
            if not sh.key().toString().startswith('Ctrl+'):sh.setEnabled(new is not self.search)
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if not hasattr(self,'wave'):return
        compact=self.height()<800
        self.editor.layout().setSpacing(6 if compact else 13)
        self.editor.layout().setContentsMargins(17 if compact else 25,8 if compact else 19,17 if compact else 25,8 if compact else 17)
        self.wave.setMinimumHeight(90 if compact else 162)
        for b in self.pads:b.setMinimumHeight(60 if compact else 72)
        self.library.parentWidget().setFixedWidth(265 if self.width()<1200 else 306)
    def shortcut(self,k,fn):
        sh=QShortcut(QKeySequence(k),self)
        sh.activated.connect(lambda:fn() if not self.search.hasFocus() or k.startswith('Ctrl+') else None)
        self.keys.append(sh)
    def makeEditor(self):
        l=col(self.editor,(25,19,25,17),13)
        head=row(gap=16)
        self.cover=txt();self.cover.setFixedSize(73,73)
        self.title=txt('','title');self.artist=txt('','muted')
        for item in (self.title,self.artist):item.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.bpm=txt('','value');self.key=txt('','value');self.key.setStyleSheet('color:'+LIME)
        self.length=txt('','value')
        line(head,self.cover);head.addLayout(line(col(gap=2),self.title,self.artist),1)
        for t,q in [('BPM',self.bpm),('KEY',self.key),('LENGTH',self.length)]:
            head.addSpacing(9)
            line(head,line(col(gap=2),txt(t,'small'),q))
        self.warn=txt();self.warn.setStyleSheet('background:#382d21;color:#ffd396;padding:8px;border-radius:5px;font-size:12px')
        self.warn.setWordWrap(True);self.warn.hide()
        line(l,head,self.warn)
        deck=frame('deck');l.addWidget(deck,1);v=col(deck,(13,7,13,10),6)
        self.zoom=txt('1×','muted')
        self.snap=button('Snap to beat',lambda:None,'flat','Snap moved cues to the nearest estimated beat')
        self.snap.setCheckable(True);self.snap.setChecked(True)
        self.source=txt('','hint')
        line(v,line(row(gap=5),txt('WAVEFORM','small'),6,self.source,None,self.snap,8,
             button('\ue738',lambda:self.wave.magnify(self.wave.zoom//2),'glyph','Zoom out'),self.zoom,
             button('\ue710',lambda:self.wave.magnify(self.wave.zoom*2),'glyph','Zoom in')))
        self.wave=Wave();v.addWidget(self.wave,1)
        self.wave.seek.connect(self.seek);self.wave.selectCue.connect(self.selectPad);self.wave.dragCue.connect(self.setHere)
        self.wave.zoomChange.connect(lambda k:self.zoom.setText(str(k)+'×'))
        self.play=button('\ue768',self.toggle,'play','Play or pause');self.play.setFixedSize(40,40)
        self.now=txt('00:00.000','time');self.dur=txt('','muted')
        volume=QSlider(Qt.Horizontal);volume.setRange(0,100);volume.setValue(57);volume.setFixedWidth(80)
        volume.valueChanged.connect(lambda n:self.output.setVolume(n/100))
        volume.setToolTip('Preview volume')
        line(v,line(row(m=(0,3,5,0),gap=8),button('\ue892',lambda:self.seek(0),'glyph','Back to start'),
             self.play,5,self.now,self.dur,None,
             button('− 1 bar',lambda:self.skip(-4),'flat'),button('+ 1 bar',lambda:self.skip(4),'flat'),9,
             button('\ue767',lambda:self.output.setMuted(not self.output.isMuted()),'glyph','Mute or unmute'),volume))
        self.summary=txt('','muted')
        self.back=button('Undo',self.undoEdit,'flat')
        self.restore=button('Reset cues',self.reset,'flat')
        line(l,line(row(gap=7),txt('Hot cues','head'),self.summary,None,self.back,self.restore))
        self.pads=[];grid=QGridLayout();grid.setSpacing(8)
        for i in range(1,9):
            b=Pad(i);b.clicked.connect(lambda _,i=i:self.selectPad(i))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _,i=i:self.editPad(i))
            b.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
            b.setMaximumHeight(88);self.pads.append(b);grid.addWidget(b,(i-1)//4,(i-1)%4)
        l.addLayout(grid)
        self.selected=txt('','small')
        self.put=button('Set here',lambda:self.setHere(self.pad,self.pos))
        self.rename=button('Name && color',lambda:self.editPad(self.pad))
        self.delete=button('Clear',lambda:self.modify(self.pad,remove=True),'flat')
        self.earlier=button('−1',lambda:self.nudge(-1),'flat','Move one beat earlier')
        self.later=button('+1',lambda:self.nudge(1),'flat','Move one beat later')
        line(l,line(row(gap=5),self.selected,None,self.earlier,txt('beat','hint'),self.later,4,self.put,self.rename,self.delete))
    def makeEmpty(self):
        l=col(self.empty,(40,20,40,20),16)
        picture=txt();picture.setPixmap(icon_pix(68));picture.setAlignment(Qt.AlignCenter)
        title=txt('Bring in your tracks','title');title.setAlignment(Qt.AlignCenter)
        desc=txt('Drop MP3s or a folder here. Pulse analyzes them locally and exports separate Serato copies.','muted')
        desc.setWordWrap(True);desc.setAlignment(Qt.AlignCenter)
        actions=row();line(actions,None,button('Choose MP3s',self.pickFiles,'primary'),button('Add folder',self.pickFolder),None)
        line(l,None,picture,title,desc,actions)
        l.addStretch()
    def makeTransitions(self):
        v=col(self.transition,(25,22,25,14),12)
        self.pairCount=txt('','muted')
        line(v,line(row(),txt('Transitions','title'),None,self.pairCount))
        note=txt('Matches use detected phrases, tempo and key. Orange warnings flag possible vocal overlap. Manual pad edits do not change the audio analysis.','muted')
        note.setWordWrap(True);v.addWidget(note)
        self.mixList=QScrollArea();self.mixList.setWidgetResizable(True);v.addWidget(self.mixList,1)
        self.mixName=txt('Choose a transition to hear it','muted')
        self.mixName.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.mixTime=txt('','hint')
        self.mixPlay=button('\ue768',self.toggle,'play','Play or pause the transition');self.mixPlay.setFixedSize(40,40)
        self.mixPlay.setEnabled(False)
        self.mixSlider=QSlider(Qt.Horizontal)
        self.mixSlider.sliderMoved.connect(lambda ms:self.player.setPosition(ms) if self.previewing and self.mixFile else None)
        line(v,line(row(),self.mixName,self.mixTime),line(row(),self.mixPlay,self.mixSlider))
    def notice(self,s):
        self.note.setText(s);self.note.setToolTip(s)
    def task(self,fn,done,fail):
        job=Task(fn,self)
        self.jobs.add(job)
        job.done.connect(done,Qt.QueuedConnection);job.failed.connect(fail,Qt.QueuedConnection)
        job.finished.connect(lambda:self.jobs.discard(job))
        job.finished.connect(job.deleteLater);job.start()
    def filterState(self,i):
        self.filterIndex=i
        for j,b in enumerate(self.filterBtns):b.setChecked(j==i)
        self.filterList()
    def filterList(self):
        key=self.search.text().strip().casefold();visible=0
        for i,r in enumerate(self.rows):
            show=key in (r['title']+' '+r['artist']+' '+r['file']).casefold()
            if self.filterIndex:show=show and model.state(r)==self.filterBtns[self.filterIndex].text()
            self.library.item(i).setHidden(not show)
            if show:visible+=1
        self.count.setText(f'{visible} / {len(self.rows)}' if visible!=len(self.rows) else f'{visible} tracks')
    def setItem(self,it,r):
        it.setData(Qt.UserRole,{k:r[k] for k in ('title','artist','cues','base','warnings','harmony','bpm') if k in r})
        it.setToolTip(r['path']+'\n'+model.state(r))
    def insert(self,r):
        item=QListWidgetItem();self.setItem(item,r)
        item.setData(Qt.DecorationRole,art(r,40));self.library.addItem(item)
    def refreshList(self,index):
        self.library.blockSignals(True);self.library.clear()
        for r in self.rows:self.insert(r)
        self.library.blockSignals(False)
        self.filterList()
        self.exportButton.setEnabled(bool(self.rows) and not self.busyExport)
        if self.rows:self.library.setCurrentRow(min(index,len(self.rows)-1))
        else:
            self.player.stop();self.player.setSource(QUrl());self.r=None
            self.tab(0)
    def selectRow(self,index):
        if not 0<=index<len(self.rows):return
        self.r=r=self.rows[index]
        self.pad=1;self.undo=[];self.pos=0
        self.cover.setPixmap(art(r,73))
        self.notice('Space   Play / pause       •       1–8   Jump to pad       •       Ctrl+Z   Undo       •       Edits saved locally');self.title.setText(r['title']);self.title.setToolTip(r['title'])
        self.artist.setText(r['artist']);self.artist.setToolTip(r['artist'])
        self.bpm.setText('%g'%round(r['bpm'],2))
        key=r['harmony'];ok=key.get('status')=='estimated'
        self.key.setText(key['camelot'] if ok else '—')
        self.key.setToolTip((key.get('key') or '') if ok else (key.get('reason') or 'Uncertain key'))
        self.length.setText(model.stamp(r['duration']*1000,False))
        self.warn.setVisible(bool(r['warnings']));self.warn.setText('Review only    •    '+' '.join(r['warnings']))
        self.source.setText('Serato grid' if r['source'].startswith('Serato') else 'Audio analysis')
        self.wave.load(r);self.zoom.setText('1×');self.dur.setText('/  '+self.length.text())
        self.tab(0);self.refreshPads()
    def tab(self,i):
        self.mixToken+=1
        oldpos=self.pos
        self.player.stop();self.player.setSource(QUrl())
        self.pos=oldpos
        self.previewing=i==1;self.mixFile=None
        self.views.setCurrentIndex(i if self.rows else 2)
        for j,b in enumerate(self.tabs):b.setChecked(i==j)
        if not self.rows:return
        if self.previewing:
            self.mixPlay.setEnabled(False);self.mixName.setText('Choose a transition to hear it')
            self.mixTime.clear();self.mixSlider.setValue(0)
            self.populatePairs()
        elif self.r:
            self.player.setSource(QUrl.fromLocalFile(self.r['path']))
            self.seek(self.pos)
    def progress(self,ms):
        if self.previewing:
            self.mixSlider.setRange(0,max(1,self.player.duration()))
            if not self.mixSlider.isSliderDown():self.mixSlider.setValue(ms)
            self.mixTime.setText(model.stamp(ms,False)+' / '+model.stamp(self.player.duration(),False))
        elif self.r:
            self.pos=ms;self.now.setText(model.stamp(ms));self.wave.setTime(ms)
    def seek(self,ms):
        if self.previewing or not self.r:return
        ms=min(self.wave.total-1,max(0,int(ms)))
        self.player.setPosition(ms);self.progress(ms)
    def skip(self,beats):
        self.seek(round(self.pos+beats*60000/self.r['bpm']))
    def toggle(self):
        if not self.r or (self.previewing and not self.mixFile):return
        if self.player.isPlaying():self.player.pause()
        else:self.player.play()
    def showPlay(self,*args):
        for b in (self.play,self.mixPlay):b.setText('\ue769' if self.player.isPlaying() else '\ue768')
    def cue(self,i):
        return next((c for c in self.r.get('review_cues',self.r['cues']) if c['pad']==i),None)
    def refreshPads(self):
        r=self.r;ready=model.state(r)!='Review';q=self.cue(self.pad)
        for i,b in enumerate(self.pads,1):
            b.cue=self.cue(i);b.selected=i==self.pad
            b.setToolTip((b.cue['name']+'  •  '+b.cue['reason']) if b.cue else 'Empty pad')
            b.update()
        self.summary.setText(f"   {len(r.get('review_cues',r['cues']))} / 8    ·    {model.state(r)}")
        self.selected.setText('PAD  '+str(self.pad)+'   /   '+(model.stamp(q['ms']) if q else 'EMPTY'))
        self.put.setEnabled(ready)
        for b in [self.rename,self.delete,self.earlier,self.later]:b.setEnabled(ready and bool(q))
        self.back.setEnabled(bool(self.undo));self.restore.setEnabled(model.state(r)=='Edited')
        self.wave.update()
    def selectPad(self,i):
        if not self.r or self.previewing:return
        self.pad=i;q=self.cue(i)
        if q:self.seek(q['ms'])
        self.refreshPads()
        self.notice(q['reason'] if q else 'Seek to the desired position, then select Set here.')
    def editPad(self,i):
        q=self.cue(i)
        if not q or self.r['warnings']:return
        editor=Editor(self,q)
        if editor.exec():self.modify(i,name=editor.name.text(),color=editor.color.name()[1:])
    def setHere(self,i,ms):
        if self.snap.isChecked() and 'anchor_ms' in self.r:
            step=60000/self.r['bpm'];a=self.r['anchor_ms']
            snapped=round(a+round((ms-a)/step)*step)
            if not 0<=snapped<self.wave.total:
                self.notice('Nearest beat is outside the track. Choose another beat or turn snap off.');return
            ms=snapped
        self.modify(i,ms=ms)
    def nudge(self,d):
        q=self.cue(self.pad)
        if q:self.modify(self.pad,ms=q['ms']+d*60000/self.r['bpm'])
    def modify(self,i,**kw):
        try:updated=model.change(self.r,i,**kw)
        except ValueError as e:self.notice(str(e));return
        self.commit(updated,i)
        if 'ms' in kw:self.seek(self.cue(i)['ms'])
    def commit(self,updated,i,remember=True):
        if remember:self.undo.append((self.r['cues'],self.pad))
        self.r['cues']=updated;self.pad=i
        self.src.save(self.r);self.setItem(self.library.currentItem(),self.r)
        self.filterList();self.refreshPads()
        self.notice('Edits saved locally. Export creates a new MP3 copy.')
    def undoEdit(self):
        if self.undo and not self.previewing:self.commit(*self.undo.pop(),remember=False)
    def reset(self):
        self.commit(copy.deepcopy(self.r['base']),1)
    def pathMenu(self,b,actions):
        menu=QMenu(self)
        for name,fn in actions:menu.addAction(name,fn)
        menu.exec(b.mapToGlobal(b.rect().bottomLeft()) if b else QCursor.pos())
    def addMenu(self):
        choices=[('Add MP3 files…',self.pickFiles),('Add folder and subfolders…',self.pickFolder)]
        self.pathMenu(None,choices)
    def pickFiles(self):
        paths=QFileDialog.getOpenFileNames(self,'Add tracks',str(Path.home()/'Music'),'MP3 audio (*.mp3)')[0]
        if paths:self.enqueue(paths)
    def pickFolder(self):
        path=QFileDialog.getExistingDirectory(self,'Add a music folder',str(Path.home()/'Music'))
        if path:self.enqueue([path])
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls() and any(url.isLocalFile() for url in e.mimeData().urls()):e.acceptProposedAction()
    def dropEvent(self,e):
        self.enqueue([url.toLocalFile() for url in e.mimeData().urls() if url.isLocalFile()]);e.acceptProposedAction()
    def enqueue(self,paths):
        unique=set(self.pending)|{Path(r['path']) for r in self.rows}
        if self.scanning:unique.add(self.active)
        n=0
        for p in map(Path,paths):
            for f in (p.rglob('*.mp3') if p.is_dir() else [p]):
                if f.suffix.lower()!='.mp3' or not f.is_file():continue
                f=f.resolve()
                if f not in unique:
                    unique.add(f);self.pending.append(f);n+=1
        if not n:self.notice('No new MP3s found. Tracks already in your library are skipped.');return
        self.batch+=n
        if not self.scanning:
            self.filterState(0);self.search.clear();self.failures=[];self.nextFile()
    def nextFile(self):
        if not self.pending:
            self.scanning=False;self.batch=0;self.cancel.hide()
            self.status.setText('Drop MP3s or folders here')
            if self.failures:
                self.notice('Skipped '+str(len(self.failures))+' file(s). '+self.failures[0])
                self.note.setToolTip('\n'.join(self.failures))
            else:self.notice('Analysis complete. Changes stay local until you export a copy.')
            if self.previewing and not self.mixFile:self.populatePairs()
            return
        self.scanning=True;self.active=self.pending.pop(0)
        self.status.setText(f'Analyzing {self.batch-len(self.pending)} of {self.batch}…')
        self.status.setToolTip(self.active.name);self.cancel.show()
        self.task(lambda:model.scan(self.active,self.src.checks),self.scanned,self.scanFailed)
    def scanned(self,r):
        self.rows.append(r);self.src.save(r);self.insert(r);self.filterList()
        self.exportButton.setEnabled(True)
        if len(self.rows)==1:self.library.setCurrentRow(0)
        self.nextFile()
    def scanFailed(self,reason):
        self.failures.append(self.active.name+' · '+reason);self.nextFile()
    def cancelQueue(self):
        self.pending=[];self.status.setText('Finishing current track…')
    def trackMenu(self,point):
        item=self.library.itemAt(point)
        if not item:return
        i=self.library.row(item)
        self.pathMenu(None,[('Open containing folder',lambda:self.openDir(Path(self.rows[i]['path']).parent)),
            ('Remove from Pulse…',lambda:self.remove(i))])
    def remove(self,i):
        if QMessageBox.question(self,'Remove from Pulse','Remove this track and its local cue edits from Pulse? The MP3 stays in place.')!=QMessageBox.Yes:return
        r=self.rows.pop(i);self.src.save();self.src.key(r).unlink(missing_ok=True)
        self.refreshList(i)
    def openDir(self,path):QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    def more(self):
        self.pathMenu(None,[('Load Serato check…',self.loadCheck),('Check analyzed copies…',self.audit),
                            ('Open session folder',lambda:self.openDir(self.src.root)),
                            ('About Pulse',lambda:QMessageBox.information(self,'Pulse 1.0','Local MP3 cue editor for steady 4/4 tracks. Use the mouse wheel to zoom and drag cue flags to edit. Right-click any filled pad to rename it. Existing Serato markers are protected.'))])
    def loadCheck(self):
        path=QFileDialog.getOpenFileName(self,'Open a Serato check report','','Serato report (*.json)')[0]
        if not path:return
        try:
            checks=serato_check.references(Path(path))
            if not all(isinstance(q.get('status'),str) for q in checks.values()):raise ValueError('Invalid report')
            self.src.checks.update(checks)
            for r in self.rows:
                if r['sha256'] in checks and not r['warnings']:
                    serato_check.review(r,checks);self.src.save(r)
            self.src.save();self.refreshList(max(0,self.library.currentRow()))
            self.notice('Applied the Serato check to matching audio sources.')
        except Exception as e:QMessageBox.warning(self,'Cannot read report',str(e))
    def audit(self):
        source=QFileDialog.getExistingDirectory(self,'Select a Pulse export after analysis in Serato')
        if not source:return
        dest=QFileDialog.getExistingDirectory(self,'Save the timing report in…')
        if dest:
            def run():
                folder=Path(tempfile.mkdtemp(prefix='Grid-check-',dir=dest))
                report=serato_check.check(Path(source),folder)
                return folder,len(report)
            self.task(run,lambda res:self.exported(res,'reports'),self.exportFailed)
    def exportMenu(self):
        if self.busyExport:return
        self.pathMenu(self.exportButton,[('Selected track…',lambda:self.export([self.r])),
            ('All eligible tracks…',lambda:self.export(self.rows))])
    def export(self,tracks):
        ready=[copy.deepcopy(model.public(r)|{'path':r['path'],'base':r['base']}) for r in tracks if r and model.state(r)!='Review' and r['cues']]
        if not ready:
            self.notice('No exportable cues. Check for timing warnings or existing Serato markers.');return
        path=QFileDialog.getExistingDirectory(self,f'Export {len(ready)} new MP3 copies to…',str(Path.home()/'Music'))
        if not path:return
        self.busyExport=True;self.exportButton.setEnabled(False)
        self.notice('Writing and verifying new MP3 copies…')
        self.task(lambda:model.export(ready,Path(path)),self.exported,self.exportFailed)
    def exported(self,res,kind='copies'):
        self.busyExport=False;self.exportButton.setEnabled(bool(self.rows) and not self.busyExport)
        self.notice(f'Saved {res[1]} {kind} in {res[0]}')
        self.openDir(res[0])
    def exportFailed(self,msg):
        self.busyExport=False;self.exportButton.setEnabled(bool(self.rows) and not self.busyExport)
        QMessageBox.warning(self,'Export stopped',msg+'\nAny completed copies remain in the output folder.')
    def populatePairs(self):
        pairs=model.matches(self.rows)
        content=QWidget();l=col(content,(0,0,7,0),10)
        self.pairCount.setText(f'{len(pairs)} matches')
        if not pairs:
            t=txt('No matching pairs yet. Add more tracks with similar tempos and supported keys.','muted');t.setWordWrap(True);l.addWidget(t)
        for n,pair in enumerate(pairs):
            a,b=[self.rows[pair[k]] for k in ('out_index','in_index')]
            d=pair['blend'];tile=frame('tile');v=col(tile,(15,14,15,14),10)
            top=row(gap=10)
            for j,r in enumerate([a,b]):
                cover=txt();cover.setPixmap(art(r,46));top.addWidget(cover)
                title=txt(r['title']);title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
                title.setStyleSheet('font-weight:600;font-size:15px');title.setToolTip(r['title'])
                at=pair['launch_ms' if j else 'start_ms']
                tag=pair['to_key' if j else 'from_key']
                top.addLayout(line(col(gap=1),title,txt(f'{tag}   ·   {model.stamp(at)}','muted')),1)
                if not j:line(top,txt('→','head'),8)
            name=a['title']+'  →  '+b['title']
            line(top,button('Preview',lambda p=pair,t=name:self.render(p,t),'primary' if n==0 else ''))
            flags=d['overlap_bars']
            desc='Check bar '+', '.join(map(str,flags)) if flags else ('No overlap detected' if d['risk']=='Low signal' else 'Overlap unknown')
            status=txt(desc,'muted');status.setStyleSheet('color:'+('#ffbf68' if flags else '#9bcdb8'))
            info=txt(f"{pair['bars']} bars   ·   {a['bpm']:.1f} BPM   ·   B {pair['tempo_change']:+.2f}%   ·   {d['energy']}   ·   {pair['scope']}",'muted')
            line(v,top,line(row(),info,None,status))
            l.addWidget(tile)
        l.addStretch();self.mixList.setWidget(content)
    def render(self,pair,name):
        self.mixToken+=1;token=self.mixToken
        self.player.stop();self.mixFile=None;self.mixPlay.setEnabled(False)
        self.mixName.setText('Rendering  •  '+name)
        rows=list(self.rows)
        def ready(result):
            if token!=self.mixToken:return
            self.mixFile,info=result
            self.mixName.setText(name+f"     /     Launch {info['launch']:.1f}s     Drop {info['drop']:.1f}s")
            self.player.setSource(QUrl.fromLocalFile(self.mixFile))
            self.mixPlay.setEnabled(True);self.player.play()
        def failed(msg):
            if token==self.mixToken:self.mixName.setText('Preview failed  •  '+msg)
        self.task(lambda:model.preview(rows,pair,self.clips.name),ready,failed)
    def closeEvent(self,e):
        if self.jobs or self.scanning:
            self.cancelQueue();self.notice('Finishing the current task. Close again when it finishes.');e.ignore();return
        self.player.stop();self.player.setSource(QUrl())
        try:self.clips.cleanup()
        except OSError:pass
        e.accept()

def run():
    app=QApplication(sys.argv);app.setApplicationName('Pulse Studio');app.setStyle('Fusion');app.setStyleSheet(STYLE)
    root=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
    location=root/'Session' if (root/'portable.flag').is_file() else Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))/'Session'
    location.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(filename=str(location/'studio.log'),level=logging.ERROR)
    def error(typ,val,tb):
        logging.error('Desktop error',exc_info=(typ,val,tb))
        QMessageBox.warning(None,'Pulse Studio',str(val))
    if '--self-test' not in sys.argv:sys.excepthook=error
    lock=QLockFile(str(location/'studio.lock'))
    if not lock.tryLock(100):
        QMessageBox.information(None,'Pulse','Pulse is already open.');return 1
    win=Studio(location)
    if '--self-test' in sys.argv:
        win.setAttribute(Qt.WA_DontShowOnScreen);win.resize(1360,850);win.show();app.processEvents()
        assert model.ffmpeg()
        assert win.player.isAvailable()
        if win.rows:
            win.selectPad(4);app.processEvents()
            assert win.wave.cache and win.wave.cache.width()>400
            win.tab(1);app.processEvents()
        win.close()
        (location/'self-test.txt').write_text('Passed '+str(len(win.rows)),encoding='utf8')
        return 0
    win.show()
    paths=[Path(a) for a in sys.argv[1:] if Path(a).exists()]
    if paths:win.enqueue(paths)
    return app.exec()

if __name__=='__main__':sys.exit(run())
