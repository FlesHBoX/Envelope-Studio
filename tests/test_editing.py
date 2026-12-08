import math
import unittest
from envelope_studio.model import Document,Item
from envelope_studio.editing import snapshot, clipboard_encode,clipboard_decode,local_to_world,resized,rotation_delta
from envelope_studio.artwork import SVGRepoProvider,IconifyProvider
from unittest.mock import patch
SVG=b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path d="M1 1L9 9" stroke="black"/></svg>'
class EditTests(unittest.TestCase):
    def test_snapshot_independent_items_shared_bytes(self):
        doc=Document.blank(); key=doc.add_asset(SVG,'svg',{'license':{'title':'CC0'}}); snap=snapshot(doc)
        doc.items[0].x=500; doc.metadata[key]['license']['title']='other'
        self.assertNotEqual(doc.items,snap.items); self.assertIs(doc.assets[key],snap.assets[key]);self.assertEqual(snap.metadata[key]['license']['title'],'CC0')
    def test_clipboard_cross_document(self):
        src=Document.blank(); key=src.add_asset(SVG,'svg',{'name':'snake'}); item=Item(kind='art',asset=key,locked=True,rotation=34,flip_y=True)
        dest=Document.blank(); pasted=clipboard_decode(clipboard_encode(src,item),dest)
        self.assertNotEqual(pasted.id,item.id);self.assertFalse(pasted.locked);self.assertEqual(pasted.rotation,34);self.assertTrue(pasted.flip_y);self.assertEqual(dest.assets[pasted.asset],SVG);self.assertEqual(dest.metadata[pasted.asset],{'name':'snake'})
    def test_clipboard_text(self):
        a=Document.blank(); i=a.items[0]; b=clipboard_decode(clipboard_encode(a,i),Document.blank());self.assertEqual(b.text,i.text);self.assertEqual(b.font,i.font)
    def test_resize_anchor_and_proportions(self):
        for angle in (0,30,90,-145):
            for fx in (True,False):
                for fy in (True,False):
                    for sx,sy in ((1,1),(-1,1),(1,-1),(-1,-1)):
                        i=Item(x=100,y=80,w=60,h=40,rotation=angle,flip_x=fx,flip_y=fy)
                        anchor=local_to_world(i,0 if sx>0 else i.w,0 if sy>0 else i.h)
                        moving=local_to_world(i,i.w if sx>0 else 0,i.h if sy>0 else 0)
                        target=tuple(a+1.5*(b-a) for a,b in zip(anchor,moving))
                        x,y,w,h=resized(i,(sx,sy),target,True)
                        self.assertAlmostEqual(w,90);self.assertAlmostEqual(h,60)
                        i.x,i.y,i.w,i.h=x,y,w,h
                        for a,b in zip(anchor,local_to_world(i,0 if sx>0 else w,0 if sy>0 else h)):self.assertAlmostEqual(a,b)
                        for a,b in zip(target,local_to_world(i,w if sx>0 else 0,h if sy>0 else 0)):self.assertAlmostEqual(a,b)
    def test_resize_free_and_clamped(self):
        i=Item(x=10,y=20,w=60,h=40);self.assertEqual(resized(i,(1,1),(100,80)),(10,20,90,60))
        x,y,w,h=resized(i,(1,1),(0,0));self.assertAlmostEqual(x,10);self.assertAlmostEqual(y,20);self.assertAlmostEqual(w,2.16);self.assertAlmostEqual(h,2.16)
    def test_rotation_short_path(self):
        self.assertAlmostEqual(rotation_delta((0,0),(1,0),(0,1)),90)
        self.assertAlmostEqual(rotation_delta((0,0),(-1,.01),(-1,-.01)),math.degrees(2*math.atan(.01)))
    def test_repo_thumbnail_prefers_preview(self):
        provider=SVGRepoProvider(); result={'preview_url':'https://www.svgrepo.com/show/123/snake.svg','id':'123'}
        with patch('envelope_studio.artwork.fetch',return_value=SVG) as fetch,patch.object(provider,'retrieve') as retrieve:
            data,meta,full=provider.thumbnail(result); self.assertEqual(data,SVG);self.assertFalse(full);retrieve.assert_not_called();fetch.assert_called_once_with(result['preview_url'],2*1024*1024)
        with patch.object(provider,'retrieve',return_value=(SVG,result)) as retrieve:
            self.assertTrue(provider.thumbnail({'id':'123','preview_url':'https://bad.example/a'})[2]);retrieve.assert_called_once()
    def test_iconify_thumbnail_reuses_source(self):
        provider=IconifyProvider();result={'id':'mdi:snake'}
        with patch.object(provider,'download',return_value=SVG):self.assertEqual(provider.thumbnail(result),(SVG,result,True))
