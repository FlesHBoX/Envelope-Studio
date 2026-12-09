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
except ModuleNotFoundError as exc:
    if not (exc.name or '').startswith('PySide6'):raise
    raise unittest.SkipTest('PySide6 not installed') from exc

def selected_model(window):
    selected=window.selected()
    if selected is None:
        raise AssertionError('Expected a selected object')
    return selected.model

class QtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        app=QApplication.instance()
        cls.app=app if isinstance(app,QApplication) else QApplication([])
        cls.app.setOrganizationName('EnvelopeStudioTest');cls.app.setApplicationName('EnvelopeStudioTest')
        QSettings.setDefaultFormat(QSettings.Format.IniFormat); QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,cls.tmp.name)
        QStandardPaths.setTestModeEnabled(True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def setUp(self):
        self.w=MainWindow(); self.w.show(); self.app.processEvents()
    def tearDown(self):
        self.w.undo.setClean(); self.app.clipboard().clear(); self.w.close(); self.app.processEvents()
    def test_about_dialog_shows_licenses_and_runtime_versions(self):
        import platform
        from pathlib import Path
        from unittest.mock import patch
        from PySide6.QtCore import qVersion
        from PySide6.QtWidgets import QDialog,QLabel
        previous_version=self.app.applicationVersion();self.app.setApplicationVersion('0.9.0-rc.1')
        captured={}
        def inspect_dialog(dialog):
            captured['text']='\n'.join(label.text() for label in dialog.findChildren(QLabel))
            return QDialog.DialogCode.Accepted
        try:
            with patch.object(QDialog,'exec',lambda dialog: inspect_dialog(dialog)):
                self.w.show_about()
        finally:
            self.app.setApplicationVersion(previous_version)
        for expected in (
            'Envelope Studio',
            'Version 0.9.0-rc.1',
            'MIT License',
            'GNU Lesser General Public License version 3',
            f'Python runtime: {platform.python_version()}',
            f'Qt version: {qVersion()}',
            'Application license',
            'Third-party licenses and notices',
            'Library source and replacement information',
            'Individual artwork licenses apply.',
        ):
            self.assertIn(expected,captured['text'])
        with patch('envelope_studio.window.QDesktopServices.openUrl',return_value=True) as open_url:
            for key in ('application-license','third-party-notices','library-replacement'):
                self.w.open_about_resource(key)
        self.assertEqual(open_url.call_count,3)
        self.assertEqual(
            [Path(call.args[0].toLocalFile()).name for call in open_url.call_args_list],
            ['LICENSE','THIRD_PARTY_NOTICES.md','LIBRARY_REPLACEMENT.md'],
        )
    def test_undo_redo_clipboard(self):
        w=self.w; count=len(w.doc.items);w.add_text();id=w.selected_id();self.assertEqual(len(w.doc.items),count+1);self.assertTrue(w.dirty)
        w.undo.undo();self.assertEqual(len(w.doc.items),count);self.assertFalse(w.dirty)
        w.undo.redo();self.assertEqual(w.selected_id(),id);w.copy_object();w.paste_object();self.assertEqual(len(w.doc.items),count+2);self.assertNotEqual(w.selected_id(),id)
        old=selected_model(w).x;w.nudge(.72,0);self.assertAlmostEqual(selected_model(w).x,old+.72);w.undo.undo();self.assertAlmostEqual(selected_model(w).x,old)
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
    def test_import_succeeds_when_library_index_update_fails(self):
        from pathlib import Path
        from unittest.mock import patch
        raw=b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>'
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/'snake.svg';source.write_bytes(raw)
            before=len(self.w.doc.items)
            with patch.object(self.w.library_index,'used',side_effect=OSError('index is corrupt')) as used, patch.object(self.w,'error') as warning, patch.object(self.w.library,'store',wraps=self.w.library.store) as store:
                self.w.import_paths([str(source)])
            self.assertEqual(len(self.w.doc.items),before+1)
            imported=self.w.doc.items[-1]
            self.assertEqual(self.w.doc.assets[imported.asset],raw)
            store.assert_called_once()
            used.assert_called_once()
            warning.assert_called_once()
            self.assertIn('Imported, but its organization metadata could not be updated',warning.call_args.args[0])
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

    def test_composition_undo_and_template(self):
        from pathlib import Path
        w=self.w;ids=[i.id for i in w.doc.items];w.select_ids(ids);self.assertEqual(set(w.selected_ids()),set(ids));w.group_selection();self.assertTrue(w.doc.items[0].group)
        w.select_ids([ids[0]]);self.assertEqual(set(w.selected_ids()),set(ids));w.nudge(7.2,0);w.undo.undo();self.assertAlmostEqual(w.doc.items[0].x,22);w.undo.undo();self.assertFalse(w.doc.items[0].group)
        w.undo.redo();w.copy_object();w.paste_object();self.assertEqual(len(w.doc.items),4);self.assertEqual(len(w.selected_ids()),2);self.assertNotEqual(w.doc.items[0].group,w.doc.items[2].group)
        path=Path(self.tmp.name)/'test.envlpt';w.doc.save(path);w.undo.setClean();w.load_template(path);self.assertIsNone(w.path);self.assertTrue(w.dirty);self.assertEqual(len(w.doc.items),4)
    def test_canvas_multiselect_and_drag(self):
        from PySide6.QtCore import QPointF, QPoint
        from PySide6.QtTest import QTest
        w=self.w;view=w.canvas;vp=view.viewport();w.snap_enabled=False
        a,b=w.doc.items;pa=view.mapFromScene(QPointF(a.x+20,a.y+20));pb=view.mapFromScene(QPointF(b.x+20,b.y+20));old=(a.x,b.x)
        QTest.mouseClick(vp,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,pa)
        QTest.mouseClick(vp,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.ShiftModifier,pb)
        self.assertEqual(len(w.selected_ids()),2)
        QTest.mousePress(vp,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,pa);QTest.mouseMove(vp,pa+QPoint(15,0));QTest.mouseRelease(vp,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,pa+QPoint(15,0))
        self.assertGreater(a.x,old[0]);self.assertAlmostEqual(a.x-old[0],b.x-old[1]);w.undo.undo();self.assertAlmostEqual(w.doc.items[0].x,old[0])

    def test_online_pagination_append_retry_and_reset(self):
        from unittest.mock import patch
        from envelope_studio.artwork import SearchPage, SVGRepoProvider
        w=self.w;w.tabs.setCurrentIndex(1);w.query.setText('dog')
        def result(i):return SVGRepoProvider._record({'id':i,'slug':f'dog-{i}','title':f'Dog {i}'})
        first=SearchPage([result(i) for i in range(24)],True)
        second=SearchPage([result(i) for i in range(23,30)],False)
        def synchronous(fn,success,failure=None):
            try:value=fn()
            except Exception as e:
                if failure is None:raise
                failure(str(e))
            else:success(value)
        with patch.object(w,'start_job',side_effect=synchronous),patch.object(w.providers['SVG Repo'],'search_page',side_effect=[first,ValueError('offline'),second,SearchPage([],False)]) as search:
            w.search_online();w.thumb_timer.stop();self.assertEqual(w.results.count(),24);self.assertTrue(w.more_btn.isEnabled())
            w.results.setCurrentRow(4);w.page_timer.stop();current=w.current_result()
            w.load_more();self.assertEqual(w.results.count(),24);self.assertEqual(w.more_btn.text(),'Retry page');self.assertTrue(w.more_btn.isEnabled())
            w.load_more();w.thumb_timer.stop();self.assertEqual(w.results.count(),30);self.assertEqual(w.current_result(),current);self.assertFalse(w.more_btn.isEnabled())
            self.assertEqual(search.call_args_list[1].args,search.call_args_list[2].args)
            w.query.setText('cat');w.search_online();w.thumb_timer.stop();self.assertEqual(w.results.count(),0);self.assertIsNotNone(w.search_session);assert w.search_session is not None;self.assertEqual(w.search_session.page,1)
        w.page_timer.stop()

    def test_appearance_render_and_undo(self):
        from envelope_studio.model import Item
        from envelope_studio.render import Renderer
        from PySide6.QtGui import QImage,QPainter,QColor
        w=self.w;raw=b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="#ff0000"/></svg>'
        key=w.doc.add_asset(raw,'svg');i=Item(kind='art',asset=key,w=10,h=10);w.doc.items.append(i);w.rebuild(i.id);w.changed('Add artwork')
        def pixel():
            image=QImage(10,10,QImage.Format.Format_RGB32);image.fill(QColor('white'));p=QPainter(image)
            try:Renderer(w.doc).draw_item(p,selected_model(w))
            finally:p.end()
            return image.pixelColor(5,5)
        self.assertEqual(pixel().name(),'#ff0000');i.appearance={'colors':{'#ff0000':'#0000ff'}};w.changed('Appearance');self.assertEqual(pixel().name(),'#0000ff')
        i.appearance={'mode':'gray'};w.changed('Grayscale');g=pixel();self.assertEqual(g.red(),g.green());self.assertEqual(g.green(),g.blue());self.assertTrue(70<=g.red()<=85)
        w.undo.undo();self.assertEqual(pixel().name(),'#0000ff');self.assertEqual(w.doc.assets[key],raw)
        w.undo.redo();self.assertEqual(pixel().red(),g.red())
    def test_batch_pdf(self):
        from envelope_studio.model import Document
        from envelope_studio.render import batch_pdf
        from pathlib import Path
        import re
        out=Path(self.tmp.name)/'batch.pdf';d=Document.blank();batch_pdf(out,[d,d]);raw=out.read_bytes()
        self.assertEqual(len(re.findall(rb'/Type\s*/Page\b',raw)),2)
        self.assertTrue(re.search(rb'/MediaBox\s*\[\s*0\s+0\s+684(?:\.0+)?\s+297(?:\.0+)?\s*\]',raw))
        wrong=Document.blank();wrong.width=500
        with self.assertRaises(ValueError):batch_pdf(out,[d,wrong])
    def test_appearance_dialog_preview(self):
        from envelope_studio.model import Item
        from envelope_studio.effects_dialog import EffectsDialog
        w=self.w;key=w.doc.add_asset(b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="red"/></svg>','svg');i=Item(kind='art',asset=key)
        dialog=EffectsDialog(w.doc,i,w)
        try:
            self.assertIn('red',dialog.swatches);dialog.mode.setCurrentIndex(dialog.mode.findData('threshold'));self.assertTrue(dialog.update_preview());dialog.commit();self.assertEqual(dialog.result_settings,{'mode':'threshold'});self.assertEqual(i.appearance,{})
        finally:dialog.close()

    def test_library_sort_persistence_071(self):
        w=self.w;w.local_sort.setCurrentText('Recently used');w.local_favorites.setChecked(True);w.settings.sync()
        restored=MainWindow()
        try:
            self.assertEqual(restored.local_sort.currentText(),'Recently used')
            self.assertTrue(restored.local_favorites.isChecked())
            self.assertEqual(restored.local_category.currentData(),'')
            self.assertEqual(restored.local_tag.currentData(),'')
        finally:
            restored.local_sort.setCurrentText('Name');restored.local_favorites.setChecked(False);restored.close()
            w.local_sort.setCurrentText('Name');w.local_favorites.setChecked(False)

    def test_print_command_cancel_071(self):
        from pathlib import Path
        from unittest.mock import patch
        from PySide6.QtWidgets import QDialog
        from envelope_studio.print_command import print_saved_file
        path=Path(self.tmp.name)/'print test.envlp';self.w.doc.save(path)
        with patch('envelope_studio.print_command.QPrinterInfo.availablePrinterNames',return_value=['Test']), \
             patch('envelope_studio.print_command.QPrinter'), \
             patch('envelope_studio.print_command.configure_printer'), \
             patch('envelope_studio.print_command.QPrintDialog') as dialog, \
             patch('envelope_studio.print_command.output') as output:
            dialog.return_value.exec.return_value=QDialog.DialogCode.Rejected
            self.assertEqual(print_saved_file(path,self.w.settings),0)
            output.assert_not_called()

    def test_linked_effect_sliders_072(self):
        from envelope_studio.effects_dialog import EffectsDialog
        from envelope_studio.model import Item
        w=self.w;key=w.doc.add_asset(b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="red"/></svg>','svg')
        d=EffectsDialog(w.doc,Item(kind='art',asset=key),w)
        try:
            d.sliders['contrast'].setValue(145);self.assertEqual(d.controls['contrast'].value(),145)
            d.controls['threshold'].setValue(99);self.assertEqual(d.sliders['threshold'].value(),99)
            check,spin=d.overrides['stroke_width'];self.assertFalse(spin.isEnabled());check.setChecked(True)
            self.assertTrue(d.sliders['stroke_width'].isEnabled());spin.setValue(2.35);self.assertEqual(d.sliders['stroke_width'].value(),235)
            d.sliders['stroke_width'].setValue(175);self.assertAlmostEqual(spin.value(),1.75)
            d.set_values({});self.assertFalse(check.isChecked());self.assertEqual(d.sliders['contrast'].value(),100)
        finally:d.close()

    def test_tag_completer_072(self):
        from PySide6.QtWidgets import QLineEdit
        from envelope_studio.tag_completer import attach_completion
        edit=QLineEdit('cute, out');completer=attach_completion(edit,['dog','outline'],tags=True)
        self.assertEqual(completer.splitPath(edit.text()),['out']);completer.setCompletionPrefix('out')
        self.assertEqual(completer.completionCount(),1)
        index=completer.completionModel().index(0,0)
        self.assertEqual(index.data(),'outline')
        self.assertEqual(completer.pathFromIndex(index),'cute, outline')

    def test_print_raster_memory_limit(self):
        from envelope_studio.model import Document
        from envelope_studio.render import raster_dimensions
        self.assertEqual(raster_dimensions(Document(width=684,height=297),600),(5700,2475))
        self.assertEqual(raster_dimensions(Document(width=1440,height=1440),300),(6000,6000))
        with self.assertRaisesRegex(ValueError,'memory limit'):
            raster_dimensions(Document(width=1440,height=1440),600)

    def test_batch_command_dispatch_072(self):
        from pathlib import Path
        from unittest.mock import patch
        from envelope_studio.print_command import print_saved_files
        from envelope_studio.workflow import BatchDialog
        from PySide6.QtWidgets import QDialog
        paths=[str(Path(self.tmp.name)/name) for name in ('print one.envlp','print two.envlp')]
        for path in paths:self.w.doc.save(path)
        d=BatchDialog(self.tmp.name,initial_paths=paths)
        try:self.assertEqual([d.list.item(i).text() for i in range(d.list.count())],paths)
        finally:d.close()
        with patch('envelope_studio.print_command.print_saved_file',return_value=0) as single:
            self.assertEqual(print_saved_files(paths[:1],self.w.settings),0);single.assert_called_once_with(paths[0],self.w.settings)
        with patch('envelope_studio.workflow.BatchDialog') as dialog:
            dialog.return_value.exec.return_value=QDialog.DialogCode.Rejected
            self.assertEqual(print_saved_files(paths,self.w.settings),0)
            self.assertEqual(dialog.call_args.kwargs['initial_paths'],paths)
