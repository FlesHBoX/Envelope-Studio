import tempfile,unittest,json,zipfile
from pathlib import Path
from envelope_studio.model import Document,Item
from envelope_studio.art_effects import discover_colors,svg_with_effects,normalized,tone_lut,needs_raster
from envelope_studio.editing import selection_encode,selection_decode,snapshot
from envelope_studio.library_tools import LibraryIndex,tags_from_text
from envelope_studio.artwork import Library
SVG=b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><style>.a{fill:#abc;stroke:blue}</style><defs><clipPath id="c"><rect width="10" height="10"/></clipPath></defs><g fill="red"><rect class="a" width="10" height="10" style="fill:#abc;stroke:currentColor"/><path fill="none" stroke="#000000" d="M0 0 L2 2"/></g></svg>'
class EffectTests(unittest.TestCase):
    def test_discover_and_replace(self):
        self.assertEqual(discover_colors(SVG),['#000000','#aabbcc','blue','red'])
        edited=svg_with_effects(SVG,{'colors':{'#aabbcc':'#ffffff','blue':'#000000'}})
        self.assertNotIn(b'#abc',edited);self.assertIn(b'fill:#ffffff',edited);self.assertIn(b'stroke:currentColor',edited);self.assertIn(b'fill="none"',edited);self.assertIn(b'fill="red"',edited)
        self.assertEqual(svg_with_effects(SVG,{}),SVG)
    def test_overrides(self):
        edited=svg_with_effects(SVG,{'fill':'none','stroke':'#111111','stroke_width':2,'stroke_opacity':50})
        self.assertIn(b'fill:none;stroke:#111111;stroke-width:2;stroke-opacity:0.5',edited)
        self.assertIn(b'<clipPath id="c"><rect width="10" height="10"/></clipPath>',edited)
    def test_settings_validation(self):
        self.assertEqual(normalized({'mode':'original','brightness':100,'colors':{}}),{})
        for val in ({'mode':'bad'},{'colors':{'red':'url(http://x)'}},{'opacity':101},{'stroke_width':float('nan')},{'x':1}):
            with self.assertRaises(ValueError):normalized(val)
    def test_tone(self):
        self.assertEqual(tone_lut({}),bytes(range(256)));self.assertFalse(needs_raster({'opacity':50}));self.assertTrue(needs_raster({'mode':'gray'}));self.assertEqual(tone_lut({'mode':'threshold','threshold':100}),bytes([0]*100+[255]*156))
    def test_roundtrip_and_clipboard(self):
        doc=Document();key=doc.add_asset(SVG,'svg');item=Item(kind='art',asset=key,appearance={'colors':{'red':'#ffffff'},'opacity':60});doc.items=[item]
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'test.envlp';doc.save(p);loaded=Document.load(p);self.assertEqual(loaded.items,doc.items);self.assertEqual(loaded.assets[key],SVG)
            with zipfile.ZipFile(p) as z:self.assertEqual(json.loads(z.read('document.json'))['format_version'],3)
            dest=Document();dest.items=selection_decode(selection_encode(doc,doc.items),dest);self.assertEqual(dest.items[0].appearance,item.appearance);self.assertEqual(dest.assets[key],SVG)
            snap=snapshot(doc);item.appearance['colors']['red']='#000000';self.assertEqual(snap.items[0].appearance['colors']['red'],'#ffffff')
            item.appearance={};doc.save(p)
            with zipfile.ZipFile(p) as z:self.assertEqual(json.loads(z.read('document.json'))['format_version'],1)
    def test_library_organization(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);lib=Library(base/'art');a=lib.store(SVG,'svg',{'name':'Zebra'});b=lib.store(SVG.replace(b'red',b'blue'),'svg',{'name':'Dog'});idx=LibraryIndex(base/'index.json');idx.update(a,favorite=True,category='Animals',tags=tags_from_text('stripe, pet, stripe'));idx.used(a)
            self.assertEqual(idx.filtered(lib.entries(),'stripe')[0][0],a);self.assertEqual(idx.filtered(lib.entries(),favorites=True)[0][0],a);self.assertEqual(idx.filtered(lib.entries(),category='Animals')[0][0],a);self.assertEqual(idx.filtered(lib.entries(),sort='recent')[0][0],a);self.assertEqual(idx.filtered(lib.entries())[0][0],b)
            self.assertEqual(LibraryIndex(base/'index.json').get(a)['tags'],['pet','stripe']);lib.store(SVG,'svg',{'name':'Zebra revised'});self.assertTrue(idx.get(a)['favorite'])
    def test_library_index_merges_updates_across_instances_and_imports_json(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'index.json';legacy={'old.svg':{'category':'Archive'}}
            path.write_text(json.dumps(legacy),encoding='utf-8')
            first=LibraryIndex(path);second=LibraryIndex(path)
            first.update('snake.svg',favorite=True)
            second.update('dog.svg',favorite=True)
            second.update('snake.svg',category='Reptiles')
            self.assertTrue(first.get('snake.svg')['favorite'])
            self.assertEqual(first.get('snake.svg')['category'],'Reptiles')
            self.assertTrue(second.get('dog.svg')['favorite'])
            self.assertEqual(second.get('old.svg')['category'],'Archive')
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')),legacy)
    def test_corrupt_library_index_is_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'index.json';path.write_text('{broken',encoding='utf-8')
            index=LibraryIndex(path)
            self.assertIsNotNone(index.load_error)
            with self.assertRaisesRegex(OSError,'could not be read'):index.update('snake.svg',favorite=True)
            self.assertEqual(path.read_text(encoding='utf-8'),'{broken')
