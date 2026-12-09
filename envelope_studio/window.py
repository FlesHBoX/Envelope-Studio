from dataclasses import asdict
from pathlib import Path
import copy, json, uuid
from PySide6.QtCore import Qt, QRectF, QPointF, QSettings, QStandardPaths, QObject, Signal, Slot, QRunnable, QThreadPool, QUrl, QTimer, QByteArray, QSize, QMimeData
from PySide6.QtGui import QAction, QColor, QPen, QBrush, QTransform, QPainter, QDesktopServices, QPixmap, QIcon, QFont, QPageLayout, QUndoStack, QActionGroup, QKeySequence, QCursor, QPainterPath
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QGraphicsView,QGraphicsScene,QGraphicsItem,QGraphicsRectItem,QFileDialog,QMessageBox,QInputDialog,QDialog,QDialogButtonBox,QDoubleSpinBox,QSpinBox,QComboBox,QCheckBox,QLineEdit,QPlainTextEdit,QLabel,QPushButton,QListWidget,QListWidgetItem,QSplitter,QTabWidget,QAbstractItemView,QApplication,QFontComboBox,QListView,QSlider)
from PySide6.QtPrintSupport import QPrinter,QPrinterInfo,QPrintDialog
from .model import Document, Item, PT, MAX_ASSET
from .artwork import Library, IconifyProvider, SVGRepoProvider, PreviewCache, validate_svg
from .render import Renderer, Profile, configure_printer, output, export_pdf, verify_page
from .editing import snapshot, clipboard_encode, clipboard_decode, MIME, resized, rotation_delta, local_to_world, paste_position, resize_cursor_index
from .history import EditCommand
from .appearance import apply_theme
from .recent import recent_add, recent_read, existing_folder

class ArtItem(QGraphicsItem):
    def __init__(self, model, renderer, changed):
        super().__init__(); self.model=model; self.renderer=renderer; self.changed=changed
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.sync()
    def sync(self):
        i=self.model; self.prepareGeometryChange()
        self.setPos(i.x,i.y); self.setTransformOriginPoint(i.w/2,i.h/2)
        # Rotation and reflection share the object's center.
        self.setRotation(0)
        t=QTransform(); t.translate(i.w/2,i.h/2); t.rotate(i.rotation); t.scale(-1 if i.flip_x else 1,-1 if i.flip_y else 1); t.translate(-i.w/2,-i.h/2)
        self.setTransform(t)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable,not i.locked); self.update()
    def boundingRect(self): return QRectF(0,0,self.model.w,self.model.h)
    def paint(self,p,option,widget=None):
        self.renderer.draw_item(p,self.model)
        if self.isSelected():
            pen=QPen(QColor('#2979db'),1,Qt.PenStyle.DashLine); pen.setCosmetic(True); p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush); p.drawRect(self.boundingRect())
    def mouseReleaseEvent(self,event):
        super().mouseReleaseEvent(event)
        changed=False
        for g in self.scene().items():
            if isinstance(g,ArtItem):
                pos=g.pos(); i=g.model
                if (pos.x(),pos.y()) != (i.x,i.y):i.x,i.y=pos.x(),pos.y(); changed=True
        if changed:self.changed("Move objects")

