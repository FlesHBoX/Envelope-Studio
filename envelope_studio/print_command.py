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
