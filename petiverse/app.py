import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from .pets import BUILTIN, PetManager


def main():
    app = QApplication(sys.argv)
    manager = PetManager(app)
    manager.add(BUILTIN)
    manager.add(BUILTIN, size=96)
    timer = QTimer(app, interval=250)
    timer.timeout.connect(lambda: app.quit() if not manager.instances else None)
    timer.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
