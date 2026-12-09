import sys
from pathlib import Path
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setApplicationName('Envelope Studio')
    app.setOrganizationName('EnvelopeStudio')
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    app.setApplicationVersion((root / 'VERSION').read_text(encoding='utf-8').strip())
    app.setWindowIcon(QIcon(str(root / 'resources' / 'app.ico')))
    if len(sys.argv) > 1 and sys.argv[1] == "--print":
        from envelope_studio.print_command import print_saved_files
        from envelope_studio.appearance import apply_theme
        from PySide6.QtCore import QSettings
        apply_theme(QSettings().value('appearance','system'))
        from PySide6.QtWidgets import QMessageBox
        if len(sys.argv) < 3:
            QMessageBox.warning(None, "Envelope Studio", "Usage: --print <envelope.envlp> [more.envlp ...]")
            sys.exit(2)
        sys.exit(print_saved_files(sys.argv[2:]))
    from envelope_studio.window import MainWindow
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1:
        window.load_template(sys.argv[1]) if Path(sys.argv[1]).suffix.lower()=='.envlpt' else window.open_file(sys.argv[1])
    sys.exit(app.exec())
