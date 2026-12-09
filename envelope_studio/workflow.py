"""Template gallery and ordered batch dialog."""
from pathlib import Path
from PySide6.QtCore import Qt,QRectF,QSize
from PySide6.QtGui import QPixmap,QPainter,QColor,QIcon
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QListWidget,QListWidgetItem,QDialogButtonBox,QPushButton,QFileDialog,QMessageBox,QListView)
from .model import Document
from .template_files import import_template
from .render import Renderer

def template_preview(doc):
    pix=QPixmap(200,100);pix.fill(QColor('white'));p=QPainter(pix)
    try:
        scale=min(196/doc.width,96/doc.height);p.translate((200-doc.width*scale)/2,(100-doc.height*scale)/2);p.scale(scale,scale);Renderer(doc).draw(p)
    finally:p.end()
    return QIcon(pix)

class TemplateDialog(QDialog):
    def __init__(self,folder,parent=None):
        super().__init__(parent);self.folder=Path(folder);self.path=None;self.setWindowTitle('Templates');self.resize(690,450)
        layout=QVBoxLayout(self);layout.addWidget(QLabel(str(folder)));self.list=QListWidget();self.list.setViewMode(QListView.ViewMode.IconMode);self.list.setResizeMode(QListView.ResizeMode.Adjust);self.list.setIconSize(QSize(200,100));self.list.setGridSize(QSize(215,135));self.list.setMovement(QListView.Movement.Static);layout.addWidget(self.list)
        row=QHBoxLayout();layout.addLayout(row)
        for text,fn in [('Browse elsewhere…',self.browse),('Rename…',self.rename),('Delete…',self.delete)]:
            b=QPushButton(text);b.clicked.connect(fn);row.addWidget(b)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Open|QDialogButtonBox.StandardButton.Cancel);layout.addWidget(self.buttons);self.buttons.accepted.connect(self.choose);self.buttons.rejected.connect(self.reject);self.list.itemDoubleClicked.connect(lambda _:self.choose());self.refresh()
    def refresh(self):
        self.list.clear()
        for path in sorted(self.folder.glob('*.envlpt')):
            row=QListWidgetItem(path.stem);row.setData(Qt.ItemDataRole.UserRole,str(path))
            try:row.setIcon(template_preview(Document.load(path)))
            except Exception as e:row.setToolTip(str(e))
            self.list.addItem(row)
    def selected(self):
        row=self.list.currentItem();return Path(row.data(Qt.ItemDataRole.UserRole)) if row else None
    def choose(self):
        path=self.selected()
        if path:self.path=str(path);self.accept()
    def browse(self):
        path,_=QFileDialog.getOpenFileName(self,'Choose template',str(self.folder),'Envelope Studio (*.envlpt *.envlp)')
        if not path:return
        try:
            Document.load(path)
            source=Path(path)
            if source.parent.resolve()!=self.folder.resolve() or source.suffix.lower()!='.envlpt':
                choice=QMessageBox.question(self,'Import template','Copy this template into your local template gallery? The original file will remain unchanged.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Yes)
                if choice==QMessageBox.StandardButton.Cancel:return
                if choice==QMessageBox.StandardButton.Yes:path=str(import_template(source,self.folder))
            self.path=path;self.accept()
        except Exception as exc:QMessageBox.warning(self,'Templates',str(exc))
    def rename(self):
        from PySide6.QtWidgets import QInputDialog
        path=self.selected()
        if not path:return
        name,ok=QInputDialog.getText(self,'Rename template','Name',text=path.stem)
        if not ok or not name.strip():return
        target=path.with_name(name.strip()+'.envlpt') if '/' not in name and '\\' not in name else None
        try:
            if target is None or target.exists():raise ValueError('Invalid name or template already exists.')
            path.rename(target);self.refresh()
        except Exception as e:QMessageBox.warning(self,'Templates',str(e))
    def delete(self):
        path=self.selected()
        if path and QMessageBox.question(self,'Delete template',f'Delete {path.name}? Existing envelopes are unchanged.')==QMessageBox.StandardButton.Yes:
            try:path.unlink();self.refresh()
            except OSError as e:QMessageBox.warning(self,'Templates',str(e))

class BatchDialog(QDialog):
    def __init__(self,folder,parent=None,initial_paths=()):
        super().__init__(parent);self.folder=folder;self.mode=None;self.paths=[];self.setWindowTitle('Batch envelopes');self.resize(540,390)
        layout=QVBoxLayout(self);layout.addWidget(QLabel('Choose saved envelopes of the same size. One envelope per row, in print order. Add a file twice for two copies.'))
        self.list=QListWidget();self.list.addItems([str(p) for p in initial_paths]);layout.addWidget(self.list);row=QHBoxLayout();layout.addLayout(row)
        for text,fn in [('Add files…',self.add),('Remove',self.remove),('Up',lambda:self.move(-1)),('Down',lambda:self.move(1))]:
            b=QPushButton(text);b.clicked.connect(fn);row.addWidget(b)
        row=QHBoxLayout();layout.addLayout(row)
        for text,fn in [('Print…',lambda:self.finish('print')),('Export batch PDF…',lambda:self.finish('pdf')),('Cancel',self.reject)]:
            b=QPushButton(text);b.clicked.connect(fn);row.addWidget(b)
    def add(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Add envelopes',self.folder,'Envelope Studio (*.envlp)')
        for path in paths:self.list.addItem(path)
    def remove(self):
        if self.list.currentRow()>=0:self.list.takeItem(self.list.currentRow())
    def move(self,delta):
        n=self.list.currentRow()
        if n>=0 and 0<=n+delta<self.list.count():self.list.insertItem(n+delta,self.list.takeItem(n));self.list.setCurrentRow(n+delta)
    def finish(self,mode):
        self.paths=[self.list.item(n).text() for n in range(self.list.count())]
        if self.paths:self.mode=mode;self.accept()
