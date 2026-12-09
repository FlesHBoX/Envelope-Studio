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

    def validate(self, asset_reader=None):
        if not all(isinstance(n, (int, float)) and 36 <= n <= 1440 and math.isfinite(n)
                   for n in (self.width, self.height)):
            raise ValueError('Invalid page dimensions.')
        if not isinstance(self.items, list):
            raise ValueError('Invalid object list.')
        if len(self.items) > 1000:
            raise ValueError('Too many objects.')
        if not isinstance(self.assets, dict) or not isinstance(self.metadata, dict):
            raise ValueError('Invalid document artwork data.')
        ids = set()
        from .art_effects import normalized
        for item in self.items:
            if not isinstance(item, Item):
                raise ValueError('Invalid document object.')
            if not all(isinstance(value, str) for value in (
                    item.id, item.kind, item.name, item.font, item.text, item.asset, item.group)):
                raise ValueError('Invalid document object.')
            if not item.id or item.id in ids:
                raise ValueError('Duplicate or invalid object IDs.')
            ids.add(item.id)
            if len(item.group) > 128:
                raise ValueError('Invalid group.')
            if item.kind not in ('text', 'art') or not all(
                    isinstance(n, (float, int)) and abs(n) <= 100000 and math.isfinite(n)
                    for n in (item.x, item.y, item.w, item.h, item.rotation, item.font_size)
            ) or min(item.w, item.h, item.font_size) <= 0:
                raise ValueError('Invalid object.')
            if not all(isinstance(value, bool) for value in (item.flip_x, item.flip_y, item.locked)):
                raise ValueError('Invalid object.')
            item.appearance = normalized(item.appearance)

        assets = {}
        active = dict.fromkeys(item.asset for item in self.items if item.kind == 'art')
        for key in active:
            if Path(key).name != key:
                raise ValueError('Invalid asset path.')
            suffix = Path(key).suffix.lower().lstrip('.')
            if suffix not in ('svg', 'png', 'jpg'):
                raise ValueError('Invalid asset path.')
            if asset_reader is not None:
                try:
                    self.assets[key] = asset_reader('assets/' + key)
                except KeyError as exc:
                    raise ValueError('Document references missing artwork.') from exc
            data = self.assets.get(key)
            if (not isinstance(data, bytes) or not data or len(data) > MAX_ASSET
                    or hashlib.sha256(data).hexdigest() + '.' + suffix != key):
                raise ValueError('Document references invalid or missing artwork.')
            assets[key] = data

        rows = [asdict(i) for i in self.items]
        grouped = any(i.group for i in self.items)
        edited = any(i.appearance for i in self.items)
        for row in rows:
            if not row['appearance']: row.pop('appearance')
        if not grouped:
            for row in rows: row.pop('group', None)
        manifest = dict(format_version=3 if edited else (2 if grouped else 1), width=self.width, height=self.height,
                        items=rows, metadata={k:v for k,v in self.metadata.items() if k in assets})
        try:
            document_data = json.dumps(manifest, indent=2, allow_nan=False).encode('utf-8')
        except (TypeError, ValueError) as exc:
            raise ValueError('Document data is not valid JSON.') from exc
        if len(document_data) + sum(map(len, assets.values())) > MAX_TOTAL:
            raise ValueError('Document is too large.')
        return document_data, assets

    def save(self, filename):
        path = Path(filename)
        document_data, assets = self.validate()
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix='.tmp'); os.close(fd)
        try:
            with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr('document.json', document_data)
                for key, data in assets.items(): z.writestr('assets/'+key, data)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    @classmethod
    def load(cls, filename):
        with zipfile.ZipFile(filename) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_TOTAL:
                raise ValueError('Document is too large.')
            m = json.loads(z.read('document.json'))
            if not isinstance(m, dict):
                raise ValueError('Invalid document manifest.')
            version = m.get('format_version')
            if type(version) is not int or version not in (1, 2, 3):
                raise ValueError('Unsupported document version.')
            try:
                d = cls(float(m['width']), float(m['height']), metadata=m.get('metadata', {}))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError('Invalid page dimensions.') from exc
            rows = m.get('items')
            if not isinstance(rows, list):
                raise ValueError('Invalid object list.')
            try:
                for row in rows:
                    if not isinstance(row, dict):
                        raise ValueError('Invalid document object.')
                    d.items.append(Item(**row))
            except TypeError as exc:
                raise ValueError('Invalid document object.') from exc
            d.validate(lambda name: z.read(name))
            d.metadata = {key: value for key, value in d.metadata.items() if key in d.assets}
            return d
