import copy, json, tempfile, unittest, zipfile
from pathlib import Path
from envelope_studio.model import Document, Item
from envelope_studio import composition as c
from envelope_studio.editing import local_to_world, rotate, selection_encode, selection_decode, clipboard_encode, clipboard_decode

class CompositionTests(unittest.TestCase):
    def test_groups_expand_and_clone(self):
        a,b,z=Item(),Item(),Item(locked=True)
        self.assertFalse(c.group([a,z]));self.assertTrue(c.group([a,b]));self.assertFalse(c.group([a,b]))
        self.assertEqual(c.expand_selection([a,b,z],[b.id]),[a.id,b.id]);self.assertEqual(len(c.units([a,b,z])),2)
        clones=c.clone_items([a,b]);self.assertEqual(clones[0].group,clones[1].group);self.assertNotEqual(clones[0].group,a.group)
        self.assertNotEqual(clones[0].id,a.id);self.assertTrue(c.ungroup([a,b]));self.assertFalse(a.group)
    def test_versioned_documents_and_templates(self):
        with tempfile.TemporaryDirectory() as td:
            d=Document.blank();p=Path(td)/'base.envlpt';d.save(p)
            with zipfile.ZipFile(p) as z:m=json.loads(z.read('document.json'))
            self.assertEqual(m['format_version'],1);self.assertNotIn('group',m['items'][0])
            c.group(d.items);d.save(p)
            with zipfile.ZipFile(p) as z:self.assertEqual(json.loads(z.read('document.json'))['format_version'],2)
            self.assertEqual(Document.load(p),d)
            c.ungroup(d.items);d.save(p)
            with zipfile.ZipFile(p) as z:self.assertEqual(json.loads(z.read('document.json'))['format_version'],1)
    def test_group_transform_corners_and_text(self):
        for flipx in (False,True):
            for flipy in (False,True):
                a=Item(x=23,y=44,w=40,h=30,rotation=37,flip_x=flipx,flip_y=flipy,font_size=12)
                b=copy.deepcopy(a);anchor=(15,80);scale=1.6;angle=42
                c.transform([b],anchor,scale,angle)
                self.assertAlmostEqual(b.font_size,19.2)
                for x,y in [(0,0),(a.w,0),(a.w,a.h),(0,a.h)]:
                    orig=local_to_world(a,x,y);dx,dy=rotate((orig[0]-anchor[0])*scale,(orig[1]-anchor[1])*scale,angle)
                    result=local_to_world(b,x*scale,y*scale)
                    self.assertAlmostEqual(result[0],anchor[0]+dx);self.assertAlmostEqual(result[1],anchor[1]+dy)
    def test_group_align_does_not_change_internal_layout(self):
        a=Item(x=10,y=25,w=30,h=10,rotation=30);b=Item(x=55,y=45,w=15,h=20);z=Item(x=150,y=75,w=20,h=20)
        c.group([a,b]);delta=(b.x-a.x,b.y-a.y);self.assertTrue(c.align([a,b,z],'top'))
        self.assertAlmostEqual(c.bounds([a,b])[1],c.bounds([z])[1]);self.assertEqual(delta,(b.x-a.x,b.y-a.y))
        self.assertTrue(c.align([a,b,z],'hcenter',(0,0,400,200)));l,t,r,bottom=c.bounds([a,b,z]);self.assertAlmostEqual((l+r)/2,200)
    def test_distribution_equal_gaps(self):
        a=Item(x=0,w=10);b=Item(x=30,w=20);d=Item(x=70,w=15);e=Item(x=120,w=30);c.group([b,d]);old=d.x-b.x
        self.assertTrue(c.distribute([a,b,d,e],0));self.assertEqual(d.x-b.x,old)
        self.assertAlmostEqual(c.bounds([b,d])[0]-c.bounds([a])[2],c.bounds([e])[0]-c.bounds([b,d])[2]);self.assertEqual((a.x,e.x),(0,120))
        e.locked=True;self.assertFalse(c.distribute([a,b,d,e],0))
    def test_snapping_nearest_and_grid(self):
        self.assertEqual(c.snap_delta((10,20,30,40),4,2,[35],[41],2),(5,1,35,41))
        self.assertEqual(c.snap_delta((10,20,30,40),4,2,[],[],1),(4,2,None,None))
        self.assertEqual(c.snap_delta((10,20,30,40),9,9,[],[],2,10),(10,10,20,30))
    def test_multiclipboard_and_cascade(self):
        d=Document.blank();key=d.add_asset(b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>','svg',{'name':'art'});d.items.append(Item(kind='art',asset=key,x=100,y=100));c.group(d.items[:2]);target=Document.blank()
        items=selection_decode(selection_encode(d,d.items),target)
        self.assertEqual(items[0].group,items[1].group);self.assertNotEqual(items[0].group,d.items[0].group);self.assertEqual(target.assets[key],d.assets[key]);self.assertEqual(target.metadata[key],d.metadata[key]);self.assertEqual(items[2].group,'')
        offset=c.paste_delta(items,d.items,d.width,d.height);self.assertNotEqual(offset,(0,0));old=items[1].x-items[0].x;c.translate(items,*offset);self.assertAlmostEqual(items[1].x-items[0].x,old)
        single=clipboard_decode(clipboard_encode(d,d.items[0]),target);self.assertEqual(single.group,'')
