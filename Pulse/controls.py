import base64,math
from PySide6.QtCore import Qt, Signal, QPointF, QRectF, QSize, QRect
from PySide6.QtGui import (QPainter,QColor,QFont,QFontMetrics,QPen,QBrush,QPolygonF,QPixmap,QImage,
    QLinearGradient,QPainterPath,QIcon)
from PySide6.QtWidgets import QWidget,QPushButton,QStyledItemDelegate,QStyle
import numpy as np
import studio_model as model

LIME='#c1fa63'
WHITE='#f2f4f6'
GREY='#97a1ac'
PALETTE=['#ff5e60','#32dfad','#669eff','#ff984c','#ffda60','#af8bff','#ff79ba','#45d5ed']
def ink(c):
    c=QColor(c)
    if c.value()<155 or (c.lightness()<128 and c.green()<105):c=c.lighter(145)
    if c.blue()>180 and c.red()<50 and c.green()<130:c=QColor('#5896ff')
    if c.red()>180 and c.green()<50 and c.blue()<50:c=QColor('#ff5861')
    return c
def font(n,b=False,family='Segoe UI'):
    f=QFont(family)
    f.setPixelSize(n)
    f.setWeight(QFont.Weight.DemiBold if b else QFont.Weight.Normal)
    return f
def label(p,x,y,s,n=12,col=WHITE,b=False,w=None,family='Segoe UI'):
    f=font(n,b,family);p.setPen(QColor(col));p.setFont(f)
    if w is not None:s=QFontMetrics(f).elidedText(s,Qt.ElideRight,int(max(0,w)))
    p.drawText(QPointF(x,y),s)
def box(p,rect,fill,r=6,border=None):
    p.setPen(QPen(QColor(border),1) if border else Qt.NoPen)
    p.setBrush(QColor(fill));p.drawRoundedRect(rect,r,r)
