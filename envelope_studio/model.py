"""Document storage; all coordinates are physical points (72 points/inch)."""
from dataclasses import dataclass, field, asdict
from pathlib import Path
import hashlib
import json
import math
import os
import tempfile
import uuid
import zipfile

PT = 72
MAX_ASSET = 12 * 1024 * 1024
MAX_TOTAL = 80 * 1024 * 1024

@dataclass
class Item:
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    kind: str = 'text'
    name: str = 'Text'
    x: float = 24
    y: float = 24
    w: float = 144
    h: float = 72
    rotation: float = 0
    flip_x: bool = False
    flip_y: bool = False
    locked: bool = False
    text: str = ''
    font: str = 'Courier New'
    font_size: float = 10
    asset: str = ''
    group: str = ''
    appearance: dict = field(default_factory=dict)

@dataclass
class Document:
    width: float = 684
    height: float = 297
    items: list[Item] = field(default_factory=list)
    assets: dict[str, bytes] = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)

    @classmethod
    def blank(cls):
        return cls(items=[
            Item(name='Return address', x=22, y=20, w=230, h=55, text='Your name\nStreet address\nCity, State ZIP'),
            Item(name='Recipient address', x=290, y=151, w=365, h=100, text='Recipient name\nHousing unit (optional)\nFacility or company\nStreet or PO Box\nCity, State ZIP')])

    def add_asset(self, data, suffix, meta=None):
        suffix = suffix.lower().lstrip('.')
        if suffix == 'jpeg': suffix = 'jpg'
        if suffix not in ('svg', 'png', 'jpg') or not data or len(data) > MAX_ASSET:
            raise ValueError('Unsupported or oversized artwork.')
        key = hashlib.sha256(data).hexdigest() + '.' + suffix
        self.assets[key] = data
        if meta: self.metadata[key] = meta
        return key

    def save(self, filename):
        path = Path(filename)
        active = {i.asset for i in self.items if i.kind == 'art'}
        grouped = any(i.group for i in self.items)
        rows = [asdict(i) for i in self.items]
        edited = any(i.appearance for i in self.items)
        for row in rows:
            if not row['appearance']: row.pop('appearance')
        if not grouped:
            for row in rows: row.pop('group', None)
        manifest = dict(format_version=3 if edited else (2 if grouped else 1), width=self.width, height=self.height,
                        items=rows,
                        metadata={k:v for k,v in self.metadata.items() if k in active})
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix='.tmp'); os.close(fd)
        try:
            with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr('document.json', json.dumps(manifest, indent=2))
                for key in active: z.writestr('assets/'+key, self.assets[key])
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    @classmethod
    def load(cls, filename):
        with zipfile.ZipFile(filename) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_TOTAL:
                raise ValueError('Document is too large.')
            m = json.loads(z.read('document.json'))
            if m.get('format_version') not in (1,2,3): raise ValueError('Unsupported document version.')
            d = cls(float(m['width']), float(m['height']))
            if not all(math.isfinite(n) and 36 <= n <= 1440 for n in (d.width,d.height)):
                raise ValueError('Invalid page dimensions.')
            if len(m['items']) > 1000: raise ValueError('Too many objects.')
            for row in m['items']:
                i = Item(**row)
                from .art_effects import normalized
                i.appearance = normalized(i.appearance)
                if not isinstance(i.group,str) or len(i.group)>128: raise ValueError('Invalid group.')
                if i.kind not in ('text','art') or not all(isinstance(n,(float,int)) and math.isfinite(n) and abs(n)<=100000 for n in (i.x,i.y,i.w,i.h,i.rotation,i.font_size)) or min(i.w,i.h,i.font_size)<=0:
                    raise ValueError('Invalid object.')
                if i.kind == 'art':
                    key = i.asset
                    if Path(key).name != key: raise ValueError('Invalid asset path.')
                    data = z.read('assets/'+key)
                    if d.add_asset(data, Path(key).suffix, m.get('metadata',{}).get(key)) != key:
                        raise ValueError('Asset checksum mismatch.')
                d.items.append(i)
            if len({i.id for i in d.items}) != len(d.items): raise ValueError('Duplicate object IDs.')
            return d
