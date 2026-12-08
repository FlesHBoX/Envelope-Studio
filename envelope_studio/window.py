from dataclasses import asdict
from pathlib import Path
import copy, json, uuid
from PySide6.QtCore import Qt, QRectF, QPointF, QSettings, QStandardPaths, QObject, Signal, Slot, QRunnable, QThreadPool, QUrl
from PySide6.QtGui import QAction, QColor, QPen, QBrush, QTransform, QPainter, QDesktopServices, QPixmap, QIcon
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QGraphicsView,QGraphicsScene,QGraphicsItem,QGraphicsRectItem,QFileDialog,QMessageBox,QInputDialog,QDialog,QDialogButtonBox,QDoubleSpinBox,QSpinBox,QComboBox,QCheckBox,QLineEdit,QPlainTextEdit,QLabel,QPushButton,QListWidget,QListWidgetItem,QSplitter,QTabWidget,QAbstractItemView,QApplication)
from PySide6.QtPrintSupport import QPrinter,QPrinterInfo,QPrintDialog
from .model import Document, Item, PT, MAX_ASSET
from .artwork import Library, IconifyProvider
from .render import Renderer, Profile, configure_printer, output, export_pdf, verify_page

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
        if changed:self.changed()

class Canvas(QGraphicsView):
    def __init__(self,scene):
        super().__init__(scene); self.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform|QPainter.RenderHint.TextAntialiasing)
        self.setBackgroundBrush(QColor('#e0e4e9')); self.setMinimumSize(460,260)
    def fit(self): self.fitInView(self.scene().sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
    def resizeEvent(self,e): super().resizeEvent(e); self.fit()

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
        self.library=Library(root/'artwork'); self.provider=IconifyProvider(); self.jobs=set(); self.guide_items=[]
        self.profile=self.read_profile(); self.scene=QGraphicsScene(self); self.canvas=Canvas(self.scene)
        self.scene.selectionChanged.connect(self.refresh_properties)
        self.build_ui(); self.build_menu(); self.rebuild(); self.refresh_library(); self.update_title()
        self.statusBar().showMessage('Ready — select an object to edit; drag to move. Dimensions are in inches.')
    def button(self,text,fn,layout):
        b=QPushButton(text); b.clicked.connect(fn); layout.addWidget(b); return b
    def build_ui(self):
        split=QSplitter(); self.setCentralWidget(split)
        left=QWidget(); ll=QVBoxLayout(left); ll.addWidget(QLabel('ARTWORK LIBRARY'))
        self.tabs=QTabWidget(); ll.addWidget(self.tabs)
        local=QWidget(); l=QVBoxLayout(local); self.local_filter=QLineEdit(); self.local_filter.setPlaceholderText('Filter local artwork'); l.addWidget(self.local_filter); self.local_filter.textChanged.connect(self.refresh_library)
        self.local_list=QListWidget(); l.addWidget(self.local_list); self.local_list.itemDoubleClicked.connect(lambda _:self.add_local())
        self.button('Add selected to envelope',self.add_local,l); self.button('Import SVG / PNG / JPEG',self.import_art,l); self.button('Open library folder',lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.library.path))),l)
        self.tabs.addTab(local,'Local')
        online=QWidget(); o=QVBoxLayout(online); self.query=QLineEdit(); self.query.setPlaceholderText('Try snake, cat, flower...'); o.addWidget(self.query)
        self.search_btn=self.button('Search Iconify',self.search_online,o); self.query.returnPressed.connect(self.search_online)
        self.results=QListWidget(); o.addWidget(self.results); self.results.currentItemChanged.connect(self.show_license)
        self.license=QLabel('Open-source icon sets. Licenses vary.'); self.license.setWordWrap(True); self.license.setOpenExternalLinks(True); o.addWidget(self.license)
        self.preview=QLabel('Preview'); self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter); self.preview.setFixedHeight(85); o.addWidget(self.preview)
        self.preview_btn=self.button('Preview selected',lambda:self.fetch_online(False),o); self.download_btn=self.button('Download & add',lambda:self.fetch_online(True),o)
        self.tabs.addTab(online,'Online'); split.addWidget(left)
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
        self.font=QLineEdit(); f.addRow('Font family',self.font); self.text=QPlainTextEdit(); self.text.setMaximumHeight(100); f.addRow('Text',self.text)
        self.lock=QCheckBox('Lock movement'); self.fx=QCheckBox('Flip horizontally'); self.fy=QCheckBox('Flip vertically'); self.keep=QCheckBox('Keep aspect ratio'); self.keep.setChecked(True)
        for x in (self.lock,self.fx,self.fy,self.keep): f.addRow(x)
        self.name.editingFinished.connect(self.apply_properties); self.font.editingFinished.connect(self.apply_properties); self.text.textChanged.connect(self.apply_properties)
        for x in (self.lock,self.fx,self.fy): x.toggled.connect(self.apply_properties)
        split.addWidget(right); split.setSizes([255,720,300]); split.setStretchFactor(1,1)
    def action(self,menu,name,fn,shortcut=None):
        a=QAction(name,self); a.triggered.connect(fn); menu.addAction(a)
        if shortcut:a.setShortcut(shortcut)
    def build_menu(self):
        file=self.menuBar().addMenu('&File'); self.action(file,'New',self.new,'Ctrl+N'); self.action(file,'Open…',self.open_dialog,'Ctrl+O'); self.action(file,'Save',self.save,'Ctrl+S'); self.action(file,'Save as…',lambda:self.save(True),'Ctrl+Shift+S'); file.addSeparator(); self.action(file,'Print…',lambda:self.print_document(False),'Ctrl+P'); self.action(file,'Export PDF…',lambda:self.pdf(False)); self.action(file,'Print calibration…',lambda:self.print_document(True)); self.action(file,'Export calibration PDF…',lambda:self.pdf(True)); file.addSeparator(); self.action(file,'Exit',self.close)
        settings=self.menuBar().addMenu('&Settings'); self.action(settings,'Printer profile…',self.edit_profile); self.action(settings,'Envelope size…',self.edit_size)
    def read_profile(self,name=None):
        name=name or self.settings.value('printer_name','')
        try:return Profile(**json.loads(self.settings.value('profiles/'+str(name),'{}')))
        except (ValueError,TypeError):return Profile()
    def update_title(self): self.setWindowTitle(f'{Path(self.path).name if self.path else "Untitled"}{" *" if self.dirty else ""} — Envelope Studio')
    def changed(self): self.dirty=True; self.update_title(); self.refresh_properties()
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
        self.loading=False; self.draw_guides(); self.refresh_properties(); self.canvas.fit()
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
        self.loading=True; g=self.selected(); self.props.setEnabled(bool(g))
        if g:
            i=g.model; self.name.setText(i.name)
            for k,s in self.fields.items():s.setValue(getattr(i,k)/72 if k in ('x','y','w','h') else getattr(i,k))
            self.font.setText(i.font); self.text.setPlainText(i.text); self.lock.setChecked(i.locked); self.fx.setChecked(i.flip_x); self.fy.setChecked(i.flip_y)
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
        i.name=self.name.text() or 'Object'; i.font=self.font.text() or 'Courier New'; i.text=self.text.toPlainText(); i.locked=self.lock.isChecked(); i.flip_x=self.fx.isChecked(); i.flip_y=self.fy.isChecked(); g.sync()
        row=self.layers.currentItem()
        if row:row.setText(('🔒 ' if i.locked else '')+i.name)
        self.loading=False; self.dirty=True; self.update_title()
    def add_text(self):
        i=Item(text='New text',x=36,y=90); self.doc.items.append(i); self.rebuild(i.id); self.changed()
    def duplicate(self):
        g=self.selected()
        if g:
            i=copy.deepcopy(g.model); i.id=uuid.uuid4().hex; i.name+=' copy'; i.x+=12;i.y+=12;i.locked=False; self.doc.items.append(i); self.rebuild(i.id); self.changed()
    def delete(self):
        g=self.selected()
        if g and not g.model.locked:self.doc.items.remove(g.model); self.rebuild(); self.changed()
    def move_layer(self,direction):
        g=self.selected()
        if g:
            n=self.doc.items.index(g.model); m=n+direction
            if 0<=m<len(self.doc.items):self.doc.items[n],self.doc.items[m]=self.doc.items[m],self.doc.items[n]; self.rebuild(g.model.id); self.changed()
    def refresh_library(self,*_):
        self.local_list.clear(); q=self.local_filter.text().lower()
        for path,meta in self.library.entries():
            name=meta.get('name',path.stem)
            if q and q not in (name+' '+meta.get('collection','')).lower():continue
            row=QListWidgetItem(name); row.setData(Qt.ItemDataRole.UserRole,(str(path),meta)); row.setToolTip(str(meta.get('license',{}).get('title','User imported')))
            pix=QPixmap(str(path));
            if not pix.isNull():row.setIcon(QIcon(pix))
            self.local_list.addItem(row)
    def add_asset(self,path,meta):
        path=Path(path); data=path.read_bytes(); key=self.doc.add_asset(data,path.suffix,meta); aw,ah=self.renderer.dimensions(key)
        scale=90/max(aw,ah); i=Item(kind='art',name=meta.get('name',path.stem),x=45,y=100,w=aw*scale,h=ah*scale,asset=key); self.doc.items.append(i); self.rebuild(i.id); self.changed()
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
                meta={'name':p.stem,'provider':'Local import'}; saved=self.library.store(p.read_bytes(),p.suffix,meta); self.refresh_library(); self.add_asset(saved,meta)
            except Exception as e:self.error(e)
    def start_job(self,fn,success):
        for b in (self.search_btn,self.preview_btn,self.download_btn):b.setEnabled(False)
        job=Job(fn); self.jobs.add(job); self.job_callback=success
        job.signals.success.connect(self.job_ok,Qt.ConnectionType.QueuedConnection)
        job.signals.failure.connect(self.job_fail,Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(job)
    def finish_job(self):
        self.jobs.clear()
        for b in (self.search_btn,self.preview_btn,self.download_btn):b.setEnabled(True)
    @Slot(object)
    def job_ok(self,value):
        callback=self.job_callback; self.finish_job()
        try:callback(value)
        except Exception as e:self.error(e)
    @Slot(str)
    def job_fail(self,msg):self.finish_job(); self.error(msg)
    def search_online(self):
        q=self.query.text().strip()
        if not q or self.jobs:return
        self.statusBar().showMessage('Searching Iconify…')
        def found(results):
            self.results.clear(); self.preview.clear()
            for result in results:
                row=QListWidgetItem(result['name']+'  ·  '+result['collection']); row.setData(Qt.ItemDataRole.UserRole,result); self.results.addItem(row)
            if results:self.results.setCurrentRow(0)
            self.statusBar().showMessage(f'{len(results)} results (first page)')
        self.start_job(lambda:self.provider.search(q),found)
    def show_license(self,row,*_):
        import html
        self.preview.setText('Preview')
        if not row:return
        m=row.data(Qt.ItemDataRole.UserRole); lic=m['license']; self.license.setText(f'{html.escape(m["collection"])} · <a href="{html.escape(lic["url"],quote=True)}">{html.escape(lic["title"])}</a><br><a href="{html.escape(m["source"],quote=True)}">View original</a>')
    def fetch_online(self,add):
        row=self.results.currentItem()
        if not row or self.jobs:return
        result=row.data(Qt.ItemDataRole.UserRole)
        def complete(data):
            if add:
                path=self.library.store(data,'svg',result); self.refresh_library(); self.add_asset(path,result); self.statusBar().showMessage('Artwork saved locally and embedded in design.')
            else:
                from PySide6.QtCore import QByteArray
                from PySide6.QtSvg import QSvgRenderer
                svg=QSvgRenderer(QByteArray(data)); pix=QPixmap(80,80); pix.fill(QColor('white')); p=QPainter(pix); svg.render(p,QRectF(4,4,72,72)); p.end()
                current=self.results.currentItem()
                if current and current.data(Qt.ItemDataRole.UserRole)['id']==result['id']:self.preview.setPixmap(pix)
        self.start_job(lambda:self.provider.download(result),complete)
    def error(self,e): QMessageBox.warning(self,'Envelope Studio',str(e))
    def confirm_discard(self):
        if not self.dirty:return True
        b=QMessageBox.question(self,'Unsaved design','Save changes first?',QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel)
        return b==QMessageBox.StandardButton.Discard or (b==QMessageBox.StandardButton.Save and self.save())
    def new(self):
        if self.jobs:self.error("Finish the artwork request before changing documents.");return
        if self.confirm_discard():self.doc=Document.blank(); self.path=None; self.dirty=False; self.rebuild(); self.update_title()
    def open_dialog(self):
        path,_=QFileDialog.getOpenFileName(self,'Open envelope','','Envelope Studio (*.envlp)')
        if path:self.open_file(path)
    def open_file(self,path):
        if self.jobs:self.error("Finish the artwork request before changing documents.");return
        if not self.confirm_discard():return
        try:
            d=Document.load(path); renderer=Renderer(d)
            for i in d.items:
                if i.kind=='art':renderer.asset(i.asset)
            self.doc=d; self.path=str(path); self.dirty=False; self.rebuild(); self.update_title()
        except Exception as e:self.error(e)
    def save(self,as_new=False):
        path=self.path
        if not path or as_new:path,_=QFileDialog.getSaveFileName(self,'Save envelope',path or 'Untitled.envlp','Envelope Studio (*.envlp)')
        if not path:return False
        if not path.lower().endswith('.envlp'):path+='.envlp'
        try:self.doc.save(path); self.path=path; self.dirty=False; self.update_title(); return True
        except Exception as e:self.error(e); return False
    def closeEvent(self,event):
        if self.jobs:
            self.error("An artwork request is in progress. Close again when it finishes."); event.ignore(); return
        if self.confirm_discard():event.accept()
        else:event.ignore()
    def edit_size(self):
        dialog=QDialog(self); dialog.setWindowTitle('Envelope size'); form=QFormLayout(dialog); spins=[]
        for name,value in [('Width (in)',self.doc.width),('Height (in)',self.doc.height)]:
            s=QDoubleSpinBox(); s.setRange(2,15);s.setDecimals(3);s.setValue(value/72);form.addRow(name,s);spins.append(s)
        btn=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);btn.accepted.connect(dialog.accept);btn.rejected.connect(dialog.reject);form.addRow(btn)
        if dialog.exec():self.doc.width,self.doc.height=[s.value()*72 for s in spins];self.rebuild();self.changed()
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
        note=QLabel('Margins are manual guide values, not driver settings. Corrections are measured along the physical output page axes. Use a calibration print to confirm.');note.setWordWrap(True);form.addRow(note)
        btn=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);btn.accepted.connect(dialog.accept);btn.rejected.connect(dialog.reject);form.addRow(btn)
        if dialog.exec():
            self.profile=Profile(rotation=int(rot.currentText()),raster=[0,300,600][raster.currentIndex()],loading_note=feed.text(),**{k:s.value()*72 for k,s in spins.items()});name=printers.currentText();self.settings.setValue('printer_name',name);self.settings.setValue('profiles/'+name,json.dumps(asdict(self.profile)));self.draw_guides()
    def print_document(self,calibration=False):
        try:
            if not QPrinterInfo.availablePrinterNames():raise ValueError('No printers are installed.')
            printer=QPrinter(QPrinter.PrinterMode.HighResolution);name=self.settings.value('printer_name','')
            if name in QPrinterInfo.availablePrinterNames():printer.setPrinterName(name)
            configure_printer(printer,self.doc);dialog=QPrintDialog(printer,self)
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            verify_page(printer,self.doc)
            profile=self.read_profile(printer.printerName())
            if profile.loading_note and QMessageBox.question(self,'Load envelope',profile.loading_note+'\n\nReady to print?',QMessageBox.StandardButton.Ok|QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Ok:return
            output(printer,self.doc,profile,calibration)
            self.statusBar().showMessage('Print job submitted; verify physical output.')
        except Exception as e:self.error(e)
    def pdf(self,calibration=False):
        path,_=QFileDialog.getSaveFileName(self,'Export PDF','calibration.pdf' if calibration else 'envelope.pdf','PDF (*.pdf)')
        if not path:return
        if not path.lower().endswith('.pdf'):path+='.pdf'
        try:export_pdf(path,self.doc,Profile(),calibration);self.statusBar().showMessage('PDF exported at actual design size; printer corrections not applied.')
        except Exception as e:self.error(e)
