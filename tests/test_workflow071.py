import tempfile, unittest
from pathlib import Path
from envelope_studio.paper_sizes import ENVELOPE_SIZES,match_size
from envelope_studio.template_files import import_template
from envelope_studio.library_tools import LibraryIndex
from envelope_studio.model import Document

class WorkflowTests(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(ENVELOPE_SIZES[match_size(9.5,4.125)][0],'#10 — Business')
        self.assertIsNone(match_size(8,4))
        for i,(_,w,h) in enumerate(ENVELOPE_SIZES):
            self.assertEqual(match_size(round(w,3),round(h,3)),i)
            self.assertTrue(.5<=h<=w<=20)
    def test_exact_tag_filter(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);idx=LibraryIndex(root/'index.json');a=root/'a.svg';b=root/'b.svg'
            idx.update(a,tags=['dog'],category='Pets',favorite=True);idx.update(b,tags=['dogwood'],category='Plants')
            entries=[(a,{'name':'A'}),(b,{'name':'B'})]
            self.assertEqual([x[0] for x in idx.filtered(entries,tag='DOG')],[a]);self.assertEqual(len(idx.filtered(entries,query='dog')),2)
            self.assertFalse(idx.filtered(entries,category='Plants',tag='dog'))
            self.assertEqual([x[0] for x in idx.filtered(entries,tag='dog',favorites=True)],[a])
    def test_import_template(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'Example.envlp';folder=root/'templates';Document.blank().save(source);original=source.read_bytes()
            first=import_template(source,folder);second=import_template(source,folder)
            self.assertEqual(first.name,'Example.envlpt');self.assertEqual(second.name,'Example (2).envlpt');self.assertEqual(first.read_bytes(),original);self.assertEqual(source.read_bytes(),original)
            self.assertEqual(import_template(first,folder),first)
            bad=root/'bad.envlpt';bad.write_text('bad')
            with self.assertRaises(Exception):import_template(bad,folder)
            self.assertEqual(len(list(folder.iterdir())),2)
