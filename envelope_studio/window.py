from dataclasses import asdict
from pathlib import Path
import copy, json, platform, uuid
from PySide6.QtCore import Qt, QRectF, QPointF, QSettings, QStandardPaths, QObject, Signal, Slot, QRunnable, QThreadPool, QUrl, QTimer, QByteArray, QSize, QMimeData, qVersion
from PySide6.QtGui import QAction, QColor, QPen, QBrush, QTransform, QPainter, QDesktopServices, QPixmap, QIcon, QFont, QPageLayout, QUndoStack, QActionGroup, QKeySequence, QCursor, QPainterPath
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QGraphicsView,QGraphicsScene,QGraphicsItem,QGraphicsRectItem,QFileDialog,QMessageBox,QInputDialog,QDialog,QDialogButtonBox,QDoubleSpinBox,QSpinBox,QComboBox,QCheckBox,QLineEdit,QPlainTextEdit,QLabel,QPushButton,QListWidget,QListWidgetItem,QSplitter,QTabWidget,QAbstractItemView,QApplication,QFontComboBox,QListView,QSlider)
from PySide6.QtPrintSupport import QPrinter,QPrinterInfo,QPrintDialog,QAbstractPrintDialog
from .model import Document, Item, PT, MAX_ASSET
from .artwork import Library, IconifyProvider, SVGRepoProvider, PreviewCache, validate_svg, SearchSession
from .render import Renderer, Profile, configure_printer, output, export_pdf, verify_page
from .editing import snapshot, clipboard_encode, clipboard_decode, MIME, resized, rotation_delta, local_to_world, paste_position, resize_cursor_index
from .history import EditCommand
from . import composition as comp
from .editing import MULTI_MIME, selection_encode, selection_decode
from .appearance import apply_theme
from .recent import recent_add, recent_read, existing_folder
from .library_tools import LibraryIndex,tags_from_text
from .completion import unique_names,canonical_name
from .tag_completer import attach_completion
from .effects_dialog import EffectsDialog
from .workflow import TemplateDialog,BatchDialog
from .render import batch_output,batch_pdf
from .paper_sizes import ENVELOPE_SIZES,match_size
from .print_command import read_profile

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

