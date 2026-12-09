"""Modal appearance editing: original assets never modified; one undo on Apply."""
import copy, re
from PySide6.QtCore import Qt,QTimer,QRectF
from PySide6.QtGui import QColor,QPixmap,QPainter
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QComboBox,QSpinBox,QDoubleSpinBox,QPushButton,QDialogButtonBox,QColorDialog,QCheckBox,QScrollArea,QWidget,QSlider)
from .art_effects import DEFAULTS,discover_colors,normalized
from .render import Renderer

def linked_slider(spin, scale=1):
    """Keep exact numeric entry and a matching horizontal slider in sync."""
    slider=QSlider(Qt.Orientation.Horizontal)
    slider.setRange(round(spin.minimum()*scale),round(spin.maximum()*scale))
    slider.setSingleStep(max(1,round(spin.singleStep()*scale)))
    slider.setPageStep(max(1,(slider.maximum()-slider.minimum())//10))
    slider.setValue(round(spin.value()*scale))
    spin.valueChanged.connect(lambda value:slider.setValue(round(value*scale)))
    if scale==1:slider.valueChanged.connect(spin.setValue)
    else:slider.valueChanged.connect(lambda value:spin.setValue(value/scale))
    return slider

class EffectsDialog(QDialog):
    def __init__(self,doc,item,parent=None):
        super().__init__(parent);self.setWindowTitle('Artwork appearance — '+item.name);self.resize(620,690)
        self.doc=doc;self.item=copy.deepcopy(item);self.result_settings=None;self.controls={};self.sliders={};self.overrides={};self.swatches={};self.replacements=dict(item.appearance.get('colors',{}));self.svg=item.asset.endswith('.svg')
        outer=QVBoxLayout(self);self.preview=QLabel();self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter);self.preview.setMinimumHeight(190);outer.addWidget(self.preview)
        self.error=QLabel();self.error.setWordWrap(True);outer.addWidget(self.error)
        scroll=QScrollArea();scroll.setWidgetResizable(True);outer.addWidget(scroll,1);panel=QWidget();scroll.setWidget(panel);form=QFormLayout(panel)
        self.mode=QComboBox()
        for name,key in [('Original / custom colors','original'),('Grayscale','gray'),('Black and white (threshold)','threshold')]:self.mode.addItem(name,key)
        form.addRow('Rendering',self.mode);self.mode.currentIndexChanged.connect(self.schedule)
        for key,label,lo,hi in [('brightness','Brightness (%)',0,200),('contrast','Contrast (%)',0,200),('threshold','B&W threshold',0,255),('opacity','Object opacity (%)',0,100)]:
            spin=QSpinBox();spin.setRange(lo,hi);slider=linked_slider(spin);row=QHBoxLayout();row.addWidget(slider,1);row.addWidget(spin);form.addRow(label,row);self.controls[key]=spin;self.sliders[key]=slider;spin.valueChanged.connect(self.schedule)
        if self.svg:
            form.addRow(QLabel('Replace explicit SVG colors (original → new)'))
            for token in discover_colors(doc.assets[item.asset]):
                row=QHBoxLayout();label=QLabel(token);row.addWidget(label);sample=QLabel();sample.setFixedSize(18,18);original=self.css_color(token)
                if original.isValid():sample.setStyleSheet('background-color:'+original.name()+';border:1px solid #888;')
                row.addWidget(sample);b=QPushButton('Choose…');row.addWidget(b);reset=QPushButton('Reset');row.addWidget(reset)
                b.clicked.connect(lambda _=False,t=token:self.choose_replacement(t));reset.clicked.connect(lambda _=False,t=token:self.clear_replacement(t));self.swatches[token]=b;form.addRow(row)
            form.addRow(QLabel('Optional global overrides (may expose overlapping shapes)'))
            for key in ('fill','stroke'):
                row=QHBoxLayout();combo=QComboBox();combo.addItems(['Original','None','Custom']);row.addWidget(combo);b=QPushButton('#000000');row.addWidget(b);self.overrides[key]=(combo,b);form.addRow(key.title(),row);combo.currentIndexChanged.connect(self.schedule);b.clicked.connect(lambda _=False,k=key:self.choose_override(k))
            for key,label,maxv in [('stroke_width','Stroke width (SVG units)',100),('fill_opacity','Fill opacity (%)',100),('stroke_opacity','Stroke opacity (%)',100)]:
                row=QHBoxLayout();check=QCheckBox('Override');spin=QDoubleSpinBox();spin.setRange(0,maxv);spin.setDecimals(2);spin.setSingleStep(.1 if key=='stroke_width' else 1);slider=linked_slider(spin,100);row.addWidget(check);row.addWidget(slider,1);row.addWidget(spin);self.sliders[key]=slider;self.overrides[key]=(check,spin);form.addRow(label,row);check.toggled.connect(self.schedule);check.toggled.connect(slider.setEnabled);check.toggled.connect(spin.setEnabled);slider.setEnabled(False);spin.setEnabled(False);spin.valueChanged.connect(self.schedule)
            outline=QPushButton('Outline only (experimental)');outline.clicked.connect(self.outline);form.addRow(outline)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel|QDialogButtonBox.StandardButton.Reset);outer.addWidget(self.buttons)
        self.buttons.accepted.connect(self.commit);self.buttons.rejected.connect(self.reject);self.buttons.button(QDialogButtonBox.StandardButton.Reset).clicked.connect(lambda:self.set_values({}))
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.update_preview);self.set_values(item.appearance)
    def schedule(self,*_):
        if hasattr(self,'timer'):self.timer.start(120)
    @staticmethod
    def css_color(token):
        # QColor accepts named colors and RGB hex; CSS alpha hex stores alpha last.
        if re.fullmatch(r'#[0-9a-f]{8}',token):return QColor('#'+token[7:9]+token[1:7])
        if re.fullmatch(r'#[0-9a-f]{4}',token):return QColor('#'+token[4]*2+''.join(c*2 for c in token[1:4]))
        m=re.fullmatch(r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,[^)]*)?\s*\)',token)
        if m:return QColor(*(min(255,int(v)) for v in m.groups()))
        return QColor(token)
    @staticmethod
    def swatch(button,color):
        button.setText(color);button.setStyleSheet('background-color:'+color+'; color:'+('#fff' if QColor(color).lightness()<128 else '#111')+';')
    def set_values(self,settings):
        values={**DEFAULTS,**settings};self.mode.setCurrentIndex(self.mode.findData(values['mode']));self.replacements=dict(values['colors'])
        for k,s in self.controls.items():s.setValue(round(values[k]))
        for k,(control,widget) in self.overrides.items():
            v=values[k]
            if k in ('fill','stroke'):
                control.setCurrentIndex(0 if v is None else 1 if v=='none' else 2);self.swatch(widget,v if v and v!='none' else '#000000')
            else:control.setChecked(v is not None);widget.setValue(v if v is not None else (1 if k=='stroke_width' else 100))
        for k,b in self.swatches.items():
            c=self.replacements.get(k);b.setText('Choose…');b.setStyleSheet('')
            if c:self.swatch(b,c)
        self.schedule()
    def choose_replacement(self,token):
        c=QColorDialog.getColor(self.css_color(self.replacements.get(token,token)),self)
        if c.isValid():self.replacements[token]=c.name();self.swatch(self.swatches[token],c.name());self.schedule()
    def clear_replacement(self,token):
        self.replacements.pop(token,None);self.swatches[token].setText('Choose…');self.swatches[token].setStyleSheet('');self.schedule()
    def choose_override(self,key):
        combo,b=self.overrides[key];c=QColorDialog.getColor(QColor(b.text()),self)
        if c.isValid():self.swatch(b,c.name());combo.setCurrentIndex(2);self.schedule()
    def outline(self):
        self.overrides['fill'][0].setCurrentIndex(1);self.overrides['stroke'][0].setCurrentIndex(2);self.swatch(self.overrides['stroke'][1],'#000000');self.overrides['stroke_width'][0].setChecked(True);self.overrides['stroke_width'][1].setValue(1);self.schedule()
    def values(self):
        result={'mode':self.mode.currentData(),'colors':self.replacements,**{k:s.value() for k,s in self.controls.items()}}
        for k,(c,w) in self.overrides.items():
            result[k]=(None if c.currentIndex()==0 else 'none' if c.currentIndex()==1 else w.text()) if k in ('fill','stroke') else (w.value() if c.isChecked() else None)
        return normalized(result)
    def update_preview(self):
        try:
            self.item.appearance=self.values();pix=QPixmap(420,190);pix.fill(QColor('white'));p=QPainter(pix)
            try:
                p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform);scale=min(400/self.item.w,170/self.item.h);p.translate((420-self.item.w*scale)/2,(190-self.item.h*scale)/2);p.scale(scale,scale);Renderer(self.doc).draw_item(p,self.item)
            finally:p.end()
            self.preview.setPixmap(pix);self.error.setText('');return True
        except Exception as e:self.error.setText(str(e));return False
    def commit(self):
        if self.update_preview():self.result_settings=self.values();self.accept()
