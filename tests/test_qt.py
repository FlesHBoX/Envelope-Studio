"""Optional Qt integration smoke tests: use a disposable app/settings namespace."""
import os
import tempfile
import unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
try:
    from PySide6.QtCore import QSettings,QStandardPaths,Qt
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication
    from envelope_studio.window import MainWindow
    HAS_QT=True
except ModuleNotFoundError as exc:
    if not (exc.name or '').startswith('PySide6'):raise
    HAS_QT=False

@unittest.skipUnless(HAS_QT,'PySide6 not installed')
class QtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.app=QApplication.instance() or QApplication([])
        cls.app.setOrganizationName('EnvelopeStudioTest');cls.app.setApplicationName('EnvelopeStudioTest')
        QSettings.setDefaultFormat(QSettings.Format.IniFormat); QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,cls.tmp.name)
        QStandardPaths.setTestModeEnabled(True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def setUp(self):
        self.w=MainWindow(); self.w.show(); self.app.processEvents()
    def tearDown(self):
        self.w.undo.setClean(); self.w.close(); self.app.processEvents()
    def test_undo_redo_clipboard(self):
        w=self.w; count=len(w.doc.items);w.add_text();id=w.selected_id();self.assertEqual(len(w.doc.items),count+1);self.assertTrue(w.dirty)
        w.undo.undo();self.assertEqual(len(w.doc.items),count);self.assertFalse(w.dirty)
        w.undo.redo();self.assertEqual(w.selected_id(),id);w.copy_object();w.paste_object();self.assertEqual(len(w.doc.items),count+2);self.assertNotEqual(w.selected_id(),id)
        old=w.selected().model.x;w.nudge(.72,0);self.assertAlmostEqual(w.selected().model.x,old+.72);w.undo.undo();self.assertAlmostEqual(w.selected().model.x,old)
    def test_theme_and_grid(self):
        w=self.w;w.set_appearance('dark');self.assertLess(self.app.palette().color(QPalette.ColorRole.Window).lightness(),100)
        w.set_appearance('light');self.assertGreater(self.app.palette().color(QPalette.ColorRole.Window).lightness(),180)
        w.resize_thumbnails(120);self.assertEqual(w.results.iconSize().width(),120);self.assertEqual(w.local_list.iconSize().width(),120)