class Canvas(QGraphicsView):
    corners=((-1,-1),(1,-1),(1,1),(-1,1))
    def __init__(self,scene,window):
        super().__init__(scene); self.window=window; self.gesture=None; self.move_gesture=None; self.marquee=None; self.snap_lines=(None,None); self.setMouseTracking(True); self.setAcceptDrops(True); self.viewport().setAcceptDrops(True); self.setDragMode(QGraphicsView.DragMode.NoDrag); self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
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
        _,pts,_=self.handles(); a=pts[k]; b=pts[(-k[0],-k[1])]
        shapes=(Qt.CursorShape.SizeHorCursor,Qt.CursorShape.SizeFDiagCursor,Qt.CursorShape.SizeVerCursor,Qt.CursorShape.SizeBDiagCursor)
        return QCursor(shapes[resize_cursor_index(a.x()-b.x(),a.y()-b.y())])
    def update_handle_cursor(self,pos):
        g,k=self.hit(pos)
        if g:self.viewport().setCursor(self.handle_cursor(g,k))
        else:self.viewport().unsetCursor()
    def fit(self): self.fitInView(self.scene().sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
    def resizeEvent(self,e): super().resizeEvent(e); self.fit()
    def handles(self):
        selected=self.window.selected_models()
        if not selected or any(i.locked for i in selected):return None,{},None
        if len(selected)==1:
            i=selected[0];g=self.window.graphics[i.id]
            pts={c:self.mapFromScene(g.mapToScene(QPointF(i.w if c[0]>0 else 0,i.h if c[1]>0 else 0))) for c in self.corners}
            top=self.mapFromScene(g.mapToScene(QPointF(i.w/2,0))); center=self.mapFromScene(g.mapToScene(QPointF(i.w/2,i.h/2)))
        else:
            g=self.window.graphics[selected[0].id]; l,t,r,b=comp.bounds(selected)
            pts={c:self.mapFromScene(QPointF(r if c[0]>0 else l,b if c[1]>0 else t)) for c in self.corners}
            top=self.mapFromScene(QPointF((l+r)/2,t));center=self.mapFromScene(QPointF((l+r)/2,(t+b)/2))
        delta=QPointF(top.x()-center.x(),top.y()-center.y()); length=max(1,(delta.x()**2+delta.y()**2)**.5); rot=QPointF(top.x(),top.y())+delta*(24/length)
        return g,{**pts,'rotate':rot},top
    def drawForeground(self,p,rect):
        # Snap guides in scene coordinates, handles in viewport coordinates.
        p.save();pen=QPen(QColor('#28a7a0'),1,Qt.PenStyle.DashLine);pen.setCosmetic(True);p.setPen(pen)
        x,y=self.snap_lines
        if x is not None:p.drawLine(QPointF(x,0),QPointF(x,self.window.doc.height))
        if y is not None:p.drawLine(QPointF(0,y),QPointF(self.window.doc.width,y))
        if self.marquee:
            start,end,_=self.marquee;brush=QColor('#2979db');brush.setAlpha(30);p.setBrush(brush);p.setPen(QPen(QColor('#2979db'),0,Qt.PenStyle.DashLine));p.drawRect(QRectF(start,end).normalized())
        p.restore()
        g,pts,top=self.handles()
        if not g:return
        p.save(); p.resetTransform(); p.setPen(QPen(QColor('#2979db'),1.5)); p.setBrush(QColor('white'))
        if len(self.window.selected_models())>1:
            p.setBrush(Qt.BrushStyle.NoBrush);p.drawRect(QRectF(QPointF(pts[(-1,-1)]),QPointF(pts[(1,1)])).normalized());p.setBrush(QColor('white'))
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
        if e.button()!=Qt.MouseButton.LeftButton:return super().mousePressEvent(e)
        self.setFocus();pos=self.mapToScene(e.position().toPoint());mods=e.modifiers()
        toggle=bool(mods & (Qt.KeyboardModifier.ShiftModifier|Qt.KeyboardModifier.ControlModifier))
        g,k=self.hit(e.position())
        if g:
            self.viewport().setCursor(self.handle_cursor(g,k));self.gesture=(k,copy.deepcopy(self.window.selected_models()),pos);e.accept();return
        hit=next((g for g in self.items(e.position().toPoint()) if isinstance(g,ArtItem)),None)
        if hit:
            ids=set(self.window.selected_ids());unit=set(comp.expand_selection(self.window.doc.items,[hit.model.id]))
            if toggle:ids=ids-unit if unit<=ids else ids|unit
            elif not unit<=ids:ids=unit
            self.window.select_ids(ids)
            selected=self.window.selected_models()
            if not toggle and selected and not any(i.locked for i in selected):
                self.move_gesture=(copy.deepcopy(selected),pos,tuple(unit));self.viewport().setCursor(Qt.CursorShape.SizeAllCursor)
            e.accept();return
        self.marquee=(pos,pos,set(self.window.selected_ids()) if toggle else set())
        if not toggle:self.window.select_ids([])
        e.accept()
    def apply_models(self,models):
        for old in models:
            g=self.window.graphics[old.id]
            for attr in ('x','y','w','h','rotation','font_size'):setattr(g.model,attr,getattr(old,attr))
            g.sync()
        self.viewport().update()
    def mouseMoveEvent(self,e):
        pos=self.mapToScene(e.position().toPoint());mods=e.modifiers()
        if self.marquee:
            start,_,initial=self.marquee;self.marquee=(start,pos,initial);self.viewport().update();e.accept();return
        if self.move_gesture:
            old,start,_=self.move_gesture;dx,dy=pos.x()-start.x(),pos.y()-start.y();models=copy.deepcopy(old)
            if abs(dx)+abs(dy)<.01:
                self.snap_lines=(None,None);self.apply_models(models);e.accept();return
            if not mods & Qt.KeyboardModifier.AltModifier:
                dx,dy,*lines=self.window.snap_move(old,dx,dy);self.snap_lines=tuple(lines)
            else:self.snap_lines=(None,None)
            comp.translate(models,dx,dy);self.apply_models(models);e.accept();return
        if self.gesture:
            k,old,start=self.gesture;models=copy.deepcopy(old)
            if len(old)==1:
                i=models[0];original=old[0]
                if k=='rotate':
                    delta=rotation_delta((i.x+i.w/2,i.y+i.h/2),(start.x(),start.y()),(pos.x(),pos.y()));angle=(i.rotation+delta+180)%360-180
                    if mods & Qt.KeyboardModifier.ShiftModifier:angle=round(angle/15)*15
                    i.rotation=angle
                else:
                    keep=(i.kind=='art' and self.window.keep.isChecked()) or bool(mods & Qt.KeyboardModifier.ShiftModifier)
                    corner=local_to_world(original,original.w if k[0]>0 else 0,original.h if k[1]>0 else 0)
                    i.x,i.y,i.w,i.h=resized(original,k,(pos.x()+corner[0]-start.x(),pos.y()+corner[1]-start.y()),keep)
            else:
                l,t,r,b=comp.bounds(old);center=((l+r)/2,(t+b)/2)
                if k=='rotate':
                    angle=rotation_delta(center,(start.x(),start.y()),(pos.x(),pos.y()))
                    if mods & Qt.KeyboardModifier.ShiftModifier:angle=round(angle/15)*15
                    comp.transform(models,center,angle=angle)
                else:
                    anchor=(l if k[0]>0 else r,t if k[1]>0 else b);vx,vy=k[0]*(r-l),k[1]*(b-t)
                    scale=1+((pos.x()-start.x())*vx+(pos.y()-start.y())*vy)/max(1,vx*vx+vy*vy)
                    minimum=max([2.16/min(i.w,i.h) for i in old]+[1/i.font_size for i in old if i.kind=='text']);maximum=min([1440/max(i.w,i.h) for i in old]+[144/i.font_size for i in old if i.kind=='text'])
                    comp.transform(models,anchor,scale=max(minimum,min(maximum,scale)))
            self.apply_models(models);e.accept();return
        super().mouseMoveEvent(e)
        if not e.buttons():self.update_handle_cursor(e.position())
    def mouseReleaseEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton and (self.gesture or self.move_gesture):
            label=('Rotate selection' if self.gesture[0]=='rotate' else 'Resize selection') if self.gesture else 'Move objects'
            if self.move_gesture and self.window.doc==self.window.baseline:self.window.select_ids(self.move_gesture[2])
            self.gesture=None;self.move_gesture=None;self.snap_lines=(None,None);self.window.changed(label);self.viewport().update();self.update_handle_cursor(e.position());e.accept();return
        if self.marquee and e.button()==Qt.MouseButton.LeftButton:
            start,_,initial=self.marquee;end=self.mapToScene(e.position().toPoint());self.marquee=None;rect=QRectF(start,end).normalized()
            hits={g.model.id for g in self.scene().items(rect,Qt.ItemSelectionMode.IntersectsItemShape) if isinstance(g,ArtItem)} if rect.width()>0 and rect.height()>0 else set()
            self.window.select_ids(hits|initial);self.viewport().update();e.accept();return
        super().mouseReleaseEvent(e)
    def dragEnterEvent(self,e):
        if self.artwork_paths(e.mimeData()):e.acceptProposedAction()
        else:e.ignore()
    def dragMoveEvent(self,e):
        if self.artwork_paths(e.mimeData()):e.acceptProposedAction()
        else:e.ignore()
    def dropEvent(self,e):
        paths=self.artwork_paths(e.mimeData())
        if paths:
            pos=self.mapToScene(e.position().toPoint());self.window.import_paths(paths,(pos.x(),pos.y()));e.acceptProposedAction()
        else:e.ignore()
    @staticmethod
    def artwork_paths(mime):
        return [Path(u.toLocalFile()) for u in mime.urls() if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in ('.svg','.png','.jpg','.jpeg')] if mime.hasUrls() else []
    def keyPressEvent(self,e):
        if e.key()==Qt.Key.Key_Escape:
            if self.gesture or self.move_gesture:
                old=self.gesture[1] if self.gesture else self.move_gesture[0];self.gesture=None;self.move_gesture=None;self.snap_lines=(None,None);self.apply_models(old);self.viewport().unsetCursor()
            elif self.marquee:
                _,_,initial=self.marquee;self.marquee=None;self.window.select_ids(initial)
            else:self.window.select_ids([])
            e.accept();return
        directions={Qt.Key.Key_Left:(-1,0),Qt.Key.Key_Right:(1,0),Qt.Key.Key_Up:(0,-1),Qt.Key.Key_Down:(0,1)}
        if e.key() in directions and not self.gesture and not self.move_gesture:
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
        self.template_dir=root/'templates'; self.template_dir.mkdir(parents=True,exist_ok=True); self.library=Library(root/'artwork'); self.library_index=LibraryIndex(root/'library-index.json'); self.providers={p.name:p for p in (SVGRepoProvider(),IconifyProvider())}; self.jobs=set(); self.guide_items=[]; self.cache=PreviewCache()
        self.thumb_cache=PreviewCache(32*1024*1024); self.thumb_queue=[]; self.thumb_job=None; self.thumb_key=None; self.thumb_failures=set(); self.thumb_timer=QTimer(self); self.thumb_timer.setSingleShot(True); self.thumb_timer.timeout.connect(self.next_thumbnail)
        self.thumb_pool=QThreadPool(self); self.thumb_pool.setMaxThreadCount(1)
        self.search_session=None; self.page_error=False; self.appending_results=False; self.page_timer=QTimer(self); self.page_timer.setSingleShot(True); self.page_timer.timeout.connect(self.maybe_load_more)
        self.undo=QUndoStack(self); self.undo.setUndoLimit(100); self.baseline=snapshot(self.doc); self.baseline_selection=None
        self.undo.cleanChanged.connect(self.history_clean_changed)
        self.snap_enabled=self.settings.value('snap/enabled',False,type=bool);self.snap_objects=self.settings.value('snap/objects',True,type=bool);self.snap_page=self.settings.value('snap/page',True,type=bool);self.snap_margins=self.settings.value('snap/margins',True,type=bool);self.grid_visible=self.settings.value('snap/grid_visible',False,type=bool);self.snap_grid=self.settings.value('snap/grid',False,type=bool);self.grid_step=self.read_grid_step();self.profile=self.read_profile(); self.scene=QGraphicsScene(self); self.canvas=Canvas(self.scene,self)
        self.scene.selectionChanged.connect(self.refresh_properties)
        self.build_ui(); self.build_menu(); self.rebuild(); self.reset_history(); self.refresh_library(); self.update_title()
        self.apply_appearance(); self.update_download_button(); QApplication.instance().styleHints().colorSchemeChanged.connect(self.system_appearance_changed)
        self.restore_window_layout()
        self.statusBar().showMessage('Ready — select an object to edit; drag to move. Dimensions are in inches.')
        if self.library_index.load_error:
            QTimer.singleShot(
                0,
                lambda: self.error(
                    f'Could not read artwork organization data from {self.library_index.path} '
                    f'(legacy JSON: {self.library_index.legacy_path}). Changes will not be saved. '
                    f'Details: {self.library_index.load_error}'))
    def button(self,text,fn,layout):
        b=QPushButton(text); b.clicked.connect(lambda checked=False:fn()); layout.addWidget(b); return b
    def build_ui(self):
        split=self.splitter=QSplitter(); self.setCentralWidget(split)
        left=QWidget(); ll=QVBoxLayout(left); ll.addWidget(QLabel('ARTWORK LIBRARY'))
        self.tabs=QTabWidget(); ll.addWidget(self.tabs)
        local=QWidget(); l=QVBoxLayout(local); self.local_filter=QLineEdit(); self.local_filter.setPlaceholderText('Search names, categories and tags'); l.addWidget(self.local_filter); self.local_filter.textChanged.connect(self.refresh_library)
        filters=QHBoxLayout();l.addLayout(filters);self.local_category=QComboBox();self.local_category.addItem('All categories','');filters.addWidget(self.local_category,1);self.local_sort=QComboBox();self.local_sort.addItems(['Name','Recently used','Favorites first']);filters.addWidget(self.local_sort,1);self.local_favorites=QCheckBox('Favorites only');l.addWidget(self.local_favorites)
        self.local_tag=QComboBox();self.local_tag.addItem('All tags','');l.addWidget(self.local_tag)
        sort=self.settings.value('library/sort','Name');self.local_sort.setCurrentIndex(max(0,self.local_sort.findText(sort)));self.local_favorites.setChecked(self.settings.value('library/favorites_only',False,type=bool))
        self.local_category.currentIndexChanged.connect(self.refresh_library);self.local_sort.currentIndexChanged.connect(self.refresh_library);self.local_favorites.toggled.connect(self.refresh_library);self.local_tag.currentIndexChanged.connect(self.refresh_library)
        self.local_sort.currentTextChanged.connect(lambda value:self.settings.setValue('library/sort',value));self.local_favorites.toggled.connect(lambda value:self.settings.setValue('library/favorites_only',value))
        self.local_list=QListWidget(); self.configure_grid(self.local_list); l.addWidget(self.local_list); self.local_list.itemDoubleClicked.connect(lambda _:self.add_local())
        organize=QHBoxLayout();l.addLayout(organize);self.button('Favorite / unfavorite',self.toggle_favorite,organize);self.button('Tags / category…',self.edit_library_tags,organize)
        self.button('Add selected to envelope',self.add_local,l); self.button('Import SVG / PNG / JPEG',self.import_art,l); self.button('Open library folder',lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.library.path))),l)
        self.tabs.addTab(local,'Local')
        online=QWidget(); o=QVBoxLayout(online); self.query=QLineEdit(); self.query.setPlaceholderText('Try snake, cat, flower...'); o.addWidget(self.query)
        self.source=QComboBox(); self.source.addItems(list(self.providers)); o.addWidget(self.source)
        self.style=QComboBox();
        for label,value in [('All styles','all'),('Monocolor','monocolor'),('Outlined','outlined'),('Filled','filled'),('Multicolor','multicolor'),('Duotone','duotone'),('Rounded','rounded'),('Sharp','sharp'),('Icon','icon'),('Glyph','glyph')]:self.style.addItem(label,value)
        o.addWidget(self.style); self.source.currentTextChanged.connect(lambda name:self.style.setEnabled(name=='SVG Repo'))
        self.search_btn=self.button('Search',self.search_online,o); self.button('Browse SVG Repo in browser',self.browse_repo,o); self.query.returnPressed.connect(self.search_online)
        self.results=QListWidget(); self.configure_grid(self.results); o.addWidget(self.results); self.results.currentItemChanged.connect(self.show_license)
        self.results.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.results.verticalScrollBar().valueChanged.connect(self.result_scrolled)
        paging=QHBoxLayout(); o.addLayout(paging); self.result_count=QLabel('Search for artwork'); paging.addWidget(self.result_count,1); self.more_btn=self.button('Load more',self.load_more,paging); self.more_btn.setEnabled(False)
        self.query.textChanged.connect(self.update_paging); self.source.currentTextChanged.connect(self.update_paging); self.style.currentIndexChanged.connect(self.update_paging)
        self.license=QLabel('Select a result to preview. Licenses vary.'); self.license.setWordWrap(True); self.license.setOpenExternalLinks(True); o.addWidget(self.license)
        self.preview=QLabel('Preview'); self.preview.setTextFormat(Qt.TextFormat.PlainText); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); self.preview.setFixedHeight(130); o.addWidget(self.preview)
        self.preview_btn=self.button('Retry preview',self.retry_thumbnail,o); self.download_btn=self.button('Download & add',lambda:self.fetch_online(True),o); self.results.itemDoubleClicked.connect(lambda _:self.fetch_online(True))
        self.tabs.addTab(online,'Online'); size_row=QHBoxLayout(); ll.addLayout(size_row); size_row.addWidget(QLabel('Thumbnail size')); self.thumb_size=QSlider(Qt.Orientation.Horizontal); self.thumb_size.setRange(64,144); self.thumb_size.setValue(int(self.settings.value('thumbnail_size',88))); size_row.addWidget(self.thumb_size); self.thumb_size.valueChanged.connect(self.resize_thumbnails); self.resize_thumbnails(self.thumb_size.value()); split.addWidget(left)
        middle=QWidget(); m=QVBoxLayout(middle); top=QHBoxLayout(); m.addLayout(top)
        self.page_label=QLabel(); top.addWidget(self.page_label); top.addStretch()
        self.guides=QCheckBox('Show guides'); self.guides.setChecked(True); self.guides.toggled.connect(self.draw_guides); top.addWidget(self.guides)
        self.snap_check=QCheckBox('Snap');self.snap_check.setChecked(self.snap_enabled);self.snap_check.toggled.connect(self.toggle_snap);top.addWidget(self.snap_check);self.button('Fit',self.canvas.fit,top); m.addWidget(self.canvas,1)
        hint=QLabel('Blue: postage / postal clear zone   •   Red: printer margin guides\nGuides are never printed. Drag objects or enter exact positions.'); hint.setWordWrap(True); m.addWidget(hint)
        split.addWidget(middle)
        right=QWidget(); r=QVBoxLayout(right); r.addWidget(QLabel('OBJECTS (topmost first)'))
        self.layers=QListWidget(); self.layers.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection); r.addWidget(self.layers,1); self.layers.itemSelectionChanged.connect(self.layer_selected)
        buttons=QHBoxLayout(); r.addLayout(buttons); self.button('Text',self.add_text,buttons); self.button('Duplicate',self.duplicate,buttons); self.button('Delete',self.delete,buttons)
        z=QHBoxLayout(); r.addLayout(z); self.button('Bring forward',lambda:self.move_layer(1),z); self.button('Send back',lambda:self.move_layer(-1),z)
        self.selection_label=QLabel('No selection');r.addWidget(self.selection_label);self.props=QWidget(); f=QFormLayout(self.props); r.addWidget(self.props)
        self.name=QLineEdit(); f.addRow('Name',self.name)
        self.fields={}
        for key,label,lo,hi in [('x','X (in)',-20,20),('y','Y (in)',-20,20),('w','Width (in)',0.03,20),('h','Height (in)',0.03,20),('rotation','Rotation (°)',-360,360),('font_size','Font (pt)',1,144)]:
            s=QDoubleSpinBox(); s.setDecimals(3 if key in ('x','y','w','h') else 1); s.setRange(lo,hi); s.setSingleStep(0.05 if key in ('x','y','w','h') else 1); s.setKeyboardTracking(False); f.addRow(label,s); self.fields[key]=s; s.valueChanged.connect(self.apply_properties)
        self.font=QFontComboBox(); f.addRow('Font family',self.font); self.text=QPlainTextEdit(); self.text.setMaximumHeight(100); f.addRow('Text',self.text)
        self.lock=QCheckBox('Lock movement'); self.fx=QCheckBox('Flip horizontally'); self.fy=QCheckBox('Flip vertically'); self.keep=QCheckBox('Keep aspect ratio'); self.keep.setChecked(True)
        for x in (self.lock,self.fx,self.fy,self.keep): f.addRow(x)
        self.name.editingFinished.connect(self.apply_properties); self.font.currentFontChanged.connect(self.apply_properties); self.text.textChanged.connect(self.apply_properties)
        for x in (self.lock,self.fx,self.fy): x.toggled.connect(self.apply_properties)
        self.effects_button=self.button('Artwork appearance…',self.edit_art_effects,r);self.effects_button.setEnabled(False)
        split.addWidget(right); split.setSizes([320,660,300]); split.setStretchFactor(1,1)
    def action(self,menu,name,fn,shortcut=None):
        a=QAction(name,self); a.triggered.connect(lambda checked=False:fn()); menu.addAction(a)
        if shortcut:a.setShortcut(shortcut)
        return a
    def build_menu(self):
        file=self.menuBar().addMenu('&File'); self.action(file,'New',self.new,'Ctrl+N'); self.action(file,'Open…',self.open_dialog,'Ctrl+O');self.action(file,'New from template…',self.new_from_template);self.action(file,'Save as template…',self.save_template); self.recent_menu=file.addMenu('Recent files'); self.refresh_recent(); self.action(file,'Save',self.save,'Ctrl+S'); self.action(file,'Save as…',lambda:self.save(True),'Ctrl+Shift+S'); file.addSeparator(); self.action(file,'Print…',lambda:self.print_document(False),'Ctrl+P'); self.action(file,'Export PDF…',lambda:self.pdf(False)); self.action(file,'Batch envelopes…',self.batch_envelopes); self.action(file,'Print calibration…',lambda:self.print_document(True)); self.action(file,'Export calibration PDF…',lambda:self.pdf(True)); file.addSeparator(); self.action(file,'Exit',self.close)
        edit=self.menuBar().addMenu('&Edit'); edit.addAction(self.undo.createUndoAction(self,'Undo')); edit.addAction(self.undo.createRedoAction(self,'Redo')); edit.addSeparator()
        self.action(edit,'Copy selection',self.copy_object); self.action(edit,'Cut selection',self.cut_object); self.action(edit,'Paste selection',self.paste_object); self.action(edit,'Paste in place',lambda:self.paste_object(True)); self.action(edit,'Duplicate selection',self.duplicate); self.action(edit,'Delete selection',self.delete); edit.addSeparator(); self.action(edit,'Keyboard shortcuts…',self.shortcut_help)
        # Scope document shortcuts to canvas/layers; text and numeric widgets retain native editing.
        for widget in (self.canvas,self.layers):
            for keys,fn in [('Delete',self.delete),('Ctrl+D',self.duplicate),('Ctrl+C',self.copy_object),('Ctrl+X',self.cut_object),('Ctrl+V',lambda:self.paste_object()),('Ctrl+Shift+V',lambda:self.paste_object(True)),('Ctrl+Z',self.undo.undo),('Ctrl+Y',self.undo.redo),('Ctrl+Shift+Z',self.undo.redo),('Ctrl+A',lambda:self.select_ids([i.id for i in self.doc.items])),('Ctrl+G',self.group_selection),('Ctrl+Shift+G',self.ungroup_selection)]:
                a=QAction(widget); a.setShortcut(keys); a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); a.triggered.connect(fn); widget.addAction(a)
        compose=self.menuBar().addMenu('&Arrange');self.action(compose,'Group (Ctrl+G)',self.group_selection);self.action(compose,'Ungroup (Ctrl+Shift+G)',self.ungroup_selection);self.action(compose,'Lock selection',lambda:self.lock_selection(True));self.action(compose,'Unlock selection',lambda:self.lock_selection(False));compose.addSeparator()
        for title,page in [('Align selection',False),('Align to page',True)]:
            menu=compose.addMenu(title)
            for label,mode in [('Left','left'),('Horizontal center','hcenter'),('Right','right'),('Top','top'),('Vertical center','vcenter'),('Bottom','bottom')]:self.action(menu,label,lambda mode=mode,page=page:self.align_selection(mode,page))
        self.action(compose,'Distribute horizontally (equal gaps)',lambda:self.distribute_selection(0));self.action(compose,'Distribute vertically (equal gaps)',lambda:self.distribute_selection(1));self.action(compose,'Grid and snapping…',self.edit_snapping)
        modes=file.addMenu('Print with rendering mode');
        for label,dpi in [('Vector',0),('Raster — 300 DPI',300),('Raster — 600 DPI',600)]:self.action(modes,label,lambda dpi=dpi:self.print_document(False,dpi))
        help_menu=self.menuBar().addMenu('&Help'); self.action(help_menu,'About',self.show_about)
        settings=self.menuBar().addMenu('&Settings'); self.action(settings,'Printer profile…',self.edit_profile); self.action(settings,'Envelope size…',self.edit_size)
        appearance=settings.addMenu('Appearance'); self.appearance_group=QActionGroup(self); self.appearance_group.setExclusive(True)
        for label,mode in [('Follow system','system'),('Light','light'),('Dark','dark')]:
            a=QAction(label,self); a.setCheckable(True); a.setChecked(mode==self.settings.value('appearance','system')); a.triggered.connect(lambda checked=False,mode=mode:self.set_appearance(mode)); self.appearance_group.addAction(a); appearance.addAction(a)
    def show_about(self):
        app=QApplication.instance()
        dialog=QDialog(self); dialog.setWindowTitle('About Envelope Studio')
        layout=QVBoxLayout(dialog)
        heading=QLabel(f'<h2>Envelope Studio</h2>Version {app.applicationVersion()}'); layout.addWidget(heading)
        layout.addWidget(QLabel('Envelope Studio is open-source software distributed under the MIT License.'))
        layout.addWidget(QLabel('<b>Third-party software</b>'))
        details=QLabel(
            'This application uses Qt, PySide6 and Shiboken6 under the GNU Lesser General Public License version 3.<br>'
            f'Python runtime: {platform.python_version()}<br>Qt version: {qVersion()}'
        )
        details.setWordWrap(True); layout.addWidget(details)
        for key,label in (
            ('application-license','Application license'),
            ('third-party-notices','Third-party licenses and notices'),
            ('library-replacement','Library source and replacement information'),
        ):
            link=QLabel(f'<a href="{key}">{label}</a>'); link.setOpenExternalLinks(False)
            link.linkActivated.connect(self.open_about_resource); layout.addWidget(link)
        artwork=QLabel('Icons from <a href="https://www.svgrepo.com">SVG Repo</a>. Individual artwork licenses apply.')
        artwork.setOpenExternalLinks(True); layout.addWidget(artwork)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject); buttons.accepted.connect(dialog.accept); layout.addWidget(buttons)
        dialog.exec()
    def open_about_resource(self,key):
        resources={
            'application-license':'LICENSE',
            'third-party-notices':'THIRD_PARTY_NOTICES.md',
            'library-replacement':'LIBRARY_REPLACEMENT.md',
        }
        name=resources.get(key)
        if name is None:
            QMessageBox.warning(self,'About Envelope Studio','Unknown licensing document.')
            return
        path=Path(__file__).resolve().parents[1]/name
        if not path.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self,'About Envelope Studio',f'Could not open {name}.')
    def shortcut_help(self):
        QMessageBox.information(self,'Keyboard shortcuts','Canvas or object list: Ctrl+C copy, Ctrl+X cut, Ctrl+V paste, Ctrl+Shift+V paste in place, Ctrl+D duplicate, Delete remove, Ctrl+Z undo, Ctrl+Y or Ctrl+Shift+Z redo.\n\nCanvas: arrow keys move 0.01 in; Shift+arrow moves 0.1 in. Shift while rotating snaps to 15°. Shift while resizing preserves box proportions. Escape cancels a drag or clears selection. Shift/Ctrl+click toggles selection; drag empty space for marquee. Ctrl+A selects all; Ctrl+G groups; Ctrl+Shift+G ungroups. Hold Alt to bypass snapping while moving.\n\nText fields retain their normal editing keys.')
    def read_profile(self,name=None):
        return read_profile(self.settings,name)
    def update_title(self): self.setWindowTitle(f'{Path(self.path).name if self.path else "Untitled"}{" *" if self.dirty else ""} — Envelope Studio')
    def selected_id(self):
        g=self.selected(); return g.model.id if g else None
    def history_clean_changed(self,clean):
        self.dirty=not clean; self.update_title()
    def reset_history(self):
        self.undo.clear(); self.baseline=snapshot(self.doc); self.baseline_selection=self.selected_ids(); self.undo.setClean(); self.history_clean_changed(True)
    def record_edit(self,label,merge_key=None):
        if self.doc==self.baseline:return
        after=snapshot(self.doc); selected=self.selected_ids()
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
    def selected_ids(self):
        ids={g.model.id for g in self.scene.selectedItems() if isinstance(g,ArtItem)}
        return tuple(i.id for i in self.doc.items if i.id in ids)
    def selected_models(self):
        ids=set(self.selected_ids());return [i for i in self.doc.items if i.id in ids]
    def select_ids(self,ids,expand=True):
        ids=set(comp.expand_selection(self.doc.items,ids) if expand else ids);previous=self.loading;self.loading=True
        try:
            for key,g in self.graphics.items():g.setSelected(key in ids)
        finally:self.loading=previous
        self.refresh_properties();self.canvas.viewport().update()
    def copy_object(self):
        items=self.selected_models()
        if not items:return
        mime=QMimeData();mime.setData(MULTI_MIME,QByteArray(selection_encode(self.doc,items)))
        if len(items)==1:
            mime.setData(MIME,QByteArray(clipboard_encode(self.doc,items[0])))
            if items[0].kind=='text':mime.setText(items[0].text)
        QApplication.clipboard().setMimeData(mime)
    def cut_object(self):
        items=self.selected_models()
        if items and not any(i.locked for i in items):self.copy_object();self.delete('Cut selection')
    def paste_object(self,in_place=False):
        mime=QApplication.clipboard().mimeData()
        if not mime:return
        try:
            staged=snapshot(self.doc)
            if mime.hasFormat(MULTI_MIME):items=selection_decode(bytes(mime.data(MULTI_MIME)),staged)
            elif mime.hasFormat(MIME):items=[clipboard_decode(bytes(mime.data(MIME)),staged)]
            elif mime.hasText():items=[Item(text=mime.text(),name='Pasted text',x=36,y=90)]
            else:return
            renderer=Renderer(staged)
            for i in items:
                if i.kind=='art':renderer.effective_asset(i)
            if not in_place:comp.translate(items,*comp.paste_delta(items,self.doc.items,self.doc.width,self.doc.height))
            staged.items.extend(items);self.doc=staged;self.rebuild([i.id for i in items]);self.changed('Paste selection');self.statusBar().showMessage(f'Pasted {len(items)} object(s) — selected',4000)
        except Exception as e:self.error(e)
    def nudge(self,dx,dy):
        items=self.selected_models()
        if not items or any(i.locked for i in items):return False
        comp.translate(items,dx,dy)
        for i in items:self.graphics[i.id].sync()
        self.record_edit('Nudge objects',('nudge',self.selected_ids()));self.refresh_properties();self.canvas.viewport().update();return True
    def composition_edit(self,label,fn):
        items=self.selected_models();ids=self.selected_ids()
        if fn(items):self.rebuild(ids);self.changed(label)
        else:self.statusBar().showMessage('Select sufficient unlocked objects or groups for this operation.',4000)
    def group_selection(self):self.composition_edit('Group selection',comp.group)
    def ungroup_selection(self):self.composition_edit('Ungroup selection',comp.ungroup)
    def lock_selection(self,value):
        def apply(items):
            for i in items:i.locked=value
            return bool(items)
        self.composition_edit('Lock selection' if value else 'Unlock selection',apply)
    def align_selection(self,mode,page=False):
        self.composition_edit('Align selection',lambda items:comp.align(items,mode,(0,0,self.doc.width,self.doc.height) if page else None))
    def distribute_selection(self,axis):self.composition_edit('Distribute selection',lambda items:comp.distribute(items,axis))
    def read_grid_step(self):
        try:return max(1.8,min(144,float(self.settings.value('snap/grid_step',18))))
        except (ValueError,TypeError):return 18
    def toggle_snap(self,value):self.snap_enabled=value;self.settings.setValue('snap/enabled',value)
    def edit_snapping(self):
        d=QDialog(self);d.setWindowTitle('Grid and snapping');f=QFormLayout(d);checks={}
        for attr,label in [('snap_enabled','Enable move snapping'),('snap_objects','Object edges and centers'),('snap_page','Page edges and centers'),('snap_margins','Printer margin guides'),('snap_grid','Grid intersections'),('grid_visible','Show grid')]:
            c=QCheckBox();c.setChecked(getattr(self,attr));f.addRow(label,c);checks[attr]=c
        step=QDoubleSpinBox();step.setRange(.025,2);step.setDecimals(3);step.setValue(self.grid_step/72);f.addRow('Grid spacing (in)',step)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject);f.addRow(buttons)
        if d.exec():
            for attr,c in checks.items():setattr(self,attr,c.isChecked())
            self.grid_step=step.value()*72
            for attr,key in [('snap_enabled','enabled'),('snap_objects','objects'),('snap_page','page'),('snap_margins','margins'),('snap_grid','grid'),('grid_visible','grid_visible'),('grid_step','grid_step')]:self.settings.setValue('snap/'+key,getattr(self,attr))
            self.snap_check.setChecked(self.snap_enabled);self.draw_guides()
    def margin_bounds(self):
        p=self.profile;l,t,r,b=p.left,p.top,p.right,p.bottom
        if p.rotation==180:l,t,r,b=r,b,l,t
        sign=-1 if p.rotation==180 else 1
        return l-sign*p.dx,t-sign*p.dy,self.doc.width-r-sign*p.dx,self.doc.height-b-sign*p.dy
    def snap_move(self,old,dx,dy):
        if not self.snap_enabled:return dx,dy,None,None
        xs=[];ys=[]
        def add(b):xs.extend([b[0],(b[0]+b[2])/2,b[2]]);ys.extend([b[1],(b[1]+b[3])/2,b[3]])
        if self.snap_page:add((0,0,self.doc.width,self.doc.height))
        if self.snap_margins:add(self.margin_bounds())
        if self.snap_objects:
            ids={i.id for i in old}
            for u in comp.units([i for i in self.doc.items if i.id not in ids]):add(comp.bounds(u))
        tolerance=6/max(.001,abs(self.canvas.transform().m11()))
        return comp.snap_delta(comp.bounds(old),dx,dy,xs,ys,tolerance,self.grid_step if self.snap_grid else 0)
    def configure_grid(self,widget):
        widget.setViewMode(QListView.ViewMode.IconMode); widget.setMovement(QListView.Movement.Static); widget.setResizeMode(QListView.ResizeMode.Adjust); widget.setWrapping(True); widget.setWordWrap(True); widget.setUniformItemSizes(False); widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    def resize_thumbnails(self,size):
        self.settings.setValue('thumbnail_size',size)
        previous=self.appending_results; self.appending_results=True
        for widget in (self.local_list,self.results):
            widget.setIconSize(QSize(size,size)); widget.setGridSize(QSize(size+24,size+48))
            for n in range(widget.count()):self.size_tile(widget,widget.item(n))
            widget.doItemsLayout(); widget.viewport().update()
        self.appending_results=previous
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
            row=QListWidgetItem(self.layer_label(i)); row.setData(Qt.ItemDataRole.UserRole,i.id); self.layers.addItem(row)
        self.page_label.setText(f'{w/72:.3f} × {h/72:.3f} in')
        for key in comp.expand_selection(self.doc.items,[select] if isinstance(select,str) else (select or [])):
            self.graphics[key].setSelected(True)
        self.loading=False; self.draw_guides(); self.refresh_properties(); self.canvas.fit(); self.canvas.viewport().update()
    def draw_guides(self,*_):
        for g in self.guide_items:self.scene.removeItem(g)
        self.guide_items=[]
        if self.grid_visible:
            pen=QPen(QColor('#d3d6da'),0);pen.setCosmetic(True)
            for axis,size in ((0,self.doc.width),(1,self.doc.height)):
                for n in range(1,int(size/self.grid_step)+1):
                    pos=n*self.grid_step;g=self.scene.addLine(pos,0,pos,self.doc.height,pen) if axis==0 else self.scene.addLine(0,pos,self.doc.width,pos,pen);g.setZValue(-9999);g.setAcceptedMouseButtons(Qt.MouseButton.NoButton);self.guide_items.append(g)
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
    @staticmethod
    def layer_label(i):return ('🔒 ' if i.locked else '')+('▣ ' if i.group else '')+i.name
    def layer_selected(self,*_):
        if self.loading:return
        ids={row.data(Qt.ItemDataRole.UserRole) for row in self.layers.selectedItems()}
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier:
            removed=set(self.selected_ids())-ids
            ids-=set(comp.expand_selection(self.doc.items,removed))
        self.select_ids(ids)
    def refresh_properties(self,*_):
        if self.loading:return
        self.loading=True; ids=self.selected_ids();g=self.selected() if len(ids)==1 else None
        if self.doc==self.baseline:self.baseline_selection=ids
        self.effects_button.setEnabled(bool(g and g.model.kind=='art'));self.props.setEnabled(bool(g)); self.selection_label.setText(f'{len(ids)} objects selected' if len(ids)>1 else ('1 object selected' if ids else 'No selection'))
        for n in range(self.layers.count()):
            row=self.layers.item(n);key=row.data(Qt.ItemDataRole.UserRole);row.setSelected(key in ids)
            if key in self.graphics:row.setText(self.layer_label(self.graphics[key].model))
        if g:
            i=g.model;self.name.setText(i.name)
            for k,spin in self.fields.items():spin.setValue(getattr(i,k)/72 if k in ('x','y','w','h') else getattr(i,k))
            self.font.setCurrentFont(QFont(i.font));self.text.setPlainText(i.text);self.lock.setChecked(i.locked);self.fx.setChecked(i.flip_x);self.fy.setChecked(i.flip_y)
            self.font.setEnabled(i.kind=='text');self.text.setEnabled(i.kind=='text');self.fields['font_size'].setEnabled(i.kind=='text')
        self.loading=False
    def apply_properties(self,*_):
        if self.loading:return
        g=self.selected()
        if not g or len(self.selected_ids())!=1:return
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
        for row in self.layers.selectedItems():row.setText(self.layer_label(i))
        self.loading=False; self.record_edit("Edit text" if self.sender() is self.text else "Edit properties",("text",i.id) if self.sender() is self.text else None); self.canvas.viewport().update()
    def add_text(self):
        i=Item(text='New text',x=36,y=90); self.doc.items.append(i); self.rebuild(i.id); self.changed("Add text")
    def duplicate(self):
        items=self.selected_models()
        if items:
            copies=comp.clone_items(items)
            for i in copies:i.name+=' copy'
            comp.translate(copies,*comp.paste_delta(copies,self.doc.items,self.doc.width,self.doc.height,12));self.doc.items.extend(copies);self.rebuild([i.id for i in copies]);self.changed('Duplicate selection')
    def delete(self,label="Delete selection"):
        if not isinstance(label,str):label='Delete selection'
        items=self.selected_models()
        if items and not any(i.locked for i in items):
            ids={i.id for i in items};self.doc.items=[i for i in self.doc.items if i.id not in ids];self.rebuild();self.changed(label)
    def move_layer(self,direction):
        ids=set(self.selected_ids())
        if not ids:return
        seq=self.doc.items
        for n in (range(len(seq)-2,-1,-1) if direction>0 else range(1,len(seq))):
            m=n+direction
            if seq[n].id in ids and seq[m].id not in ids:seq[n],seq[m]=seq[m],seq[n]
        self.rebuild(ids);self.changed('Reorder selection')
    def edit_art_effects(self):
        g=self.selected()
        if not g or len(self.selected_ids())!=1 or g.model.kind!='art':return
        try:
            dialog=EffectsDialog(self.doc,g.model,self)
            if dialog.exec()==QDialog.DialogCode.Accepted:
                g.model.appearance=dialog.result_settings;g.update();self.changed('Edit artwork appearance')
        except Exception as e:self.error(e)
    def refresh_library(self,*_):
        if not hasattr(self,'local_list'):return
        current=self.local_list.currentItem();selected=current.data(Qt.ItemDataRole.UserRole)[0] if current else None
        self.local_list.clear();entries=list(self.library.entries());category=self.local_category.currentData() or ''
        categories=sorted({self.library_index.get(p).get('category','') for p,_ in entries}-{''},key=str.casefold)
        self.local_category.blockSignals(True);self.local_category.clear();self.local_category.addItem('All categories','')
        for c in categories:self.local_category.addItem(c,c)
        self.local_category.setCurrentIndex(max(0,self.local_category.findData(category)));self.local_category.blockSignals(False)
        tag=self.local_tag.currentData() or ''
        tags=sorted({t for p,_ in entries for t in self.library_index.get(p).get('tags',[])},key=str.casefold)
        self.local_tag.blockSignals(True);self.local_tag.clear();self.local_tag.addItem('All tags','')
        for t in tags:self.local_tag.addItem(t,t)
        self.local_tag.setCurrentIndex(max(0,self.local_tag.findData(tag)));self.local_tag.blockSignals(False)
        for path,meta,info in self.library_index.filtered(entries,self.local_filter.text(),self.local_category.currentData(),self.local_favorites.isChecked(),('name','recent','favorites')[self.local_sort.currentIndex()],tag=self.local_tag.currentData()):
            name=meta.get('name',path.stem);row=QListWidgetItem(('★ ' if info.get('favorite') else '')+name);row.setData(Qt.ItemDataRole.UserRole,(str(path),meta));row.setToolTip(str(meta.get('license',{}).get('title','User imported'))+'\n'+info.get('category','')+' • '+', '.join(info.get('tags',[])))
            try:row.setIcon(QIcon(self.preview_pixmap(path.read_bytes())))
            except (ValueError,OSError):pass
            self.add_tile(self.local_list,row)
            if selected==str(path):self.local_list.setCurrentItem(row)
    def toggle_favorite(self):
        row=self.local_list.currentItem()
        if row:
            path,_=row.data(Qt.ItemDataRole.UserRole)
            try:self.library_index.update(path,favorite=not self.library_index.get(path).get('favorite',False));self.refresh_library()
            except Exception as e:self.error(e)
    def edit_library_tags(self):
        row=self.local_list.currentItem()
        if not row:return
        path,_=row.data(Qt.ItemDataRole.UserRole);info=self.library_index.get(path);dialog=QDialog(self);dialog.setWindowTitle('Organize artwork');form=QFormLayout(dialog);category=QLineEdit(info.get('category',''));tags=QLineEdit(', '.join(info.get('tags',[])));form.addRow('Category',category);form.addRow('Tags (comma separated)',tags);buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);form.addRow(buttons);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
        entries=[self.library_index.get(p) for p,_ in self.library.entries()]
        known_categories=unique_names(e.get('category','') for e in entries)
        known_tags=unique_names(t for e in entries for t in e.get('tags',[]))
        attach_completion(category,known_categories);attach_completion(tags,known_tags,tags=True)
        tags.setPlaceholderText('Type a tag, choose a suggestion, then comma for another')
        if dialog.exec()==QDialog.DialogCode.Accepted:
            try:self.library_index.update(path,category=canonical_name(category.text(),known_categories),tags=unique_names(canonical_name(t,known_tags) for t in tags_from_text(tags.text())));self.refresh_library()
            except Exception as e:self.error(e)
    def add_asset(self,path,meta):
        path=Path(path); data=path.read_bytes(); staged=snapshot(self.doc); key=staged.add_asset(data,path.suffix,meta); aw,ah=Renderer(staged).dimensions(key)
        self.doc.assets[key]=staged.assets[key]; self.doc.metadata[key]=staged.metadata.get(key,{})
        scale=90/max(aw,ah); i=Item(kind='art',name=meta.get('name',path.stem),x=45,y=100,w=aw*scale,h=ah*scale,asset=key); self.doc.items.append(i); self.rebuild(i.id); self.changed("Add artwork"); self.library_index.used(path); self.refresh_library()
    def add_local(self):
        row=self.local_list.currentItem()
        if row:
            try:self.add_asset(*row.data(Qt.ItemDataRole.UserRole))
            except Exception as e:self.error(e)
    def import_art(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Import artwork','','Artwork (*.svg *.png *.jpg *.jpeg)')
        if paths:self.import_paths(paths)
    def import_paths(self,paths,position=None):
        staged=snapshot(self.doc);added=[];errors=[];warnings=[]
        for path in paths:
            try:
                p=Path(path)
                if p.stat().st_size>MAX_ASSET:raise ValueError('Artwork too large.')
                meta={'name':p.stem,'provider':'Local import'};data=p.read_bytes()
                if p.suffix.lower()=='.svg':data=validate_svg(data)
                key=staged.add_asset(data,p.suffix,meta);aw,ah=Renderer(staged).dimensions(key);scale=90/max(aw,ah)
                stored=self.library.store(data,p.suffix,meta)
                try:self.library_index.used(stored)
                except Exception as e:warnings.append(f'{p.name}: Imported, but its organization metadata could not be updated: {e}')
                w,h=aw*scale,ah*scale
                x,y=position or (45+w/2,100+h/2);offset=len(added)*7.2
                i=Item(kind='art',name=p.stem,x=max(0,min(staged.width-w,x-w/2+offset)),y=max(0,min(staged.height-h,y-h/2+offset)),w=w,h=h,asset=key)
                staged.items.append(i);added.append(i.id)
            except Exception as e:errors.append(f'{Path(path).name}: {e}')
        if added:self.doc=staged;self.rebuild(added);self.changed('Import artwork');self.refresh_library()
        if errors or warnings:self.error('\n'.join(errors+warnings))
    def start_job(self,fn,success,failure=None):
        for b in (self.search_btn,self.preview_btn,self.download_btn,self.source,self.style):b.setEnabled(False)
        job=Job(fn); self.jobs.add(job); self.job_callback=success; self.job_failure=failure
        self.update_paging()
        job.signals.success.connect(self.job_ok,Qt.ConnectionType.QueuedConnection)
        job.signals.failure.connect(self.job_fail,Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(job)
    def finish_job(self):
        self.jobs.clear()
        for b in (self.search_btn,self.preview_btn,self.download_btn,self.source):b.setEnabled(True)
        self.style.setEnabled(self.source.currentText()=='SVG Repo'); self.update_download_button(); self.update_paging()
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
    def search_matches_controls(self):
        session=self.search_session
        return bool(session and session.query==self.query.text().strip() and session.provider==self.source.currentText() and session.style==(self.style.currentData() if session.provider=='SVG Repo' else 'all'))
    def update_paging(self,*_):
        session=self.search_session
        self.more_btn.setEnabled(bool(session and session.has_more and session.page>0 and not self.jobs and self.search_matches_controls()))
        self.more_btn.setText('Retry page' if self.page_error else 'Load more')
    def result_scrolled(self,value):
        if not self.appending_results and value>0 and not self.jobs:
            self.page_timer.start(150)
    def maybe_load_more(self):
        bar=self.results.verticalScrollBar()
        if self.page_error or self.appending_results or self.tabs.currentIndex()!=1:return
        if bar.maximum()>0 and bar.value()>0 and bar.maximum()-bar.value()<=max(1,self.results.viewport().height()):
            self.load_more()
    def search_online(self):
        q=self.query.text().strip()
        if not q or self.jobs:return
        self.page_timer.stop(); self.thumb_queue.clear(); self.thumb_timer.stop(); self.thumb_failures.clear()
        provider=self.providers[self.source.currentText()]; style=self.style.currentData() if provider.name=='SVG Repo' else 'all'
        self.search_session=SearchSession(provider.name,q,style); self.page_error=False
        self.appending_results=True
        try:self.results.clear(); self.preview.setText('Searching…')
        finally:self.appending_results=False
        self.request_search_page()
    def load_more(self):
        session=self.search_session
        if not session or not session.page or not session.has_more or self.jobs or not self.search_matches_controls():return
        self.page_timer.stop(); self.page_error=False; self.request_search_page()
    def request_search_page(self):
        session=self.search_session; provider=self.providers[session.provider]; page=session.page+1
        self.result_count.setText(f'Loading page {page}…')
        self.statusBar().showMessage(f'Searching {provider.name} — page {page}…')
        def found(result):
            self.appending_results=True
            try:
                bar=self.results.verticalScrollBar(); old=bar.value(); fresh=session.append(result)
                for record in fresh:
                    row=QListWidgetItem(record['name']); row.setToolTip(record['name']+' — '+record['collection']); row.setData(Qt.ItemDataRole.UserRole,record)
                    key=self.result_key(record); cached=self.cache.get(key) or self.thumb_cache.get(key)
                    if cached:
                        try:row.setIcon(QIcon(self.preview_pixmap(cached[0])))
                        except ValueError:pass
                    elif key!=self.thumb_key:self.thumb_queue.append(record)
                    self.add_tile(self.results,row)
                self.results.doItemsLayout(); self.results.viewport().update()
                if page==1:
                    if fresh:self.results.setCurrentRow(0)
                    else:self.preview.setText('No results')
                else:bar.setValue(old)
                count=self.results.count(); suffix=' • more available' if session.has_more else (' • end' if provider.name=='SVG Repo' else '')
                self.result_count.setText(f'{count} results{suffix}')
                self.statusBar().showMessage(f'{count} results — thumbnails load progressively')
            finally:
                self.appending_results=False; self.update_paging(); self.thumb_timer.start(50)
        def failed(msg):
            self.page_error=True
            self.result_count.setText(f'{self.results.count()} results • page failed' if page>1 else 'Search failed')
            if page==1:self.preview.setText('Search failed — try Search again')
            self.statusBar().showMessage(msg); self.result_count.setToolTip(msg); self.update_paging()
        self.result_count.setToolTip('')
        self.start_job(lambda:provider.search_page(session.query,session.style,page,session.cursor),found,failed)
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
            previous=self.appending_results; self.appending_results=True
            try:self.results.doItemsLayout(); self.results.viewport().update()
            finally:self.appending_results=previous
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
    def save_template(self):
        path,_=QFileDialog.getSaveFileName(self,'Save template',str(self.template_dir/'Untitled.envlpt'),'Envelope Studio template (*.envlpt)')
        if not path:return
        if not path.lower().endswith('.envlpt'):path+='.envlpt'
        try:self.doc.save(path);self.statusBar().showMessage('Template saved — current document unchanged',4000)
        except Exception as e:self.error(e)
    def new_from_template(self):
        if self.jobs:self.error('Finish the artwork request before changing documents.');return
        dialog=TemplateDialog(self.template_dir,self)
        if dialog.exec()==QDialog.DialogCode.Accepted:self.load_template(dialog.path)
    def load_template(self,path):
        if not self.confirm_discard():return
        try:
            d=Document.load(path);renderer=Renderer(d)
            for i in d.items:
                if i.kind=='art':renderer.effective_asset(i)
            self.doc=d;self.path=None;self.rebuild();self.reset_history();self.undo.resetClean();self.history_clean_changed(False);self.update_title()
        except Exception as e:self.error(e)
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
        if Path(path).suffix.lower()=='.envlpt':return self.load_template(path)
        if not self.confirm_discard():return
        try:
            d=Document.load(path); renderer=Renderer(d)
            for i in d.items:
                if i.kind=='art':renderer.effective_asset(i)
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
        dialog=QDialog(self);dialog.setWindowTitle('Envelope size');form=QFormLayout(dialog);spins=[]
        preset=QComboBox();preset.addItem('Custom')
        for label,w,h in ENVELOPE_SIZES:preset.addItem(f'{label} ({w:.3f} × {h:.3f} in)')
        form.addRow('Standard size',preset)
        for name,value in [('Width (in)',self.doc.width),('Height (in)',self.doc.height)]:
            spin=QDoubleSpinBox();spin.setRange(.5,20);spin.setDecimals(3);spin.setValue(value/72);form.addRow(name,spin);spins.append(spin)
        def reflect(*_):
            index=match_size(spins[0].value(),spins[1].value())
            preset.blockSignals(True);preset.setCurrentIndex(0 if index is None else index+1);preset.blockSignals(False)
        def choose(index):
            if index==0:return
            _,w,h=ENVELOPE_SIZES[index-1]
            for spin,value in zip(spins,(w,h)):
                spin.blockSignals(True);spin.setValue(value);spin.blockSignals(False)
        reflect();preset.currentIndexChanged.connect(choose)
        for spin in spins:spin.valueChanged.connect(reflect)
        note=QLabel('Changing the page size preserves object positions and dimensions. Check the layout and printer support before printing.');note.setWordWrap(True);form.addRow(note)
        btn=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);btn.accepted.connect(dialog.accept);btn.rejected.connect(dialog.reject);form.addRow(btn)
        if dialog.exec():
            if preset.currentIndex():_,w,h=ENVELOPE_SIZES[preset.currentIndex()-1]
            else:w,h=[spin.value() for spin in spins]
            if (w*72,h*72)!=(self.doc.width,self.doc.height):
                self.doc.width,self.doc.height=w*72,h*72;self.rebuild();self.changed('Change envelope size')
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

    def batch_envelopes(self):
        dialog=BatchDialog(self.design_folder(),self)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:
            docs=[Document.load(path) for path in dialog.paths];first=docs[0]
            if any(abs(d.width-first.width)>.01 or abs(d.height-first.height)>.01 for d in docs):raise ValueError('All batch envelopes must have the same physical dimensions.')
            if dialog.mode=='pdf':
                folder=existing_folder(self.settings.value('last_pdf_folder',''),self.design_folder());path,_=QFileDialog.getSaveFileName(self,'Export batch PDF',str(Path(folder)/'envelopes.pdf'),'PDF (*.pdf)')
                if not path:return
                if not path.lower().endswith('.pdf'):path+='.pdf'
                batch_pdf(path,docs);self.settings.setValue('last_pdf_folder',str(Path(path).absolute().parent))
            else:
                if not QPrinterInfo.availablePrinterNames():raise ValueError('No printers are installed.')
                printer=QPrinter(QPrinter.PrinterMode.HighResolution);name=self.settings.value('printer_name','')
                if name in QPrinterInfo.availablePrinterNames():printer.setPrinterName(name)
                configure_printer(printer,first);print_dialog=QPrintDialog(printer,self)
                print_dialog.setOption(QAbstractPrintDialog.PrintDialogOption.PrintPageRange,False);print_dialog.setOption(QAbstractPrintDialog.PrintDialogOption.PrintSelection,False);print_dialog.setOption(QAbstractPrintDialog.PrintDialogOption.PrintCurrentPage,False)
                if print_dialog.exec()!=QDialog.DialogCode.Accepted:return
                profile=self.read_profile(printer.printerName());note=profile.loading_note or 'Load the envelopes in your printer.'
                if QMessageBox.question(self,'Batch printing',note+f'\n\nPrint {len(docs)} envelopes in the listed order (one copy per row)?')!=QMessageBox.StandardButton.Yes:return
                batch_output(printer,docs,profile)
            self.statusBar().showMessage(f'Batch output completed: {len(docs)} envelopes.',5000)
        except Exception as e:self.error(e)
