import json, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from envelope_studio.model import Document, Item
from envelope_studio.artwork import Library, IconifyProvider, validate_svg
SVG=b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M2 2 L22 22" stroke="black"/></svg>'
class CoreTests(unittest.TestCase):
    def test_document_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            d=Document.blank(); meta={'name':'test','license':{'title':'CC0'}}; key=d.add_asset(SVG,'svg',meta)
            d.items.append(Item(kind='art',asset=key,x=31.25,rotation=180,flip_x=True)); d.add_asset(b'unused','png')
            p=Path(td)/'design.envlp'; d.save(p); out=Document.load(p)
            self.assertEqual((out.width,out.height),(684,297)); self.assertEqual(out.items,d.items); self.assertEqual(out.assets,{key:SVG});self.assertEqual(out.metadata[key],meta)
    def test_svg_validation(self):
        self.assertEqual(validate_svg(SVG),SVG)
        self.assertTrue(validate_svg(b'<svg><path fill="url(#gradient)"/></svg>'))
        for bad in (b'<svg><script/></svg>',b'<svg><use href="https://example.com/a"/></svg>',b'<svg><path fill="url(https://example.com/a)"/></svg>',b'<!DOCTYPE svg><svg/>'):
            with self.assertRaises(ValueError):validate_svg(bad)
    def test_library(self):
        with tempfile.TemporaryDirectory() as td:
            lib=Library(td); p=lib.store(SVG,'svg',{'name':'Snake'})
            self.assertEqual(list(lib.entries()),[(p,{'name':'Snake'})]); self.assertEqual(lib.store(SVG,'svg',{'name':'Snake'}),p)
    def test_provider_mock(self):
        payload={'icons':['mdi:snake','no:license'],'collections':{'mdi':{'name':'Material Design','license':{'title':'Apache 2.0','url':'https://example.com/license'}}}}
        with patch('envelope_studio.artwork.fetch',return_value=json.dumps(payload).encode()) as fn:
            items=IconifyProvider().search('snake & cat'); self.assertEqual(len(items),1); self.assertEqual(items[0]['id'],'mdi:snake');self.assertIn('snake+%26+cat',fn.call_args.args[0])
        with patch('envelope_studio.artwork.fetch',return_value=SVG):self.assertEqual(IconifyProvider().download(items[0]),SVG)
    def test_bad_version(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'bad.envlp'
            with zipfile.ZipFile(p,'w') as z:z.writestr('document.json','{"format_version":99}')
            with self.assertRaises(ValueError):Document.load(p)
if __name__=='__main__':unittest.main()