class Canvas(QGraphicsView):
    corners=((-1,-1),(1,-1),(1,1),(-1,1))
    def __init__(self,scene,window):
        super().__init__(scene); self.window=window; self.gesture=None; self.setMouseTracking(True); self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform|QPainter.RenderHint.TextAntialiasing)
        self.setBackgroundBrush(QColor('#e0e4e9')); self.setMinimumSize(460,260)
        scene.selectionChanged.connect(self.viewport().update)
        self.rotation_cursor=self.make_rotation_cursor()
    @staticmethod
    def make_rotation_cursor():
        pix=QPixmap(32,32); pix.fill(Qt.GlobalColor.transparent)
        path=QPainterPath(); path.arcMoveTo(QRectF(6,6,20,20),40); path.arcTo(QRectF(6,6,20,20),40,285)
        path.moveTo(17.5,23.5); path.lineTo(24.2,21.7); path.lineTo(25,28.5)
        p=QPainter(pix); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for color,width in [('white',4.5),('black',2)]:
            pen=QPen(QColor(color),width); pen.setCapStyle(Qt.PenCapStyle.RoundCap); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin); p.setPen(pen); p.drawPath(path)
        p.end(); return QCursor(pix,16,16)
    def handle_cursor(self,g,k):
        if k=='rotate':return self.rotation_cursor
        i=g.model; a=self.mapFromScene(g.mapToScene(QPointF(i.w if k[0]>0 else 0,i.h if k[1]>0 else 0)))
        b=self.mapFromScene(g.mapToScene(QPointF(0 if k[0]>0 else i.w,0 if k[1]>0 else i.h)))
        shapes=(Qt.CursorShape.SizeHorCursor,Qt.CursorShape.SizeFDiagCursor,Qt.CursorShape.SizeVerCursor,Qt.CursorShape.SizeBDiagCursor)
        return QCursor(shapes[resize_cursor_index(a.x()-b.x(),a.y()-b.y())])
    def update_handle_cursor(self,pos):
        g,k=self.hit(pos)
        if g:self.viewport().setCursor(self.handle_cursor(g,k))
        else:self.viewport().unsetCursor()
    def fit(self): self.fitInView(self.scene().sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
    def resizeEvent(self,e): super().resizeEvent(e); self.fit()
    def handles(self):
        selected=[g for g in self.scene().selectedItems() if isinstance(g,ArtItem)]
        if len(selected)!=1 or selected[0].model.locked:return None,{},None
        g=selected[0]; i=g.model
        pts={c:self.mapFromScene(g.mapToScene(QPointF(i.w if c[0]>0 else 0,i.h if c[1]>0 else 0))) for c in self.corners}
        top=self.mapFromScene(g.mapToScene(QPointF(i.w/2,0))); center=self.mapFromScene(g.mapToScene(QPointF(i.w/2,i.h/2)))
        delta=QPointF(top.x()-center.x(),top.y()-center.y()); length=max(1,(delta.x()**2+delta.y()**2)**.5); rot=QPointF(top.x(),top.y())+delta*(24/length)
        return g,{**pts,'rotate':rot},top
    def drawForeground(self,p,rect):
        g,pts,top=self.handles()
        if not g:return
        # Draw in viewport coordinates so handles remain usable at any zoom.
        p.save(); p.resetTransform(); p.setPen(QPen(QColor('#2979db'),1.5)); p.setBrush(QColor('white'))
        p.drawLine(QPointF(top.x(),top.y()),pts['rotate'])
        for k,pt in pts.items():
            box=QRectF(pt.x()-4.5,pt.y()-4.5,9,9)
            if k=='rotate':p.drawEllipse(box)
            else:p.drawRect(box)
        p.restore()
    def hit(self,pos):
        g,pts,_=self.handles()
        for k,pt in pts.items():
            if (pos.x()-pt.x())**2+(pos.y()-pt.y())**2<=81:return g,k
        return None,None
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            g,k=self.hit(e.position())
            if g:
                self.setFocus(); self.viewport().setCursor(self.handle_cursor(g,k)); self.gesture=(g,k,copy.deepcopy(g.model),self.mapToScene(e.position().toPoint())); e.accept();return
        super().mousePressEvent(e)
    def mouseMoveEvent(self,e):
        if self.gesture:
            g,k,old,start=self.gesture; pos=self.mapToScene(e.position().toPoint()); i=g.model
            if k=='rotate':
                delta=rotation_delta((old.x+old.w/2,old.y+old.h/2),(start.x(),start.y()),(pos.x(),pos.y()))
                angle=(old.rotation+delta+180)%360-180
                if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:angle=round(angle/15)*15
                i.rotation=angle
            else:
                keep=self.window.keep.isChecked() if old.kind=='art' else False
                if e.modifiers() & Qt.KeyboardModifier.ShiftModifier:keep=True
                corner=local_to_world(old,old.w if k[0]>0 else 0,old.h if k[1]>0 else 0)
                i.x,i.y,i.w,i.h=resized(old,k,(pos.x()+corner[0]-start.x(),pos.y()+corner[1]-start.y()),keep)
            g.sync(); self.viewport().update(); e.accept();return
        # Qt's scene hover processing can reset the viewport cursor. Apply the
        # handle cursor after the base handler, not before it.
        super().mouseMoveEvent(e)
        if not e.buttons():self.update_handle_cursor(e.position())
    def mouseReleaseEvent(self,e):
        if self.gesture and e.button()==Qt.MouseButton.LeftButton:
            _,k,_,_=self.gesture; self.gesture=None; self.window.changed('Rotate object' if k=='rotate' else 'Resize object'); self.viewport().update(); self.update_handle_cursor(e.position()); e.accept();return
        super().mouseReleaseEvent(e)
    def keyPressEvent(self,e):
        if e.key()==Qt.Key.Key_Escape and self.gesture:
            g,_,old,_=self.gesture; self.gesture=None
            for attr in ('x','y','w','h','rotation'):setattr(g.model,attr,getattr(old,attr))
            g.sync();self.viewport().update();self.viewport().unsetCursor();e.accept();return
        directions={Qt.Key.Key_Left:(-1,0),Qt.Key.Key_Right:(1,0),Qt.Key.Key_Up:(0,-1),Qt.Key.Key_Down:(0,1)}
        if e.key() in directions and not self.gesture:
            x,y=directions[e.key()]; step=7.2 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else .72
            if self.window.nudge(x*step,y*step):e.accept();return
        super().keyPressEvent(e)

class JobSignals(QObject):
    success=Signal(object); failure=Signal(str)
class Job(QRunnable):
    def __init__(self,fn): super().__init__(); self.fn=fn; self.signals=JobSignals()
    def run(self):
        try: self.signals.success.emit(self.fn())
        except Exception as e: self.signals.failure.emit(str(e))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.resize(1280,680)
        self.settings=QSettings(); self.doc=Document.blank(); self.path=None; self.dirty=False; self.loading=False
        root=Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
        self.library=Library(root/'artwork'); self.providers={p.name:p for p in (SVGRepoProvider(),IconifyProvider())}; self.jobs=set(); self.guide_items=[]; self.cache=PreviewCache()
        self.thumb_cache=PreviewCache(32*1024*1024); self.thumb_queue=[]; self.thumb_job=None; self.thumb_key=None; self.thumb_failures=set(); self.thumb_timer=QTimer(self); self.thumb_timer.setSingleShot(True); self.thumb_timer.timeout.connect(self.next_thumbnail)
        self.thumb_pool=QThreadPool(self); self.thumb_pool.setMaxThreadCount(1)
        self.undo=QUndoStack(self); self.undo.setUndoLimit(100); self.baseline=snapshot(self.doc); self.baseline_selection=None
        self.undo.cleanChanged.connect(self.history_clean_changed)
        self.profile=self.read_profile(); self.scene=QGraphicsScene(self); self.canvas=Canvas(self.scene,self)
        self.scene.selectionChanged.connect(self.refresh_properties)
        self.build_ui(); self.build_menu(); self.rebuild(); self.reset_history(); self.refresh_library(); self.update_title()
        self.apply_appearance(); self.update_download_button(); QApplication.instance().styleHints().colorSchemeChanged.connect(self.system_appearance_changed)
        self.restore_window_layout()
        self.statusBar().showMessage('Ready — select an object to edit; drag to move. Dimensions are in inches.')
    def button(self,text,fn,layout):
        b=QPushButton(text); b.clicked.connect(lambda checked=False:fn()); layout.addWidget(b); return b
    def build_ui(self):
        split=self.splitter=QSplitter(); self.setCentralWidget(split)
        left=QWidget(); ll=QVBoxLayout(left); ll.addWidget(QLabel('ARTWORK LIBRARY'))
        self.tabs=QTabWidget(); ll.addWidget(self.tabs)
        local=QWidget(); l=QVBoxLayout(local); self.local_filter=QLineEdit(); self.local_filter.setPlaceholderText('Filter local artwork'); l.addWidget(self.local_filter); self.local_filter.textChanged.connect(self.refresh_library)
        self.local_list=QListWidget(); self.configure_grid(self.local_list); l.addWidget(self.local_list); self.local_list.itemDoubleClicked.connect(lambda _:self.add_local())
        self.button('Add selected to envelope',self.add_local,l); self.button('Import SVG / PNG / JPEG',self.import_art,l); self.button('Open library folder',lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.library.path))),l)
        self.tabs.addTab(local,'Local')
        online=QWidget(); o=QVBoxLayout(online); self.query=QLineEdit(); self.query.setPlaceholderText('Try snake, cat, flower...'); o.addWidget(self.query)
        self.source=QComboBox(); self.source.addItems(list(self.providers)); o.addWidget(self.source)
        self.style=QComboBox();
        for label,value in [('All styles','all'),('Monocolor','monocolor'),('Outlined','outlined'),('Filled','filled'),('Multicolor','multicolor'),('Duotone','duotone'),('Rounded','rounded'),('Sharp','sharp'),('Icon','icon'),('Glyph','glyph')]:self.style.addItem(label,value)
        o.addWidget(self.style); self.source.currentTextChanged.connect(lambda name:self.style.setEnabled(name=='SVG Repo'))
        self.search_btn=self.button('Search',self.search_online,o); self.button('Browse SVG Repo in browser',self.browse_repo,o); self.query.returnPressed.connect(self.search_online)
        self.results=QListWidget(); self.configure_grid(self.results); o.addWidget(self.results); self.results.currentItemChanged.connect(self.show_license)
        self.license=QLabel('Select a result to preview. Licenses vary.'); self.license.setWordWrap(True); self.license.setOpenExternalLinks(True); o.addWidget(self.license)
        self.preview=QLabel('Preview'); self.preview.setTextFormat(Qt.TextFormat.PlainText); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); self.preview.setFixedHeight(130); o.addWidget(self.preview)
        self.preview_btn=self.button('Retry preview',self.retry_thumbnail,o); self.download_btn=self.button('Download & add',lambda:self.fetch_online(True),o); self.results.itemDoubleClicked.connect(lambda _:self.fetch_online(True))
        self.tabs.addTab(online,'Online'); size_row=QHBoxLayout(); ll.addLayout(size_row); size_row.addWidget(QLabel('Thumbnail size')); self.thumb_size=QSlider(Qt.Orientation.Horizontal); self.thumb_size.setRange(64,144); self.thumb_size.setValue(int(self.settings.value('thumbnail_size',88))); size_row.addWidget(self.thumb_size); self.thumb_size.valueChanged.connect(self.resize_thumbnails); self.resize_thumbnails(self.thumb_size.value()); split.addWidget(left)
        middle=QWidget(); m=QVBoxLayout(middle); top=QHBoxLayout(); m.addLayout(top)
        self.page_label=QLabel(); top.addWidget(self.page_label); top.addStretch()
        self.guides=QCheckBox('Show guides'); self.guides.setChecked(True); self.guides.toggled.connect(self.draw_guides); top.addWidget(self.guides)
        self.button('Fit',self.canvas.fit,top); m.addWidget(self.canvas,1)
        hint=QLabel('Blue: postage / postal clear zone   •   Red: printer margin guides\nGuides are never printed. Drag objects or enter exact positions.'); hint.setWordWrap(True); m.addWidget(hint)
        split.addWidget(middle)
        right=QWidget(); r=QVBoxLayout(right); r.addWidget(QLabel('OBJECTS (topmost first)'))
        self.layers=QListWidget(); self.layers.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); r.addWidget(self.layers,1); self.layers.currentItemChanged.connect(self.layer_selected)
        buttons=QHBoxLayout(); r.addLayout(buttons); self.button('Text',self.add_text,buttons); self.button('Duplicate',self.duplicate,buttons); self.button('Delete',self.delete,buttons)
        z=QHBoxLayout(); r.addLayout(z); self.button('Bring forward',lambda:self.move_layer(1),z); self.button('Send back',lambda:self.move_layer(-1),z)
        self.props=QWidget(); f=QFormLayout(self.props); r.addWidget(self.props)
        self.name=QLineEdit(); f.addRow('Name',self.name)
        self.fields={}
        for key,label,lo,hi in [('x','X (in)',-20,20),('y','Y (in)',-20,20),('w','Width (in)',0.03,20),('h','Height (in)',0.03,20),('rotation','Rotation (°)',-360,360),('font_size','Font (pt)',1,144)]:
            s=QDoubleSpinBox(); s.setDecimals(3 if key in ('x','y','w','h') else 1); s.setRange(lo,hi); s.setSingleStep(0.05 if key in ('x','y','w','h') else 1); s.setKeyboardTracking(False); f.addRow(label,s); self.fields[key]=s; s.valueChanged.connect(self.apply_properties)
        self.font=QFontComboBox(); f.addRow('Font family',self.font); self.text=QPlainTextEdit(); self.text.setMaximumHeight(100); f.addRow('Text',self.text)
        self.lock=QCheckBox('Lock movement'); self.fx=QCheckBox('Flip horizontally'); self.fy=QCheckBox('Flip vertically'); self.keep=QCheckBox('Keep aspect ratio'); self.keep.setChecked(True)
        for x in (self.lock,self.fx,self.fy,self.keep): f.addRow(x)
        self.name.editingFinished.connect(self.apply_properties); self.font.currentFontChanged.connect(self.apply_properties); self.text.textChanged.connect(self.apply_properties)
        for x in (self.lock,self.fx,self.fy): x.toggled.connect(self.apply_properties)
        split.addWidget(right); split.setSizes([320,660,300]); split.setStretchFactor(1,1)
    def action(self,menu,name,fn,shortcut=None):
        a=QAction(name,self); a.triggered.connect(lambda checked=False:fn()); menu.addAction(a)
        if shortcut:a.setShortcut(shortcut)
        return a
    def build_menu(self):
        file=self.menuBar().addMenu('&File'); self.action(file,'New',self.new,'Ctrl+N'); self.action(file,'Open…',self.open_dialog,'Ctrl+O'); self.recent_menu=file.addMenu('Recent files'); self.refresh_recent(); self.action(file,'Save',self.save,'Ctrl+S'); self.action(file,'Save as…',lambda:self.save(True),'Ctrl+Shift+S'); file.addSeparator(); self.action(file,'Print…',lambda:self.print_document(False),'Ctrl+P'); self.action(file,'Export PDF…',lambda:self.pdf(False)); self.action(file,'Print calibration…',lambda:self.print_document(True)); self.action(file,'Export calibration PDF…',lambda:self.pdf(True)); file.addSeparator(); self.action(file,'Exit',self.close)
        edit=self.menuBar().addMenu('&Edit'); edit.addAction(self.undo.createUndoAction(self,'Undo')); edit.addAction(self.undo.createRedoAction(self,'Redo')); edit.addSeparator()
        self.action(edit,'Copy object',self.copy_object); self.action(edit,'Cut object',self.cut_object); self.action(edit,'Paste object',self.paste_object); self.action(edit,'Paste in place',lambda:self.paste_object(True)); self.action(edit,'Duplicate object',self.duplicate); self.action(edit,'Delete object',self.delete); edit.addSeparator(); self.action(edit,'Keyboard shortcuts…',self.shortcut_help)
        # Scope document shortcuts to canvas/layers; text and numeric widgets retain native editing.
        for widget in (self.canvas,self.layers):
            for keys,fn in [('Delete',self.delete),('Ctrl+D',self.duplicate),('Ctrl+C',self.copy_object),('Ctrl+X',self.cut_object),('Ctrl+V',lambda:self.paste_object()),('Ctrl+Shift+V',lambda:self.paste_object(True)),('Ctrl+Z',self.undo.undo),('Ctrl+Y',self.undo.redo),('Ctrl+Shift+Z',self.undo.redo)]:
                a=QAction(widget); a.setShortcut(keys); a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); a.triggered.connect(fn); widget.addAction(a)
        modes=file.addMenu('Print with rendering mode');
        for label,dpi in [('Vector',0),('Raster — 300 DPI',300),('Raster — 600 DPI',600)]:self.action(modes,label,lambda dpi=dpi:self.print_document(False,dpi))
        help_menu=self.menuBar().addMenu('&Help'); self.action(help_menu,'About',lambda:QMessageBox.about(self,'About Envelope Studio','Envelope Studio 0.4.1<br>Icons from <a href="https://www.svgrepo.com">SVG Repo</a>.<br>Individual artwork licenses apply.'))
        settings=self.menuBar().addMenu('&Settings'); self.action(settings,'Printer profile…',self.edit_profile); self.action(settings,'Envelope size…',self.edit_size)
        appearance=settings.addMenu('Appearance'); self.appearance_group=QActionGroup(self); self.appearance_group.setExclusive(True)
        for label,mode in [('Follow system','system'),('Light','light'),('Dark','dark')]:
            a=QAction(label,self); a.setCheckable(True); a.setChecked(mode==self.settings.value('appearance','system')); a.triggered.connect(lambda checked=False,mode=mode:self.set_appearance(mode)); self.appearance_group.addAction(a); appearance.addAction(a)
    def shortcut_help(self):
        QMessageBox.information(self,'Keyboard shortcuts','Canvas or object list: Ctrl+C copy, Ctrl+X cut, Ctrl+V paste, Ctrl+Shift+V paste in place, Ctrl+D duplicate, Delete remove, Ctrl+Z undo, Ctrl+Y or Ctrl+Shift+Z redo.\n\nCanvas: arrow keys move 0.01 in; Shift+arrow moves 0.1 in. Shift while rotating snaps to 15°. Shift while resizing preserves box proportions. Escape cancels a handle drag.\n\nText fields retain their normal editing keys.')
    def read_profile(self,name=None):
        name=name or self.settings.value('printer_name','')
        try:return Profile(**json.loads(self.settings.value('profiles/'+str(name),'{}')))
        except (ValueError,TypeError):return Profile()
    def update_title(self): self.setWindowTitle(f'{Path(self.path).name if self.path else "Untitled"}{" *" if self.dirty else ""} — Envelope Studio')
    def selected_id(self):
        g=self.selected(); return g.model.id if g else None
    def history_clean_changed(self,clean):
        self.dirty=not clean; self.update_title()
    def reset_history(self):
        self.undo.clear(); self.baseline=snapshot(self.doc); self.baseline_selection=self.selected_id(); self.undo.setClean(); self.history_clean_changed(True)
    def record_edit(self,label,merge_key=None):
        if self.doc==self.baseline:return
        after=snapshot(self.doc); selected=self.selected_id()
        self.undo.push(EditCommand(self,self.baseline,after,self.baseline_selection,selected,label,merge_key))
        self.baseline=after; self.baseline_selection=selected; self.history_clean_changed(self.undo.isClean())
    def changed(self,label='Edit document'):
        self.record_edit(label); self.refresh_properties(); self.canvas.viewport().update()
    def restore_edit(self,doc,selection):
        self.doc=snapshot(doc); self.baseline=snapshot(doc); self.baseline_selection=selection; self.rebuild(selection)
    def set_appearance(self,mode):
        self.settings.setValue('appearance',mode); self.apply_appearance()
    def system_appearance_changed(self,*_):
        if self.settings.value('appearance','system')=='system':QTimer.singleShot(0,self.apply_appearance)
    def apply_appearance(self):
        dark=apply_theme(self.settings.value('appearance','system')); self.canvas.setBackgroundBrush(QColor('#42464e' if dark else '#e0e4e9'))
    def copy_object(self):
        g=self.selected()
        if not g:return
        mime=QMimeData(); mime.setData(MIME,QByteArray(clipboard_encode(self.doc,g.model)))
        if g.model.kind=='text':mime.setText(g.model.text)
        QApplication.clipboard().setMimeData(mime)
    def cut_object(self):
        g=self.selected()
        if g and not g.model.locked:self.copy_object();self.delete('Cut object')
    def paste_object(self,in_place=False):
        mime=QApplication.clipboard().mimeData()
        if not mime:return
        try:
            if mime.hasFormat(MIME):
                staged=snapshot(self.doc); i=clipboard_decode(bytes(mime.data(MIME)),staged)
                if i.kind=='art':Renderer(staged).asset(i.asset); self.doc.assets[i.asset]=staged.assets[i.asset]; self.doc.metadata[i.asset]=staged.metadata.get(i.asset,{})
            elif mime.hasText():i=Item(text=mime.text(),name='Pasted text',x=36,y=90)
            else:return
            if not in_place:i.x,i.y=paste_position(i,self.doc.items,self.doc.width,self.doc.height)
            self.doc.items.append(i); self.rebuild(i.id); self.changed('Paste object'); self.statusBar().showMessage(f'Pasted {i.name} — selected',4000)
        except Exception as e:self.error(e)
    def nudge(self,dx,dy):
        items=[g for g in self.scene.selectedItems() if isinstance(g,ArtItem) and not g.model.locked]
        if not items:return False
        for g in items:g.model.x+=dx; g.model.y+=dy; g.sync()
        self.record_edit('Nudge objects',('nudge',tuple(sorted(g.model.id for g in items)))); self.refresh_properties(); self.canvas.viewport().update();return True
    def configure_grid(self,widget):
        widget.setViewMode(QListView.ViewMode.IconMode); widget.setMovement(QListView.Movement.Static); widget.setResizeMode(QListView.ResizeMode.Adjust); widget.setWrapping(True); widget.setWordWrap(True); widget.setUniformItemSizes(False); widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    def resize_thumbnails(self,size):
        self.settings.setValue('thumbnail_size',size)
        for widget in (self.local_list,self.results):
            widget.setIconSize(QSize(size,size)); widget.setGridSize(QSize(size+24,size+48))
            for n in range(widget.count()):self.size_tile(widget,widget.item(n))
            widget.doItemsLayout(); widget.viewport().update()
    @staticmethod
    def size_tile(widget,row):
        size=widget.iconSize().width(); row.setSizeHint(QSize(size+16,size+40))
    @staticmethod
    def placeholder_icon():
        pix=QPixmap(160,160); pix.fill(QColor('white')); p=QPainter(pix)
        p.setPen(QColor('#888')); p.drawText(pix.rect(),Qt.AlignmentFlag.AlignCenter,'…'); p.end(); return QIcon(pix)
    def add_tile(self,widget,row):
        if row.icon().isNull():row.setIcon(self.placeholder_icon())
        self.size_tile(widget,row); widget.addItem(row)

    def rebuild(self,select=None):
        self.loading=True; self.scene.clear(); self.guide_items=[]; self.graphics={}; self.renderer=Renderer(self.doc)
        w,h=self.doc.width,self.doc.height; self.scene.setSceneRect(-20,-20,w+40,h+40)
        page=self.scene.addRect(QRectF(0,0,w,h),QPen(QColor('#9da5af')),QBrush(QColor('white'))); page.setZValue(-10000)
        for z,i in enumerate(self.doc.items):
            g=ArtItem(i,self.renderer,self.changed); g.setZValue(z); self.scene.addItem(g); self.graphics[i.id]=g
        self.layers.clear()
        for i in reversed(self.doc.items):
            row=QListWidgetItem(('🔒 ' if i.locked else '')+i.name); row.setData(Qt.ItemDataRole.UserRole,i.id); self.layers.addItem(row)
        self.page_label.setText(f'{w/72:.3f} × {h/72:.3f} in')
        if select in self.graphics:self.graphics[select].setSelected(True)
        self.loading=False; self.draw_guides(); self.refresh_properties(); self.canvas.fit(); self.canvas.viewport().update()
    def draw_guides(self,*_):
        for g in self.guide_items:self.scene.removeItem(g)
        self.guide_items=[]
        if not self.guides.isChecked():return
        w,h=self.doc.width,self.doc.height; p=self.profile
        l,t,r,b=p.left,p.top,p.right,p.bottom
        if p.rotation==180:l,t,r,b=r,b,l,t
        # Translate hardware boundary back to design coordinates, taking output correction into account.
        sign=-1 if p.rotation==180 else 1
        zones=[(QRectF(l-sign*p.dx,t-sign*p.dy,max(0,w-l-r),max(0,h-t-b)),'#c75c5c',False),
               (QRectF(max(0,w-90),0,min(w,90),60),'#5b8eae',True),
               (QRectF(max(0,w-342),max(0,h-45),min(342,w),min(45,h)),'#5b8eae',True)]
        for rect,color,shade in zones:
            pen=QPen(QColor(color),0.7,Qt.PenStyle.DashLine); c=QColor(color); c.setAlpha(30)
            g=self.scene.addRect(rect,pen,QBrush(c) if shade else QBrush(Qt.BrushStyle.NoBrush)); g.setZValue(10000); g.setAcceptedMouseButtons(Qt.MouseButton.NoButton); self.guide_items.append(g)
    def selected(self):
        return next((g for g in self.scene.selectedItems() if isinstance(g,ArtItem)),None)
    def layer_selected(self,row,*_):
        if self.loading or not row:return
        g=self.graphics.get(row.data(Qt.ItemDataRole.UserRole))
        if g:self.scene.clearSelection(); g.setSelected(True)
    def refresh_properties(self,*_):
        if self.loading:return
        self.loading=True; g=self.selected();
        if self.doc==self.baseline:self.baseline_selection=g.model.id if g else None;
        self.props.setEnabled(bool(g))
        if g:
            i=g.model; self.name.setText(i.name)
            for k,s in self.fields.items():s.setValue(getattr(i,k)/72 if k in ('x','y','w','h') else getattr(i,k))
            self.font.setCurrentFont(QFont(i.font)); self.text.setPlainText(i.text); self.lock.setChecked(i.locked); self.fx.setChecked(i.flip_x); self.fy.setChecked(i.flip_y)
            self.font.setEnabled(i.kind=='text'); self.text.setEnabled(i.kind=='text'); self.fields['font_size'].setEnabled(i.kind=='text')
            for n in range(self.layers.count()):
                row=self.layers.item(n)
                if row.data(Qt.ItemDataRole.UserRole)==i.id:
                    row.setText(('🔒 ' if i.locked else '')+i.name); self.layers.setCurrentItem(row); break
        else:self.layers.setCurrentRow(-1)
        self.loading=False
    def apply_properties(self,*_):
        if self.loading:return
        g=self.selected()
        if not g:return
        i=g.model; self.loading=True
        oldw,oldh=i.w,i.h
        for k,s in self.fields.items():
            if self.sender() is s:setattr(i,k,s.value()*72 if k in ('x','y','w','h') else s.value())
        if i.kind=='art' and self.keep.isChecked():
            if self.sender() is self.fields['w']:i.h=i.w*oldh/oldw; self.fields['h'].setValue(i.h/72)
            if self.sender() is self.fields['h']:i.w=i.h*oldw/oldh; self.fields['w'].setValue(i.w/72)
        i.name=self.name.text() or 'Object';
        if self.sender() is self.font:i.font=self.font.currentFont().family()
        i.text=self.text.toPlainText(); i.locked=self.lock.isChecked(); i.flip_x=self.fx.isChecked(); i.flip_y=self.fy.isChecked(); g.sync()
        row=self.layers.currentItem()
        if row:row.setText(('🔒 ' if i.locked else '')+i.name)
        self.loading=False; self.record_edit("Edit text" if self.sender() is self.text else "Edit properties",("text",i.id) if self.sender() is self.text else None); self.canvas.viewport().update()
    def add_text(self):
        i=Item(text='New text',x=36,y=90); self.doc.items.append(i); self.rebuild(i.id); self.changed("Add text")
    def duplicate(self):
        g=self.selected()
        if g:
            i=copy.deepcopy(g.model); i.id=uuid.uuid4().hex; i.name+=' copy'; i.x+=12;i.y+=12;i.locked=False; self.doc.items.append(i); self.rebuild(i.id); self.changed("Duplicate object")
    def delete(self,label="Delete object"):
        if not isinstance(label,str):label="Delete object"
        g=self.selected()
        if g and not g.model.locked:self.doc.items.remove(g.model); self.rebuild(); self.changed(label)
    def move_layer(self,direction):
        g=self.selected()
        if g:
            n=self.doc.items.index(g.model); m=n+direction
            if 0<=m<len(self.doc.items):self.doc.items[n],self.doc.items[m]=self.doc.items[m],self.doc.items[n]; self.rebuild(g.model.id); self.changed("Reorder object")
    def refresh_library(self,*_):
        self.local_list.clear(); q=self.local_filter.text().lower()
        for path,meta in self.library.entries():
            name=meta.get('name',path.stem)
            if q and q not in (name+' '+meta.get('collection','')).lower():continue
            row=QListWidgetItem(name); row.setData(Qt.ItemDataRole.UserRole,(str(path),meta)); row.setToolTip(str(meta.get('license',{}).get('title','User imported')))
            try:row.setIcon(QIcon(self.preview_pixmap(path.read_bytes())))
            except (ValueError,OSError):pass
            self.add_tile(self.local_list,row)
    def add_asset(self,path,meta):
        path=Path(path); data=path.read_bytes(); staged=snapshot(self.doc); key=staged.add_asset(data,path.suffix,meta); aw,ah=Renderer(staged).dimensions(key)
        self.doc.assets[key]=staged.assets[key]; self.doc.metadata[key]=staged.metadata.get(key,{})
        scale=90/max(aw,ah); i=Item(kind='art',name=meta.get('name',path.stem),x=45,y=100,w=aw*scale,h=ah*scale,asset=key); self.doc.items.append(i); self.rebuild(i.id); self.changed("Add artwork")
    def add_local(self):
        row=self.local_list.currentItem()
        if row:
            try:self.add_asset(*row.data(Qt.ItemDataRole.UserRole))
            except Exception as e:self.error(e)
    def import_art(self):
        path,_=QFileDialog.getOpenFileName(self,'Import artwork','','Artwork (*.svg *.png *.jpg *.jpeg)')
        if path:
            try:
                p=Path(path)
                if p.stat().st_size>MAX_ASSET:raise ValueError('Artwork too large.')
                meta={'name':p.stem,'provider':'Local import'}; data=p.read_bytes();
                if p.suffix.lower()=='.svg':data=validate_svg(data)
                saved=self.library.store(data,p.suffix,meta); self.refresh_library(); self.add_asset(saved,meta)
            except Exception as e:self.error(e)
    def start_job(self,fn,success,failure=None):
        for b in (self.search_btn,self.preview_btn,self.download_btn,self.source,self.style):b.setEnabled(False)
        job=Job(fn); self.jobs.add(job); self.job_callback=success; self.job_failure=failure
        job.signals.success.connect(self.job_ok,Qt.ConnectionType.QueuedConnection)
        job.signals.failure.connect(self.job_fail,Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(job)
    def finish_job(self):
        self.jobs.clear()
        for b in (self.search_btn,self.preview_btn,self.download_btn,self.source):b.setEnabled(True)
        self.style.setEnabled(self.source.currentText()=='SVG Repo'); self.update_download_button()
    def resume_preview(self):
        self.thumb_timer.start(100)
    @Slot(object)
    def job_ok(self,value):
        callback=self.job_callback; self.finish_job()
        try:callback(value)
        except Exception as e:self.error(e)
        finally:self.resume_preview()
    @Slot(str)
    def job_fail(self,msg):
        failure=self.job_failure; self.finish_job()
        if failure:failure(msg)
        else:self.error(msg)
        self.resume_preview()
    def browse_repo(self):
        from urllib.parse import quote
        q='-'.join(self.query.text().strip().lower().replace('/',' ').split()); style=self.style.currentData()
        url='https://www.svgrepo.com/vectors/'
        if q:url+=quote(q,safe='')+'/'+(style+'/' if style!='all' else '')
        QDesktopServices.openUrl(QUrl(url))
    def search_online(self):
        q=self.query.text().strip()
        if not q or self.jobs:return
        self.thumb_queue.clear(); self.thumb_timer.stop(); self.thumb_failures.clear()
        provider=self.providers[self.source.currentText()]; style=self.style.currentData() if provider.name=='SVG Repo' else 'all'
        self.statusBar().showMessage(f'Searching {provider.name}…')
        def found(results):
            self.results.clear(); self.preview.clear(); self.thumb_queue.clear()
            for result in results:
                row=QListWidgetItem(result['name']); row.setToolTip(result['name']+' — '+result['collection']); row.setData(Qt.ItemDataRole.UserRole,result)
                key=self.result_key(result); cached=self.cache.get(key) or self.thumb_cache.get(key)
                if cached:
                    try:row.setIcon(QIcon(self.preview_pixmap(cached[0])))
                    except ValueError:pass
                elif key!=self.thumb_key:self.thumb_queue.append(result)
                self.add_tile(self.results,row)
            self.results.doItemsLayout(); self.results.viewport().update()
            if results:self.results.setCurrentRow(0)
            else:self.preview.setText('No results')
            self.statusBar().showMessage(f'{len(results)} results (first page) — thumbnails load progressively')
            self.thumb_timer.start(50)
        self.start_job(lambda:provider.search(q,style),found)
    @staticmethod
    def result_key(result):return (result['provider'],result['id'],result.get('slug',''))
    def current_result(self):
        row=self.results.currentItem(); return row.data(Qt.ItemDataRole.UserRole) if row else None
    def set_license(self,m):
        import html
        from urllib.parse import urlsplit
        def link(url,label):
            url=str(url or ''); label=html.escape(str(label))
            return f'<a href="{html.escape(url,quote=True)}">{label}</a>' if urlsplit(url).scheme=='https' else label
        lic=m['license']; self.license.setText(f'{html.escape(m["collection"])} · {link(lic["url"],lic["title"])}<br>{link(m["source"],"View original")}')
    def show_license(self,row,*_):
        if not row:self.preview.setText('Preview'); self.license.setText('Select a result'); self.update_download_button();return
        m=row.data(Qt.ItemDataRole.UserRole); key=self.result_key(m); self.set_license(m)
        cached=self.cache.get(key) or self.thumb_cache.get(key)
        if cached:
            try:self.display_preview(*cached)
            except ValueError as e:self.preview.setText(str(e))
        elif key in self.thumb_failures:self.preview.setText('Preview unavailable — Retry preview')
        else:
            self.preview.setText('Loading thumbnail…')
            if key!=self.thumb_key:
                self.thumb_queue=[m]+[r for r in self.thumb_queue if self.result_key(r)!=key]
                self.thumb_timer.start(50)
        self.update_download_button()
    @staticmethod
    def preview_pixmap(data):
        from PySide6.QtSvg import QSvgRenderer
        from PySide6.QtGui import QImage
        # Raster preview images are distinct from the original SVG asset.
        if data.lstrip().startswith(b'<') or data.startswith((b'\xef\xbb\xbf',b'\xff\xfe',b'\xfe\xff')):
            svg=QSvgRenderer(QByteArray(validate_svg(data)))
            if not svg.isValid():raise ValueError('Qt cannot render this SVG.')
            asset=svg; size=svg.defaultSize()
        else:
            asset=QImage.fromData(data)
            if asset.isNull():raise ValueError('Invalid thumbnail image.')
            size=asset.size()
        pix=QPixmap(160,160); pix.fill(QColor('white')); painter=QPainter(pix)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing); painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            w,h=max(1,size.width()),max(1,size.height()); scale=148/max(w,h); target=QRectF((160-w*scale)/2,(160-h*scale)/2,w*scale,h*scale)
            if isinstance(asset,QSvgRenderer):asset.render(painter,target)
            else:painter.drawImage(target,asset)
        finally:painter.end()
        return pix
    def display_preview(self,data,meta):
        pix=self.preview_pixmap(data); self.preview.setPixmap(pix.scaled(126,126,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)); self.set_license(meta)
    def update_download_button(self):
        result=self.current_result(); key=self.result_key(result) if result else None
        self.download_btn.setEnabled(bool(result) and not self.jobs and key!=self.thumb_key)
    def retry_thumbnail(self):
        result=self.current_result()
        if not result:return
        key=self.result_key(result); self.thumb_failures.discard(key)
        self.show_license(self.results.currentItem())
    def next_thumbnail(self):
        if self.thumb_job or self.jobs:return
        while self.thumb_queue:
            result=self.thumb_queue.pop(0); key=self.result_key(result)
            if self.cache.get(key) or self.thumb_cache.get(key) or key in self.thumb_failures:continue
            self.thumb_key=key; provider=self.providers[result['provider']]
            self.thumb_job=Job(lambda:provider.thumbnail(result))
            self.thumb_job.signals.success.connect(self.thumbnail_ok,Qt.ConnectionType.QueuedConnection)
            self.thumb_job.signals.failure.connect(self.thumbnail_fail,Qt.ConnectionType.QueuedConnection)
            self.update_download_button(); self.thumb_pool.start(self.thumb_job);return
    @Slot(object)
    def thumbnail_ok(self,value):
        key=self.thumb_key; self.thumb_job=None; self.thumb_key=None
        try:
            data,meta,full=value; pix=self.preview_pixmap(data)
            (self.cache if full else self.thumb_cache).put(key,(data,meta))
            for n in range(self.results.count()):
                row=self.results.item(n)
                if self.result_key(row.data(Qt.ItemDataRole.UserRole))==key:row.setIcon(QIcon(pix))
            self.results.doItemsLayout(); self.results.viewport().update()
            current=self.current_result()
            if current and self.result_key(current)==key:self.display_preview(data,meta)
        except Exception as e:self.mark_thumbnail_failed(key,str(e))
        self.update_download_button(); self.thumb_timer.start(150)
    def mark_thumbnail_failed(self,key,msg):
        self.thumb_failures.add(key)
        current=self.current_result()
        if current and self.result_key(current)==key:self.preview.setText('Preview unavailable — Retry preview')
        self.statusBar().showMessage(msg)
    @Slot(str)
    def thumbnail_fail(self,msg):
        key=self.thumb_key; self.thumb_job=None; self.thumb_key=None; self.mark_thumbnail_failed(key,msg)
        self.update_download_button(); self.thumb_timer.start(150)
    def fetch_online(self,add=True):
        result=self.current_result()
        if not result or self.jobs or self.result_key(result)==self.thumb_key:return
        key=self.result_key(result); provider=self.providers[result['provider']]
        def complete(value):
            data,meta=value; self.cache.put(key,value)
            current=self.current_result()
            if current and self.result_key(current)==key:self.display_preview(data,meta)
            for n in range(self.results.count()):
                row=self.results.item(n)
                if self.result_key(row.data(Qt.ItemDataRole.UserRole))==key:row.setIcon(QIcon(self.preview_pixmap(data)))
            if add:
                path=self.library.store(data,'svg',meta); self.refresh_library(); self.add_asset(path,meta); self.statusBar().showMessage('Artwork saved locally and embedded in design.')
        def retrieve():
            return provider.retrieve(result) if isinstance(provider,SVGRepoProvider) else (provider.download(result),result)
        cached=self.cache.get(key)
        if cached:
            try:complete(cached)
            except Exception as e:self.error(e)
            return
        self.start_job(retrieve,complete)
    def error(self,e): QMessageBox.warning(self,'Envelope Studio',str(e))
    def confirm_discard(self):
        if not self.dirty:return True
        b=QMessageBox.question(self,'Unsaved design','Save changes first?',QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
        return b==QMessageBox.StandardButton.Discard or (b==QMessageBox.StandardButton.Save and self.save())
    def new(self):
        if self.jobs:self.error("Finish the artwork request before changing documents.");return
        if self.confirm_discard():self.doc=Document.blank(); self.path=None; self.dirty=False; self.rebuild(); self.reset_history(); self.update_title()
    def design_folder(self):
        return existing_folder(self.settings.value('last_design_folder',''),QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))
    def refresh_recent(self):
        self.recent_menu.clear(); paths=recent_read(self.settings.value('recent_files','[]'))
        for n,path in enumerate(paths,1):
            label=f'{n}. {Path(path).name}'.replace('&','&&')
            if not Path(path).is_file():label+=' (missing)'
            a=self.action(self.recent_menu,label,lambda path=path:self.open_recent(path)); a.setToolTip(path); a.setStatusTip(path)
        self.recent_menu.setToolTipsVisible(True)
        if not paths:self.recent_menu.addAction('No recent envelopes').setEnabled(False)
        else:
            self.recent_menu.addSeparator(); self.action(self.recent_menu,'Clear recent files',self.clear_recent)
    def clear_recent(self):
        self.settings.remove('recent_files'); self.refresh_recent()
    def open_recent(self,path):
        if not Path(path).is_file():
            if QMessageBox.question(self,'File not found',f'{path}\n\nRemove this entry from recent files?')==QMessageBox.StandardButton.Yes:
                paths=[p for p in recent_read(self.settings.value('recent_files','[]')) if p!=path];self.settings.setValue('recent_files',json.dumps(paths));self.refresh_recent()
            return
        self.open_file(path)
    def remember_document(self,path):
        path=str(Path(path).absolute()); self.settings.setValue('last_design_folder',str(Path(path).parent)); self.settings.setValue('recent_files',json.dumps(recent_add(recent_read(self.settings.value('recent_files','[]')),path)));self.refresh_recent()
    def open_dialog(self):
        path,_=QFileDialog.getOpenFileName(self,'Open envelope',self.design_folder(),'Envelope Studio (*.envlp)')
        if path:self.open_file(path)
    def open_file(self,path):
        if self.jobs:self.error("Finish the artwork request before changing documents.");return
        if not self.confirm_discard():return
        try:
            d=Document.load(path); renderer=Renderer(d)
            for i in d.items:
                if i.kind=='art':renderer.asset(i.asset)
            self.doc=d; self.path=str(Path(path).absolute()); self.dirty=False; self.rebuild(); self.reset_history(); self.update_title(); self.remember_document(self.path)
        except Exception as e:self.error(e)
    def save(self,as_new=False):
        path=self.path
        if not path or as_new:path,_=QFileDialog.getSaveFileName(self,'Save envelope',path or str(Path(self.design_folder())/'Untitled.envlp'),'Envelope Studio (*.envlp)')
        if not path:return False
        if not path.lower().endswith('.envlp'):path+='.envlp'
        try:self.doc.save(path); self.path=str(Path(path).absolute()); self.undo.setClean(); self.history_clean_changed(True); self.remember_document(self.path); return True
        except Exception as e:self.error(e); return False
    def restore_window_layout(self):
        # Restore after the children and their default sizes have been created.
        # Qt adjusts saved window geometry if the monitor is no longer present.
        geometry=self.settings.value('window/geometry')
        if isinstance(geometry,QByteArray) and not geometry.isEmpty():
            self.restoreGeometry(geometry)
        split_state=self.settings.value('window/splitter')
        if isinstance(split_state,QByteArray) and not split_state.isEmpty():
            if not self.splitter.restoreState(split_state):
                self.splitter.setSizes([320,660,300])
    def save_window_layout(self):
        self.settings.setValue('window/geometry',self.saveGeometry())
        self.settings.setValue('window/splitter',self.splitter.saveState())
        self.settings.sync()
    def closeEvent(self,event):
        if self.jobs or self.thumb_job:
            self.thumb_queue.clear(); self.thumb_timer.stop(); self.statusBar().showMessage("Finishing current artwork request; close again when it completes."); event.ignore(); return
        if self.confirm_discard():
            self.save_window_layout(); event.accept()
        else:event.ignore()
    def edit_size(self):
        dialog=QDialog(self); dialog.setWindowTitle('Envelope size'); form=QFormLayout(dialog); spins=[]
        for name,value in [('Width (in)',self.doc.width),('Height (in)',self.doc.height)]:
            s=QDoubleSpinBox(); s.setRange(2,15);s.setDecimals(3);s.setValue(value/72);form.addRow(name,s);spins.append(s)
        btn=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);btn.accepted.connect(dialog.accept);btn.rejected.connect(dialog.reject);form.addRow(btn)
        if dialog.exec():self.doc.width,self.doc.height=[s.value()*72 for s in spins];self.rebuild();self.changed("Change envelope size")
    def edit_profile(self):
        dialog=QDialog(self);dialog.setWindowTitle('Printer profile');form=QFormLayout(dialog)
        printers=QComboBox(); printers.addItems(QPrinterInfo.availablePrinterNames() or ['']); saved=self.settings.value('printer_name',''); idx=printers.findText(saved); printers.setCurrentIndex(max(0,idx));form.addRow('Printer',printers)
        rot=QComboBox();rot.addItems(['0','180']);form.addRow('Rotation (°)',rot)
        feed=QLineEdit();feed.setPlaceholderText('e.g. face down, flap left');form.addRow('Loading reminder',feed)
        media=QLabel();media.setWordWrap(True);form.addRow('Driver paper sizes',media)
        raster=QComboBox();raster.addItems(['Vector','300 DPI','600 DPI']);form.addRow('Rendering',raster)
        spins={}
        for k,label,lo,hi in [('dx','Horizontal correction (in)',-1,1),('dy','Vertical correction (in)',-1,1),('left','Left margin (in)',0,2),('top','Top margin (in)',0,2),('right','Right margin (in)',0,2),('bottom','Bottom margin (in)',0,2)]:
            s=QDoubleSpinBox();s.setDecimals(3);s.setRange(lo,hi);s.setSingleStep(.025);form.addRow(label,s);spins[k]=s
        def load(*_):
            p=self.read_profile(printers.currentText());rot.setCurrentText(str(p.rotation));raster.setCurrentIndex({0:0,300:1,600:2}.get(p.raster,0));feed.setText(p.loading_note)
            info=QPrinterInfo.printerInfo(printers.currentText());sizes=[x.name() for x in info.supportedPageSizes()];media.setText(', '.join(sizes[:18])+(' …' if len(sizes)>18 else '') if sizes else 'No sizes reported')
            for k,s in spins.items():s.setValue(getattr(p,k)/72)
        printers.currentTextChanged.connect(load);load()
        def detect_margins():
            try:
                printer=QPrinter(QPrinter.PrinterMode.HighResolution); printer.setPrinterName(printers.currentText()); configure_printer(printer,self.doc); verify_page(printer,self.doc)
                layout=printer.pageLayout(); layout.setUnits(QPageLayout.Unit.Point); margins=layout.minimumMargins()
                for k in ('left','top','right','bottom'):spins[k].setValue(getattr(margins,k)()/72)
                QMessageBox.information(dialog,'Driver margin estimate','Driver-reported minimum margins copied into the guide fields. Verify with a physical calibration print; these are not measured margins.')
            except Exception as e:self.error(e)
        detect=QPushButton('Read driver margins');detect.clicked.connect(detect_margins);form.addRow(detect)
        note=QLabel('Margins are guide values, not driver settings. Calibration borders remain fixed at 1/8, 1/4, 3/8 and 1/2 inch. Read driver margins for an estimate. Corrections use physical output axes.');note.setWordWrap(True);form.addRow(note)
        btn=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);btn.accepted.connect(dialog.accept);btn.rejected.connect(dialog.reject);form.addRow(btn)
        if dialog.exec():
            self.profile=Profile(rotation=int(rot.currentText()),raster=[0,300,600][raster.currentIndex()],loading_note=feed.text(),**{k:s.value()*72 for k,s in spins.items()});name=printers.currentText();self.settings.setValue('printer_name',name);self.settings.setValue('profiles/'+name,json.dumps(asdict(self.profile)));self.draw_guides()
    def print_document(self,calibration=False,raster_override=None):
        try:
            if not QPrinterInfo.availablePrinterNames():raise ValueError('No printers are installed.')
            printer=QPrinter(QPrinter.PrinterMode.HighResolution);name=self.settings.value('printer_name','')
            if name in QPrinterInfo.availablePrinterNames():printer.setPrinterName(name)
            configure_printer(printer,self.doc);dialog=QPrintDialog(printer,self)
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            verify_page(printer,self.doc)
            profile=self.read_profile(printer.printerName())
            if raster_override is not None:profile.raster=raster_override
            if profile.loading_note and QMessageBox.question(self,'Load envelope',profile.loading_note+'\n\nReady to print?',QMessageBox.StandardButton.Ok|QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Ok:return
            output(printer,self.doc,profile,calibration)
            self.statusBar().showMessage('Print job submitted; verify physical output.')
        except Exception as e:self.error(e)
    def pdf(self,calibration=False):
        folder=existing_folder(self.settings.value('last_pdf_folder',''),self.design_folder()); name='calibration.pdf' if calibration else (Path(self.path).stem+'.pdf' if self.path else 'envelope.pdf')
        path,_=QFileDialog.getSaveFileName(self,'Export PDF',str(Path(folder)/name),'PDF (*.pdf)')
        if not path:return
        if not path.lower().endswith('.pdf'):path+='.pdf'
        try:export_pdf(path,self.doc,Profile(),calibration);self.settings.setValue('last_pdf_folder',str(Path(path).absolute().parent));self.statusBar().showMessage('PDF exported at actual design size; printer corrections not applied.')
        except Exception as e:self.error(e)
