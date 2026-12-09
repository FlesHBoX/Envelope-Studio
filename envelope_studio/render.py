"""Shared drawing in physical points. Guides never enter the output renderer."""
from dataclasses import dataclass, asdict
from PySide6.QtCore import QByteArray, QRectF, QPointF, QSizeF, QMarginsF, Qt
from PySide6.QtGui import QPainter, QPen, QColor, QFont, QFontMetricsF, QImage, QPageSize, QPageLayout, QPdfWriter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtPrintSupport import QPrinter
from .artwork import validate_svg
from .art_effects import svg_with_effects, needs_raster, tone_lut
from collections import OrderedDict
import json, math

MAX_OUTPUT_PIXELS = 40_000_000

@dataclass
class Profile:
    rotation: int = 0
    dx: float = 0 # physical points, in output-page axes
    dy: float = 0
    raster: int = 0 # 0 = vector
    left: float = 18 # guide values in physical output axes
    top: float = 18
    right: float = 18
    bottom: float = 18
    loading_note: str = ""

def raster_dimensions(doc, dpi):
    if dpi not in (300, 600):
        raise ValueError('Raster output must use 300 or 600 DPI.')
    scale = dpi / 72
    width, height = round(doc.width * scale), round(doc.height * scale)
    if width * height > MAX_OUTPUT_PIXELS:
        raise ValueError('Raster output exceeds the memory limit. Use a smaller page or lower DPI.')
    return width, height

