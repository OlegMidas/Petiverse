import sys
from time import monotonic

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from .overlay import DesktopOverlay, available_screens
from .sprites import EMBER, AnimationEngine, SpriteLoader


def main():
    app = QApplication(sys.argv)
    overlay = DesktopOverlay()
    region = available_screens()[0]
    overlay.move(region.center().x(), region.bottom() - overlay.height() + 1)
    overlay.dragged.connect(overlay.move)
    animation = AnimationEngine(EMBER, SpriteLoader())
    position = float(overlay.x())
    direction = 1
    last = monotonic()

    def tick():
        nonlocal position, direction, last
        now = monotonic()
        delta = min(now - last, 0.1)
        last = now
        if overlay.offset is not None:
            position = overlay.x()
            state = "dragging"
        else:
            position += direction * 34 * delta
            if position >= region.right() - overlay.width() or position <= region.left():
                direction *= -1
                position = min(max(position, region.left()), region.right() - overlay.width())
            overlay.move(round(position), overlay.y())
            state = "walking"
        overlay.present(*animation.frame(state, delta, direction))

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(33)
    tick()
    overlay.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
