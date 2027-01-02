"""The small sound button on top of a quest window in the game.

It is a window of this app that floats at the right place. It never takes the
keyboard away from the game, sends nothing to it and is left out of screenshots.
"""
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ui import theme

if sys.platform == 'win32':
    import ctypes
    user = ctypes.WinDLL('user32')
    user.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, *[ctypes.c_int]*4, ctypes.c_uint]
    user.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
else:
    user = None


def float_above(handle, x, y):
    """Put a window on top at this place, in real pixels, and never let it become the active one."""
    handle = ctypes.c_void_p(handle)
    style = user.GetWindowLongPtrW(handle, -20)
    if not style & 0x08000000:
        user.SetWindowLongPtrW(handle, -20, style | 0x08000000)
        user.SetWindowDisplayAffinity(handle, 0x11)     # Not in pictures of the screen, ours included.
    user.SetWindowPos(handle, ctypes.c_void_p(-1), x, y, 0, 0, 0x0001 | 0x0010 | 0x0040)


class Overlay(QWidget):
    def __init__(self, press):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.press = press
        self.picture = 'play'
        self.hot = False
        self.area = None

    def place(self, area):
        """area: the quest window on screen in real pixels, or None when it has closed."""
        self.area = area
        if not area:
            return self.hide()
        left, top, right, _ = area
        width = right-left
        # In the empty strip under the title, left of the quest level.
        size = max(22, round(.027*width))
        x, y = left+round(.012*width), top+round(.026*width)
        ratio = self.devicePixelRatioF() or 1.
        self.setFixedSize(round(size/ratio), round(size/ratio))
        if user and QGuiApplication.platformName() == 'windows':
            if not self.isVisible():
                float_above(int(self.winId()), x, y)    # First the style, so that even appearing takes no focus.
                self.show()
            float_above(int(self.winId()), x, y)
        else:
            self.move(round(x/ratio), round(y/ratio))
            self.show()

    def show_state(self, speaking):
        picture = 'stop' if speaking else 'play'
        self.setToolTip('Stop reading' if speaking else 'Read this quest')
        self.setAccessibleName(self.toolTip())
        if picture != self.picture:
            self.picture = picture
            self.update()

    def enterEvent(self, _):
        self.hot = True
        self.update()

    def leaveEvent(self, _):
        self.hot = False
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.press()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = self.rect().adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(theme.GOLD), 1.4))
        painter.setBrush(QColor(theme.RAISED if not self.hot else theme.GOLD))
        painter.drawEllipse(edge)
        size = round(self.width()*.56)
        icon = theme.icon(self.picture, theme.ON_GOLD if self.hot else theme.GOLD, size)
        at = (self.width()-size)//2
        icon.paint(painter, at, at, size, size)
