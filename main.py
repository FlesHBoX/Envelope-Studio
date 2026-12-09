import sys
from pathlib import Path
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from envelope_studio.window import MainWindow

if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setApplicationName('Envelope Studio')
    app.setOrganizationName('EnvelopeStudio')
    root = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
    app.setWindowIcon(QIcon(str(root / 'resources' / 'app.ico')))
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1:
        window.load_template(sys.argv[1]) if Path(sys.argv[1]).suffix.lower()=='.envlpt' else window.open_file(sys.argv[1])
    sys.exit(app.exec())
