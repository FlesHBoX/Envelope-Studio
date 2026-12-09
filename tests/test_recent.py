import json
import tempfile
import unittest
from pathlib import Path
from envelope_studio.recent import recent_add,recent_read,existing_folder,LIMIT
from envelope_studio.editing import paste_position,resize_cursor_index
from envelope_studio.model import Item

class RecentAndPasteTests(unittest.TestCase):
    def test_recent_order_limit_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths=[]
            for i in range(20):paths=recent_add(paths,str(Path(tmp)/f'{i}.envlp'))
            self.assertEqual(len(paths),LIMIT)
            again=paths[4];paths=recent_add(paths,again)
            self.assertEqual(paths[0],again);self.assertEqual(paths.count(again),1)
            self.assertEqual(recent_read(json.dumps(paths)),paths)
    def test_bad_settings_and_folder_fallback(self):
        self.assertEqual(recent_read('bad'),[]);self.assertEqual(recent_read('{}'),[])
        self.assertEqual(recent_read('[null, 3, "x"]'),['x'])
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(existing_folder(Path(tmp)/'missing',tmp),tmp)
    def test_exact_paste_then_cascade(self):
        item=Item(x=30,y=40,w=50,h=60); placed=[]
        for n in range(5):
            x,y=paste_position(item,placed,684,297)
            placed.append(Item(x=x,y=y))
        self.assertEqual((placed[0].x,placed[0].y),(30,40))
        self.assertAlmostEqual(placed[1].x,37.2);self.assertAlmostEqual(placed[1].y,47.2)
        self.assertEqual(len({(i.x,i.y) for i in placed}),5)
    def test_paste_near_boundary(self):
        i=Item(x=634,y=237,w=50,h=60)
        x,y=paste_position(i,[i],684,297)
        self.assertAlmostEqual(x,626.8);self.assertAlmostEqual(y,229.8)
    def test_resize_cursor_directions(self):
        for dx,dy,k in [(1,0,0),(1,1,1),(0,1,2),(-1,1,3),(-1,-1,1),(1,-1,3)]:
            self.assertEqual(resize_cursor_index(dx,dy),k)
