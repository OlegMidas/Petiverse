from PySide6.QtCore import QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class Decoration(QWidget):
    def __init__(self, on_top: bool):
        flags = (
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
        )
        if on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)


class Bubble(Decoration):
    def __init__(self, on_top: bool):
        super().__init__(on_top)
        self.resize(43, 39)
        self.emoji = ""
        self.opacity = 0.0

    def present(self, emoji: str, opacity: float, anchor: QPoint, screen: QRect):
        self.emoji, self.opacity = emoji, opacity
        x = max(
            screen.left(),
            min(anchor.x() - self.width() // 2, screen.right() + 1 - self.width()),
        )
        y = max(
            screen.top(),
            min(anchor.y() - self.height(), screen.bottom() + 1 - self.height()),
        )
        self.move(x, y)
        self.show()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self.opacity)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(1.5, 1.5, 40, 30), 10, 10)
        tail = QPainterPath()
        tail.moveTo(16, 28)
        tail.lineTo(21, 36)
        tail.lineTo(27, 28)
        tail.closeSubpath()
        painter.setPen(QPen(QColor("#a57d69"), 1.2))
        painter.setBrush(QColor("#fff7e7"))
        painter.drawPath(shape.united(tail))
        font = QFont()
        font.setPixelSize(19)
        painter.setFont(font)
        painter.setPen(QColor("#493428"))
        painter.drawText(QRect(2, 1, 39, 30), Qt.AlignmentFlag.AlignCenter, self.emoji)


class Table(Decoration):
    def __init__(self, on_top: bool):
        super().__init__(on_top)
        self.resize(48, 34)
        self.kind = ""
        self.opacity = 0.0

    def present(self, kind: str, opacity: float, anchor: QPoint, screen: QRect):
        self.kind, self.opacity = kind, opacity
        x = max(
            screen.left(),
            min(anchor.x() - self.width() // 2, screen.right() + 1 - self.width()),
        )
        y = max(
            screen.top(),
            min(anchor.y() - self.height(), screen.bottom() + 1 - self.height()),
        )
        self.move(x, y)
        self.show()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setOpacity(self.opacity)
        painter.setPen(Qt.PenStyle.NoPen)
        fill = painter.fillRect
        fill(6, 27, 36, 5, QColor("#684c47"))
        fill(8, 21, 5, 10, QColor("#996149"))
        fill(35, 21, 5, 10, QColor("#996149"))
        fill(3, 12, 42, 12, QColor("#7d453a"))
        fill(5, 12, 38, 7, QColor("#dfa36b"))
        if self.kind == "tea":
            for x, tea in ((8, "#dc9a47"), (31, "#78a996")):
                fill(x - 2, 13, 13, 3, QColor("#fff0d1"))
                fill(x + 7, 8, 4, 4, QColor("#d8b78a"))
                fill(x, 6, 8, 8, QColor("#fff9e9"))
                fill(x + 1, 6, 6, 2, QColor(tea))
            fill(20, 5, 9, 9, QColor("#c97958"))
            fill(22, 3, 5, 2, QColor("#f1c18e"))
            fill(17, 7, 3, 2, QColor("#c97958"))
        else:
            for x, y in ((9, 9), (28, 7), (32, 9)):
                fill(x, y, 7, 9, QColor("#fff8df"))
                fill(x + 2, y + 2, 3, 3, QColor("#ad524c"))
            fill(17, 8, 8, 9, QColor("#604f78"))
            fill(18, 9, 6, 6, QColor("#a38bb9"))


class PropManager:
    def __init__(self):
        self.bubbles: dict[tuple[str, str], Bubble] = {}
        self.tables: dict[tuple[str, str], Table] = {}

    def bubble(self, pair, emoji, opacity, anchor, screen, on_top):
        view = self.bubbles.get(pair)
        if (
            view is not None
            and bool(view.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) != on_top
        ):
            self.remove(pair)
            view = None
        if view is None:
            view = self.bubbles[pair] = Bubble(on_top)
        view.present(emoji, opacity, anchor, screen)

    def table(self, pair, kind, opacity, anchor, screen, on_top):
        view = self.tables.get(pair)
        if (
            view is not None
            and bool(view.windowFlags() & Qt.WindowType.WindowStaysOnTopHint) != on_top
        ):
            self.remove_table(pair)
            view = None
        if view is None:
            view = self.tables[pair] = Table(on_top)
        view.present(kind, opacity, anchor, screen)

    def remove_table(self, pair):
        view = self.tables.pop(pair, None)
        if view is not None:
            view.close()
            view.deleteLater()

    def hide(self, pair):
        view = self.bubbles.get(pair)
        if view is not None:
            view.hide()

    def remove(self, pair):
        view = self.bubbles.pop(pair, None)
        if view is not None:
            view.close()
            view.deleteLater()

    def retain(self, visible, furnished):
        for pair in self.tables.keys() - furnished:
            self.remove_table(pair)
        for pair in self.bubbles.keys() - visible:
            self.remove(pair)
