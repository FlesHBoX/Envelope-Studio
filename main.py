import sys
from PySide6.QtWidgets import QApplication
from envelope_studio.window import MainWindow

if __name__ == '__main__':
    app = QApplication(sys.argv)
    app.setApplicationName('Envelope Studio')
    app.setOrganizationName('EnvelopeStudio')
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1:
        window.open_file(sys.argv[1])
    sys.exit(app.exec())