def icon_pix(size=64):
    pix=QPixmap(size,size);pix.fill(Qt.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.Antialiasing)
    p.scale(size/64,size/64)
    box(p,QRectF(0,0,64,64),LIME,15)
    p.setPen(QPen(QColor('#11160e'),5.7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    p.drawPolyline(QPolygonF([QPointF(x,y) for x,y in [(10,34),(18,34),(25,15),(34,49),(41,25),(46,34),(54,34)]]))
    p.end();return pix

def art(r,n):
    im=QPixmap()
    if r.get('art'):im.loadFromData(base64.b64decode(r['art']))
    pm=QPixmap(n,n);pm.fill(Qt.transparent)
    p=QPainter(pm);p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
    path=QPainterPath();path.addRoundedRect(QRectF(0,0,n,n),n*.12,n*.12)
    p.setClipPath(path)
    if im.isNull():
        grad=QLinearGradient(0,0,n,n)
        grad.setColorAt(0,QColor('#385c64'));grad.setColorAt(1,QColor('#37264e'))
        p.fillRect(pm.rect(),grad)
        label(p,n*.28,n*.7,'\ue8d6',int(n*.47),WHITE,False,None,'Segoe MDL2 Assets')
    else:
        im=im.scaled(n,n,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation)
        p.drawPixmap((n-im.width())//2,(n-im.height())//2,im)
    p.end();return pm

class Tracks(QStyledItemDelegate):
    def sizeHint(self,*args):return QSize(240,65)
    def paint(self,p,opt,index):
        p.save();p.translate(opt.rect.topLeft());w=opt.rect.width()
        p.setRenderHint(QPainter.Antialiasing)
        r=index.data(Qt.UserRole)
        selected=bool(opt.state&QStyle.State_Selected)
        if selected or opt.state&QStyle.State_MouseOver:
            box(p,QRectF(1,2,w-3,61),'#252e24' if selected else '#20232a',8,'#3b5130' if selected else None)
        p.drawPixmap(11,12,index.data(Qt.DecorationRole))
        label(p,63,26,r['title'],14,LIME if selected else WHITE,True,w-118)
        label(p,63,46,r['artist'],12,GREY,False,w-112)
        if model.state(r)=='Review':
            label(p,w-31,38,'\ue7ba',14,'#ffbf68',False,None,'Segoe MDL2 Assets')
        else:
            label(p,w-45,27,('%g'%round(r.get('bpm',0),1)),12,WHITE,True)
            k=r.get('harmony',{})
            label(p,w-44,46,k['camelot'] if k.get('status')=='estimated' else '—',12,'#8bdabc',True)
        p.restore()

class Pad(QPushButton):
    def __init__(self,i):
        super().__init__();self.idx=i;self.cue=None;self.selected=False
        self.setCursor(Qt.PointingHandCursor);self.setMinimumSize(116,72)
        self.setAccessibleName(f'Pad {i} {model.ROLES[i-1]}')
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width(),self.height()
        c=ink('#'+self.cue['color']) if self.cue else QColor('#7a828e')
        bg=QColor('#191c21' if self.cue else '#15171c')
        if self.selected:bg=QColor.fromRgbF(*[.14*a+.86*b for a,b in zip(c.getRgbF()[:3],bg.getRgbF()[:3])])
        if self.underMouse():bg=bg.lighter(125)
        box(p,QRectF(1,1,w-2,h-2),bg,9,c if self.selected else '#30343c')
        if self.cue:box(p,QRectF(2,10,3,h-20),c,1.5)
        pill=QColor(c);pill.setAlpha(33)
        box(p,QRectF(15,13,23,22),pill,5)
        label(p,22,29,str(self.idx),13,c,True)
        label(p,46,29,self.cue['name'] if self.cue else model.ROLES[self.idx-1],13,c if self.cue else GREY,True,w-52)
        label(p,15,h-14,model.stamp(self.cue['ms']) if self.cue else 'Empty',14,WHITE if self.cue else '#878d96',False,w-47,'Cascadia Mono')
        label(p,w-27,h-15,'\ue768' if self.cue else '\ue710',11,c,False,None,'Segoe MDL2 Assets')
        p.end()

class Wave(QWidget):
    seek=Signal(int)
    dragCue=Signal(int,int)
    selectCue=Signal(int)
    zoomChange=Signal(int)
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(162);self.setMouseTracking(True)
        self.r=None;self.pos=0;self.zoom=1;self.lo=0;self.total=1;self.track=None
        self.drag=None;self.hover=None;self.cache=None;self.markers=[]
        self.setToolTip('Click or scrub to seek. Scroll to zoom. Drag a numbered flag to move its cue.')
    def load(self,r):
        self.r=r;self.total=max(1,round(r['duration']*1000));self.pos=0;self.lo=0;self.zoom=1
        self.track=np.frombuffer(base64.b64decode(r['wave']),np.uint8).reshape(-1,4)
        self.drag=None;self.markers=[];self.hover=None;self.invalidate()
    def invalidate(self):self.cache=None;self.update()
    def span(self):return self.total/self.zoom
    def location(self,ms):return (ms-self.lo)/self.span()*self.width()
    def when(self,x):
        return min(self.total-1,max(0,round(self.lo+self.span()*x/self.width())))
    def setTime(self,ms):
        self.pos=ms
        if ms<self.lo or ms>self.lo+self.span():
            self.center(ms)
        self.update()
    def center(self,ms):
        self.lo=max(0,min(self.total-self.span(),ms-self.span()*.4));self.invalidate()
    def magnify(self,k):
        self.zoom=min(64,max(1,k));self.center(self.pos);self.zoomChange.emit(self.zoom)
    def wheelEvent(self,e):
        self.magnify(self.zoom*2 if e.angleDelta().y()>0 else self.zoom//2)
    def mousePressEvent(self,e):
        if not self.r or e.button()!=Qt.LeftButton:return
        x,y=e.position().x(),e.position().y()
        for rect,i in reversed(self.markers):
            if rect.contains(e.position()) and model.state(self.r)!='Review':
                self.drag=(i,x,None);self.setCursor(Qt.ClosedHandCursor);return
        self.drag=('overview' if y>self.height()-36 else 'seek',x,None)
        self.scrub(x)
    def scrub(self,x):
        if self.drag[0]=='overview':
            ms=int(max(0,min(self.total-1,x*self.total/self.width())));self.center(ms)
        else:ms=self.when(x)
        self.seek.emit(ms)
    def mouseMoveEvent(self,e):
        x=e.position().x()
        if self.drag:
            i,old,_=self.drag
            if isinstance(i,int):
                if abs(x-old)>2:self.drag=(i,old,self.when(x));self.update()
            else:self.scrub(x)
        else:
            self.hover=x
            self.setCursor(Qt.OpenHandCursor if any(rect.contains(e.position()) for rect,i in self.markers) else Qt.CrossCursor)
            self.update()
    def leaveEvent(self,e):self.hover=None;self.update()
    def mouseReleaseEvent(self,e):
        if not self.drag:return
        i,old,ms=self.drag;self.drag=None
        if isinstance(i,int):
            if ms is None:self.selectCue.emit(i)
            else:self.dragCue.emit(i,ms)
        self.setCursor(Qt.CrossCursor);self.update()
    def columns(self,w,lo,hi):
        a=self.track
        ids=np.clip(np.linspace(lo,hi,w,endpoint=False)*len(a)/self.total,0,len(a)-1).astype(int)
        stop=min(len(a),max(ids[-1]+1,math.ceil(hi*len(a)/self.total)))
        sub=a[:stop].astype('f')
        return np.maximum.reduceat(sub[:,0],ids)/255,np.add.reduceat(sub[:,1:],ids,axis=0)
    def drawBase(self):
        w,h=self.width(),self.height()
        px=QPixmap(w,h);px.fill(QColor('#101216'));p=QPainter(px)
        end=self.lo+self.span()
        mid=int((h-22)/2)
        if self.r.get('bpm') and 'anchor_ms' in self.r:
            bar=240000/self.r['bpm']
            a=self.r['anchor_ms']+self.r['phrase_offset_beats']%4*bar/4
            step=bar/4 if bar*w/self.span()>44 else bar
            for ms in np.arange(a+math.floor((self.lo-a)/step)*step,end,step):
                x=int(self.location(ms));accent=abs((ms-a)/bar-round((ms-a)/bar))<.01
                p.setPen(QColor('#262b30' if accent else '#1a1f23'));p.drawLine(x,0,x,h-39)
        p.setPen(QColor('#41474e'));p.drawLine(0,mid,w,mid)
        dt=next((t for t in (50,100,200,500,1000,2000,5000,10000,15000,30000,60000,120000,300000) if w*t/self.span()>64),600000)
        for v in range(math.ceil(self.lo/dt)*dt,int(end),dt):
            x=self.location(v)
            label(p,x+4,h-44,model.stamp(v,dt<1000),10,GREY,False,None,'Cascadia Mono')
        level,tone=self.columns(w,self.lo,end)
        tones=tone/(tone.sum(1,keepdims=True)+.00001)
        # Distinguish percussion, low end and bright transients.
        colors=np.clip(tones@np.array([[187,255,72],[34,189,208],[175,100,255]])*1.15,0,255).astype(int)
        amp=max(14,(h-96)*.52)
        for j in range(w):
            color=QColor(*colors[j].tolist())
            a=int(amp*level[j])
            p.setPen(color);p.drawLine(j,mid-a,j,mid)
            p.setPen(color.darker(145));p.drawLine(j,mid+1,j,mid+int(a*.87)+1)
        p.fillRect(0,h-35,w,35,QColor('#191d22'))
        mini,_=self.columns(w,0,self.total)
        p.setPen(QColor('#63707c'))
        for j in range(w):
            a=int(mini[j]*13);p.drawLine(j,h-17-a,j,h-17+a)
        p.end();self.cache=px
    def resizeEvent(self,e):self.invalidate()
    def paintEvent(self,event):
        if not self.r:return
        if self.cache is None:self.drawBase()
        p=QPainter(self);p.drawPixmap(0,0,self.cache)
        w,h=self.width(),self.height()
        p.setRenderHint(QPainter.Antialiasing)
        if self.zoom>1:box(p,QRectF(self.lo*w/self.total,h-34,w/self.zoom,32),'#22c1fa63',3,LIME)
        self.markers=[];used=[-100,-100]
        for q in self.r.get('review_cues',self.r['cues']):
            i=q['pad'];ms=q['ms']
            if self.drag and self.drag[0]==i and self.drag[2]!=None:ms=self.drag[2]
            x=self.location(ms);c=ink('#'+q['color'])
            p.fillRect(int(ms*w/self.total),h-34,2,33,c)
            if x<0 or x>w:continue
            left=min(x,w-23)
            row=0 if left>used[0]+2 else 1
            top=5+row*22;left=min(w-23,max(used[row]+2,left))
            p.setPen(QPen(c,1.3));p.drawLine(QPointF(x,top+19),QPointF(x,h-58))
            flag=QRectF(left,top,22,19);box(p,flag,c,4)
            label(p,left+7,top+14,str(i),12,'#101216',True)
            self.markers.append((flag,i));used[row]=left+22
        x=max(1,min(w-1,self.location(self.pos)))
        p.fillRect(int(x),0,2,h-36,QColor(WHITE));p.fillRect(int(self.pos*w/self.total),h-35,2,35,QColor(WHITE))
        p.setPen(Qt.NoPen);p.setBrush(QColor(WHITE));p.drawPolygon(QPolygonF([QPointF(x-6,0),QPointF(x+6,0),QPointF(x,8)]))
        if self.hover!=None:
            x=int(self.hover)
            p.fillRect(x,28,1,h-65,QColor('#a0ffffff'))
            l=max(0,min(x+6,w-92));box(p,QRectF(l,h-82,89,21),'#e1e7ee',4)
            label(p,l+6,h-67,model.stamp(self.when(x)),12,'#12151b',False,None,'Cascadia Mono')
        p.end()
