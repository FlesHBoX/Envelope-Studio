"""Online provider and content-addressed local cache (no document data sent)."""
from pathlib import Path
import hashlib, json, re
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from .model import MAX_ASSET

BASE = 'https://api.iconify.design'
ID = re.compile(r'^[a-z0-9-]+:[a-z0-9-]+$')

def fetch(url, limit=MAX_ASSET):
    req = Request(url, headers={'User-Agent':'EnvelopeStudio/0.1'})
    with urlopen(req, timeout=15) as response:
        data = response.read(limit+1)
    if len(data)>limit: raise ValueError('Download exceeds size limit.')
    return data

def validate_svg(data):
    # Restrict imported SVG to static, self-contained markup. QtSvg is not a browser.
    if re.search(br'<!\s*(DOCTYPE|ENTITY)', data, re.I): raise ValueError('SVG DTDs are not supported.')
    root = ET.fromstring(data)
    if root.tag.split('}')[-1] != 'svg': raise ValueError('Not an SVG file.')
    for el in root.iter():
        if el.tag.split('}')[-1].lower() in ('script','foreignobject','style','image','animate','animatetransform','set'):
            raise ValueError('Only static, self-contained SVG artwork is supported.')
        for attr,val in el.attrib.items():
            name=attr.split('}')[-1].lower()
            if name.startswith('on') or (name=='href' and not val.startswith('#')) or any(not ref.strip().strip(chr(34)+chr(39)).startswith('#') for ref in re.findall(r'url\s*\(([^)]*)\)',val,re.I)):
                raise ValueError('External SVG references are not supported.')
    return data

class IconifyProvider:
    name='Iconify'
    def search(self, query):
        data=json.loads(fetch(BASE+'/search?'+urlencode({'query':query,'limit':64}), 2*1024*1024))
        results=[]
        for id in data.get('icons',[]):
            if not ID.fullmatch(id): continue
            prefix,name=id.split(':')
            info=data.get('collections',{}).get(prefix,{})
            license=info.get('license',{})
            # Only offer results with documented licenses.
            if not license.get('title') or not license.get('url'): continue
            results.append(dict(id=id,name=name.replace('-',' '),provider=self.name,
                collection=info.get('name',prefix),author=info.get('author',{}),license=license,
                source=f'https://icon-sets.iconify.design/{prefix}/{name}/'))
        return results
    def download(self, result):
        id=result['id']
        if not ID.fullmatch(id): raise ValueError('Invalid icon ID.')
        prefix,name=id.split(':')
        data=fetch(f'{BASE}/{prefix}/{name}.svg?color=%23000000')
        return validate_svg(data)

class Library:
    def __init__(self, path):
        self.path=Path(path); self.path.mkdir(parents=True,exist_ok=True)
    def store(self,data,suffix,meta):
        suffix=suffix.lower().lstrip('.')
        if suffix=='jpeg': suffix='jpg'
        if suffix not in ('svg','png','jpg') or not data or len(data)>MAX_ASSET: raise ValueError('Unsupported artwork.')
        if suffix=='svg': validate_svg(data)
        key=hashlib.sha256(data).hexdigest()+'.'+suffix
        path=self.path/key
        path.write_bytes(data)
        path.with_suffix(path.suffix+'.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
        return path
    def entries(self):
        for p in sorted(self.path.glob('*.json')):
            try:
                asset=p.with_suffix('')
                if asset.is_file(): yield asset,json.loads(p.read_text(encoding='utf-8'))
            except (ValueError,OSError): continue
