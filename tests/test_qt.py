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
    def test_grid_before_and_after_icons(self):
        from PySide6.QtWidgets import QListWidgetItem
        from PySide6.QtGui import QIcon
        w=self.w; w.tabs.setCurrentIndex(1)
        row=QListWidgetItem('Snake');w.add_tile(w.results,row)
        self.app.processEvents();self.assertFalse(row.icon().isNull())
        original=row.sizeHint();self.assertGreaterEqual(original.height(),w.results.iconSize().height()+30)
        row.setIcon(QIcon(w.preview_pixmap(b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>')))
        w.results.doItemsLayout();self.app.processEvents();self.assertEqual(row.sizeHint(),original)
        self.assertGreaterEqual(w.results.visualItemRect(row).height(),w.results.iconSize().height())
    def test_recent_document(self):
        from pathlib import Path
        w=self.w; path=str(Path(self.tmp.name)/'test envelope.envlp');w.doc.save(path);w.open_file(path)
        self.assertEqual(w.design_folder(),str(Path(path).parent));self.assertIn('test envelope.envlp',w.recent_menu.actions()[0].text())
        w.clear_recent();self.assertEqual(w.recent_menu.actions()[0].text(),'No recent envelopes')

    def test_window_layout_persistence(self):
        from PySide6.QtCore import QByteArray
        w=self.w
        # Qt may constrain restored geometry to the offscreen virtual display.
        # Use Qt's own restoration of the saved blobs as the expected state.
        w.resize(1500,780); w.move(40,55); self.app.processEvents()
        w.splitter.setSizes([450,600,350]); self.app.processEvents()
        geometry=w.saveGeometry(); split_state=w.splitter.saveState()
        self.assertTrue(w.close()); self.app.processEvents()
        settings=QSettings()
        self.assertEqual(settings.value('window/geometry'),geometry)
        self.assertEqual(settings.value('window/splitter'),split_state)
        self.assertIsInstance(settings.value('window/geometry'),QByteArray)
        restored=MainWindow()
        try:
            # Qt may adjust geometry for the current screen. The automatic
            # restore should yield the same state as explicitly restoring it.
            actual_geometry=restored.geometry()
            actual_state=restored.windowState()
            actual_split=restored.splitter.saveState()
            self.assertTrue(restored.restoreGeometry(geometry))
            self.assertTrue(restored.splitter.restoreState(split_state))
            self.assertEqual(actual_geometry,restored.geometry())
            self.assertEqual(actual_state,restored.windowState())
            self.assertEqual(actual_split,restored.splitter.saveState())
        finally:restored.close()
        self.w=MainWindow(); self.w.show(); self.app.processEvents()
    def test_cancelled_close_does_not_save_layout(self):
        from unittest.mock import patch
        from PySide6.QtGui import QCloseEvent
        w=self.w; w.save_window_layout(); previous=w.settings.value('window/geometry')
        with patch.object(w,'confirm_discard',return_value=False), patch.object(w,'save_window_layout') as save:
            event=QCloseEvent(); w.closeEvent(event)
            self.assertFalse(event.isAccepted()); save.assert_not_called()
        self.assertEqual(w.settings.value('window/geometry'),previous)
