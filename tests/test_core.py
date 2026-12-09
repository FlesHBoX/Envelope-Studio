import json, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from envelope_studio.model import Document, Item
from envelope_studio.artwork import Library, IconifyProvider, SVGRepoProvider, PreviewCache, validate_svg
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
    def test_standard_dtd_removed(self):
        dtd=b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">'
        clean=validate_svg(dtd+SVG)
        self.assertNotIn(b'DOCTYPE',clean); self.assertEqual(validate_svg(clean),clean)
        with tempfile.TemporaryDirectory() as td:
            path=Library(td).store(dtd+SVG,'svg',{})
            self.assertEqual(path.read_bytes(),clean)
        for bad in (b'<!DOCTYPE svg SYSTEM "file:///etc/passwd"><svg/>',b'<!DOCTYPE svg [<!ENTITY x "abc">]><svg>&x;</svg>',b'<svg><style>@import "https://example.com/a";</style></svg>',b'<svg><style>path{fill:url(https://example.com/a)}</style></svg>'):
            with self.assertRaises(ValueError):validate_svg(bad)
            with self.assertRaises(ValueError):validate_svg(bad.decode().encode('utf-16'))
        self.assertTrue(validate_svg(b'<svg><style>.a{fill:#000}</style><path class="a"/></svg>'))
    def test_preview_cache(self):
        cache=PreviewCache(6); cache.put('a',(b'123',{})); cache.put('b',(b'456',{})); self.assertIsNotNone(cache.get('a')); cache.put('c',(b'789',{})); self.assertIsNone(cache.get('b')); self.assertEqual(cache.get('a')[0],b'123'); self.assertEqual(cache.size,6)
    def test_svgrepo_mock(self):
        row={'id':123,'slug':'snake','title':'Snake','license':{'name':'CC0','url':'https://example.com/cc0'},'download_url':'https://www.svgrepo.com/download/123/snake.svg','author':'Artist'}
        provider=SVGRepoProvider()
        with patch.object(provider,'_call',side_effect=[{'icons':[row]},{'icon':row}]) as call, patch('envelope_studio.artwork.fetch',return_value=SVG) as fetch:
            results=provider.search('snake','outlined'); self.assertEqual(call.call_args.args,('search_icons',{'query':'snake','limit':24,'style':'outlined'})); data,meta=provider.retrieve(results[0]); self.assertEqual(data,SVG); self.assertEqual(meta['author'],'Artist'); self.assertEqual(meta['license']['title'],'CC0'); self.assertEqual(fetch.call_args.args,(row['download_url'],))
        with patch.object(provider,'_call',return_value={'icon':{**row,'download_url':'https://evil.example/download/123/snake.svg'}}):
            with self.assertRaises(ValueError):provider.retrieve(results[0])
    def test_bad_version(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'bad.envlp'
            with zipfile.ZipFile(p,'w') as z:z.writestr('document.json','{"format_version":99}')
            with self.assertRaises(ValueError):Document.load(p)
    def test_save_rejects_documents_over_load_limit(self):
        with tempfile.TemporaryDirectory() as td:
            d=Document.blank();data=b'x'*256;key=d.add_asset(data,'png')
            d.items.append(Item(kind='art',asset=key))
            path=Path(td)/'too-large.envlp'
            with patch('envelope_studio.model.MAX_TOTAL',1000):
                with self.assertRaisesRegex(ValueError,'too large'):
                    d.save(path)
            self.assertFalse(path.exists())
    def test_duplicate_object_ids_rejected_on_save_and_load(self):
        with tempfile.TemporaryDirectory() as td:
            d=Document.blank();d.items[1].id=d.items[0].id
            path=Path(td)/'duplicate.envlp'
            with self.assertRaisesRegex(ValueError,'Duplicate or invalid object IDs'):
                d.save(path)
            self.assertFalse(path.exists())
            manifest={'format_version':1,'width':684,'height':297,
                      'items':[{'id':'same'},{'id':'same'}]}
            with zipfile.ZipFile(path,'w') as archive:
                archive.writestr('document.json',json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,'Duplicate or invalid object IDs'):
                Document.load(path)
if __name__=='__main__':unittest.main()
