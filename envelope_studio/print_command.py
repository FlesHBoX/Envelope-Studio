"""Print a saved document with a native dialog, without constructing an editor."""
import json
from pathlib import Path
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog, QMessageBox
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo, QPrintDialog
from .model import Document
from .render import Profile, configure_printer, verify_page, output

def read_profile(settings, name=None):
    name = name or settings.value('printer_name', '')
    try:
        return Profile(**json.loads(settings.value('profiles/'+str(name), '{}')))
    except (ValueError, TypeError):
        return Profile()

def print_saved_file(path, settings=None):
    try:
        if Path(path).suffix.lower() != '.envlp':
            raise ValueError('Select a saved .envlp envelope document.')
        doc = Document.load(path)
        settings = settings if settings is not None else QSettings()
        names = QPrinterInfo.availablePrinterNames()
        if not names:
            raise ValueError('No printers are installed.')
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        name = settings.value('printer_name', '')
        if name in names:
            printer.setPrinterName(name)
        configure_printer(printer, doc)
        dialog = QPrintDialog(printer)
        dialog.setWindowTitle('Print — '+Path(path).name)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return 0
        verify_page(printer, doc)
        profile = read_profile(settings, printer.printerName())
        if profile.loading_note and QMessageBox.question(None, 'Load envelope', profile.loading_note+'\n\nReady to print?', QMessageBox.StandardButton.Ok|QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Ok:
            return 0
        output(printer, doc, profile)
        return 0
    except Exception as exc:
        QMessageBox.warning(None, 'Envelope Studio — Print', str(exc))
        return 1


def print_saved_files(paths, settings=None):
    """One saved file uses native Print; several open the prepopulated batch dialog."""
    from PySide6.QtPrintSupport import QAbstractPrintDialog
    from PySide6.QtWidgets import QFileDialog
    from .render import batch_output, batch_pdf
    from .workflow import BatchDialog
    from .recent import existing_folder
    try:
        paths = [str(Path(path).absolute()) for path in paths]
        if not paths or any(Path(path).suffix.lower() != '.envlp' or not Path(path).is_file() for path in paths):
            raise ValueError('Select one or more existing .envlp envelope documents.')
        if len(paths) == 1:
            return print_saved_file(paths[0], settings)
        settings = settings if settings is not None else QSettings()
        folder = str(Path(paths[0]).parent)
        dialog = BatchDialog(folder, initial_paths=paths)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return 0
        docs = [Document.load(path) for path in dialog.paths]
        first = docs[0]
        if any(abs(d.width-first.width)>.01 or abs(d.height-first.height)>.01 for d in docs):
            raise ValueError('All batch envelopes must have the same physical dimensions.')
        if dialog.mode == 'pdf':
            folder = existing_folder(settings.value('last_pdf_folder',''),folder)
            path,_ = QFileDialog.getSaveFileName(None,'Export batch PDF',str(Path(folder)/'envelopes.pdf'),'PDF (*.pdf)')
            if not path:return 0
            if not path.lower().endswith('.pdf'):path += '.pdf'
            batch_pdf(path,docs)
            settings.setValue('last_pdf_folder',str(Path(path).absolute().parent))
            return 0
        names = QPrinterInfo.availablePrinterNames()
        if not names:raise ValueError('No printers are installed.')
        printer=QPrinter(QPrinter.PrinterMode.HighResolution)
        name=settings.value('printer_name','')
        if name in names:printer.setPrinterName(name)
        configure_printer(printer,first)
        native=QPrintDialog(printer)
        for option in ('PrintPageRange','PrintSelection','PrintCurrentPage'):
            native.setOption(getattr(QAbstractPrintDialog.PrintDialogOption,option),False)
        if native.exec()!=QDialog.DialogCode.Accepted:return 0
        verify_page(printer,first)
        profile=read_profile(settings,printer.printerName())
        note=profile.loading_note or 'Load the envelopes in your printer.'
        if QMessageBox.question(None,'Batch printing',note+f'\n\nPrint {len(docs)} envelopes in the listed order (one copy per row)?')!=QMessageBox.StandardButton.Yes:return 0
        batch_output(printer,docs,profile)
        return 0
    except Exception as exc:
        QMessageBox.warning(None,'Envelope Studio — Print',str(exc))
        return 1