class Renderer:
    def __init__(self, doc):
        self.doc=doc; self.cache={}; self.effects_cache=OrderedDict(); self.effects_bytes=0
    def asset(self,key):
        if key not in self.cache:
            data=self.doc.assets[key]
            if key.endswith('.svg'):
                data=validate_svg(data)
                a=QSvgRenderer(QByteArray(data))
                if not a.isValid(): raise ValueError('Qt cannot render this SVG.')
            else:
                a=QImage.fromData(data)
                if a.isNull(): raise ValueError('Invalid bitmap.')
            self.cache[key]=a
        return self.cache[key]
    def dimensions(self,key):
        a=self.asset(key)
        s=a.defaultSize() if isinstance(a,QSvgRenderer) else a.size()
        return max(1,s.width()),max(1,s.height())
    def effective_asset(self,i):
        original=self.asset(i.asset); settings=i.appearance
        if not settings:return original
        key=(i.asset,json.dumps(settings,sort_keys=True),round(i.w,2) if needs_raster(settings) else 0,round(i.h,2) if needs_raster(settings) else 0)
        if key in self.effects_cache:
            self.effects_cache.move_to_end(key);return self.effects_cache[key][0]
        a=original
        if isinstance(original,QSvgRenderer) and any(k in settings for k in ('colors','fill','stroke','stroke_width','fill_opacity','stroke_opacity')):
            a=QSvgRenderer(QByteArray(svg_with_effects(self.doc.assets[i.asset],settings)))
            if not a.isValid():raise ValueError('Qt cannot render the edited SVG.')
        if needs_raster(settings):
            aw,ah=self.dimensions(i.asset); scale=min(i.w/aw,i.h/ah)*600/72
            # Bounded per-object rasterization; preserve the original aspect ratio.
            scale=min(scale,4096/max(aw,ah),math.sqrt(8_000_000/(aw*ah)))
            w,h=max(1,round(aw*scale)),max(1,round(ah*scale))
            image=QImage(w,h,QImage.Format.Format_RGBA8888)
            if image.isNull():raise ValueError('Cannot allocate artwork image.')
            image.fill(Qt.GlobalColor.transparent); painter=QPainter(image)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing);painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                if isinstance(a,QSvgRenderer):a.render(painter,QRectF(0,0,w,h))
                else:painter.drawImage(QRectF(0,0,w,h),a)
            finally:painter.end()
            raw=bytearray(image.constBits());lut=tone_lut(settings)
            if settings.get('mode') in ('gray','threshold'):
                gray=bytes((299*r+587*g+114*b+500)//1000 for r,g,b in zip(raw[0::4],raw[1::4],raw[2::4])).translate(lut)
                raw[0::4]=gray;raw[1::4]=gray;raw[2::4]=gray
            else:
                for c in range(3):raw[c::4]=bytes(raw[c::4]).translate(lut)
            image.bits()[:len(raw)]=raw;a=image
        cost=a.sizeInBytes() if isinstance(a,QImage) else len(self.doc.assets[i.asset])
        if cost<=64*1024*1024:
            while self.effects_cache and self.effects_bytes+cost>64*1024*1024:
                _,(_,old)=self.effects_cache.popitem(last=False);self.effects_bytes-=old
            self.effects_cache[key]=(a,cost);self.effects_bytes+=cost
        return a
    def draw_item(self,p,i):
        r=QRectF(0,0,i.w,i.h)
        p.save()
        try:
            if i.kind=='text':
                # Pixel size is in our logical point space, independent of device DPI.
                font=QFont(i.font); font.setPixelSize(max(1,round(i.font_size)))
                p.setFont(font); p.setPen(QColor('black'))
                fm=QFontMetricsF(font,p.device()); y=fm.ascent()
                p.setClipRect(r,Qt.ClipOperation.IntersectClip)
                for line in i.text.split('\n'):
                    p.drawText(QPointF(0,y),line); y+=fm.lineSpacing()
            else:
                a=self.effective_asset(i); aw,ah=self.dimensions(i.asset)
                p.setOpacity(p.opacity()*i.appearance.get('opacity',100)/100)
                scale=min(i.w/aw,i.h/ah); w,h=aw*scale,ah*scale
                target=QRectF((i.w-w)/2,(i.h-h)/2,w,h)
                if isinstance(a,QSvgRenderer): a.render(p,target)
                else: p.drawImage(target,a)
        finally: p.restore()
    def draw(self,p,profile=None,calibration=False):
        d=self.doc; profile=profile or Profile()
        p.save()
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.translate(profile.dx,profile.dy)
            if profile.rotation==180:
                p.translate(d.width,d.height); p.rotate(180)
            p.setClipRect(QRectF(0,0,d.width,d.height),Qt.ClipOperation.IntersectClip)
            if calibration: self.calibration(p); return
            for i in d.items:
                p.save()
                try:
                    p.translate(i.x+i.w/2,i.y+i.h/2); p.rotate(i.rotation)
                    p.scale(-1 if i.flip_x else 1,-1 if i.flip_y else 1)
                    p.translate(-i.w/2,-i.h/2); self.draw_item(p,i)
                finally: p.restore()
        finally: p.restore()
    def calibration(self,p):
        w,h=self.doc.width,self.doc.height
        p.setPen(QPen(QColor('black'),0.6)); f=QFont('Arial'); f.setPixelSize(10); p.setFont(f)
        for n,style in zip((9,18,27,36),(Qt.PenStyle.DotLine,Qt.PenStyle.DashLine,Qt.PenStyle.DashDotLine,Qt.PenStyle.SolidLine)):
            if w>2*n and h>2*n:
                p.setPen(QPen(QColor('black'),0.6,style)); p.drawRect(QRectF(n,n,w-2*n,h-2*n))
        p.setPen(QPen(QColor('black'),0.8))
        for x,y in [(72,72),(w-72,72),(72,h-72),(w-72,h-72)]:
            if 0<x<w and 0<y<h:
                p.drawLine(QPointF(x-8,y),QPointF(x+8,y)); p.drawLine(QPointF(x,y-8),QPointF(x,y+8))
        def center(y,text): p.drawText(QRectF(0,y,w,18),Qt.AlignmentFlag.AlignCenter,text)
        center(40,'TOP / FLAP EDGE  ^   ENVELOPE CALIBRATION')
        center(58,f'{w/72:.3f} x {h/72:.3f} in | print at actual size')
        center(77,'Borders: 1/8, 1/4, 3/8, 1/2 in; crosshairs: 1 in from edges')
        x=w/2-108; y=h/2
        p.drawLine(QPointF(x,y),QPointF(x+216,y))
        for n in range(13):
            xx=x+n*18; tick=7 if n%4==0 else 4
            p.drawLine(QPointF(xx,y-tick),QPointF(xx,y+tick))
        center(y+12,'3-inch horizontal ruler')
        p.drawLine(QPointF(w/2-135,y-36),QPointF(w/2-135,y+36))
        for yy in (y-36,y+36): p.drawLine(QPointF(w/2-140,yy),QPointF(w/2-130,yy))
        center(h-59,'BOTTOM EDGE — check rotation, offsets and clipping')
        # Edge combs begin at the actual page boundary, so the first visible
        # part of the baseline measures clipping directly. Tick spacing 1/16 in.
        # Keep them away from the center scale and the corner crosshairs.
        if w>=216 and h>=180:
            self.edge_comb(p,0,h/2,0)
            self.edge_comb(p,w,h/2,180)
            self.edge_comb(p,w*.25,0,90)
            self.edge_comb(p,w*.75,h,-90)
    @staticmethod
    def edge_comb(p,x,y,angle):
        p.save()
        try:
            p.translate(x,y);p.rotate(angle)
            p.setPen(QPen(QColor('black'),0.7));p.drawLine(QPointF(0,0),QPointF(54,0))
            font=QFont('Arial');font.setPixelSize(6);p.setFont(font)
            for n in range(1,13):
                xx=n*4.5; tick=6 if n%4==0 else (4 if n%2==0 else 2)
                p.drawLine(QPointF(xx,-tick),QPointF(xx,tick))
                if n%4==0:p.drawText(QPointF(xx-4,13),{4:'1/4',8:'1/2',12:'3/4'}[n])
        finally:p.restore()

def page_layout(doc):
    w,h=doc.width,doc.height
    size=QPageSize(QSizeF(min(w,h),max(w,h)),QPageSize.Unit.Point,'Envelope',QPageSize.SizeMatchPolicy.FuzzyMatch)
    return QPageLayout(size,QPageLayout.Orientation.Landscape if w>h else QPageLayout.Orientation.Portrait,QMarginsF(0,0,0,0),QPageLayout.Unit.Point)

def configure_printer(printer,doc):
    layout=page_layout(doc)
    # Separate size/orientation requests allow the driver to retain its own margins.
    printer.setPageSize(layout.pageSize()); printer.setPageOrientation(layout.orientation())

def verify_page(device,doc):
    r=device.pageLayout().fullRect(QPageLayout.Unit.Point)
    if abs(r.width()-doc.width)>2 or abs(r.height()-doc.height)>2:
        raise ValueError(f'Printer reports {r.width()/72:.3f} x {r.height()/72:.3f} in, not {doc.width/72:.3f} x {doc.height/72:.3f} in. Choose the correct envelope size/orientation; no scaling was applied.')

def output(device,doc,profile=None,calibration=False):
    profile=profile or Profile(); verify_page(device,doc)
    renderer=Renderer(doc)
    raster_size=raster_dimensions(doc,profile.raster) if profile.raster else None
    # Preflight assets before opening the print job.
    if not calibration:
        for i in doc.items:
            if i.kind=='art': renderer.effective_asset(i)
    if isinstance(device,QPrinter): device.setFullPage(True)
    image=None
    if raster_size:
        s=profile.raster/72
        image=QImage(*raster_size,QImage.Format.Format_RGB32)
        if image.isNull(): raise ValueError('Cannot allocate raster image.')
        image.fill(QColor('white')); rp=QPainter(image)
        try:
            rp.scale(s,s); renderer.draw(rp,profile,calibration)
        finally: rp.end()
    p=QPainter()
    if not p.begin(device): raise RuntimeError('Could not start output device.')
    try:
        p.scale(device.logicalDpiX()/72,device.logicalDpiY()/72)
        if image is not None: p.drawImage(QRectF(0,0,doc.width,doc.height),image)
        else: renderer.draw(p,profile,calibration)
    finally:
        if not p.end(): raise RuntimeError('Output device reported an error.')

def export_pdf(path,doc,profile=None,calibration=False):
    writer=QPdfWriter(str(path)); writer.setResolution(600)
    if not writer.setPageLayout(page_layout(doc)): raise ValueError('PDF page size rejected.')
    output(writer,doc,profile,calibration)


def batch_output(device,docs,profile=None):
    """One job, same-sized envelopes, in supplied order. Preflight all pages."""
    profile=profile or Profile()
    if not docs:raise ValueError('No envelopes selected.')
    for doc in docs:
        if abs(doc.width-docs[0].width)>0.01 or abs(doc.height-docs[0].height)>0.01:raise ValueError('Batch envelopes must all be the same size.')
        if profile.raster:raster_dimensions(doc,profile.raster)
        verify_page(device,doc);renderer=Renderer(doc)
        for item in doc.items:
            if item.kind=='art':renderer.effective_asset(item)
        del renderer
    if isinstance(device,QPrinter):
        device.setFullPage(True);device.setCopyCount(1);device.setDuplex(QPrinter.DuplexMode.DuplexNone);device.setPageOrder(QPrinter.PageOrder.FirstPageFirst)
    p=QPainter()
    if not p.begin(device):raise RuntimeError('Could not start output device.')
    try:
        for n,doc in enumerate(docs):
            renderer=Renderer(doc)
            if n and not device.newPage():raise RuntimeError(f'Could not start envelope {n+1}. Earlier pages may have been submitted.')
            p.save()
            try:
                p.scale(device.logicalDpiX()/72,device.logicalDpiY()/72)
                if profile.raster:
                    scale=profile.raster/72;image=QImage(*raster_dimensions(doc,profile.raster),QImage.Format.Format_RGB32)
                    if image.isNull():raise ValueError('Cannot allocate raster image.')
                    image.fill(QColor('white'));rp=QPainter(image)
                    try:rp.scale(scale,scale);renderer.draw(rp,profile)
                    finally:rp.end()
                    p.drawImage(QRectF(0,0,doc.width,doc.height),image)
                else:renderer.draw(p,profile)
            finally:p.restore()
            del renderer
    finally:
        if not p.end():raise RuntimeError('Output device reported an error.')

def batch_pdf(path,docs):
    if not docs:raise ValueError('No envelopes selected.')
    if any(abs(d.width-docs[0].width)>.01 or abs(d.height-docs[0].height)>.01 for d in docs):raise ValueError('Batch envelopes must all be the same size.')
    writer=QPdfWriter(str(path));writer.setResolution(600)
    if not writer.setPageLayout(page_layout(docs[0])):raise ValueError('PDF page size rejected.')
    batch_output(writer,docs)
