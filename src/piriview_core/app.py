"""Independent PySide6 entry point for the Full-derived Core workstation."""
import sys
from PySide6.QtWidgets import QApplication
from .ui.main_window import MainWindow


def run():
    app=QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName('PiriView Core')
    window=MainWindow()
    window.show()
    if len(sys.argv)>1:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0,lambda:window.open_unified_paths(sys.argv[1:]))
    return app.exec()


if __name__=='__main__':
    raise SystemExit(run())
