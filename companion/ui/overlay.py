"""The small sound button on top of a quest window in the game.

It is a window of this app that floats at the right place. It never takes the
keyboard away from the game and sends nothing to it.
"""
import sys
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ui import theme

BACKGROUND = QColor(16, 24, 43)     # Of the quest window, so that the corners do not show.

if sys.platform == 'win32':
    import ctypes
    import ctypes.wintypes
    user = ctypes.WinDLL('user32')
    user.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, *[ctypes.c_int]*4, ctypes.c_uint]
    user.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    user.WindowFromPoint.argtypes = [ctypes.wintypes.POINT]
    user.WindowFromPoint.restype = ctypes.c_void_p
    user.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
else:
    user = None


def float_above(handle, x, y):
    """Put a window on top at this place, in real pixels, and never let it become the active one."""
    handle = ctypes.c_void_p(handle)
    style = user.GetWindowLongPtrW(handle, -20)
    if not style & 0x08000000:
        user.SetWindowLongPtrW(handle, -20, style | 0x08000000)
    user.SetWindowPos(handle, ctypes.c_void_p(-1), x, y, 0, 0, 0x0001 | 0x0010 | 0x0040)


def exclusive():
    """A game has the screen for itself. Windows then shows no other window, whatever its place."""
    state = ctypes.c_int()
    return ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value == 3


class Overlay(QWidget):
    def __init__(self, press):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        # An ordinary window without any transparency, because those are shown over every game.
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.press = press
        self.picture = 'play'
        self.hot = False
        self.area = None
        self.spot = 0, 0
        self.fate, self.alone, self.since = 'not shown yet', False, 0.      # For the report and the settings.
        self.guard = QTimer(self)
        self.guard.setInterval(600)
        self.guard.timeout.connect(self.stay)

    def stay(self):
        """Games like to put themselves in front. Come back on top, and remember whether that was needed."""
        size = round(self.width()*(self.devicePixelRatioF() or 1.))
        x, y = self.spot
        found = user.WindowFromPoint(ctypes.wintypes.POINT(x+size//2, y+size//2))
        self.since, self.alone = time.monotonic(), exclusive()
        if found == int(self.winId()):
            self.fate = f'on top, {size} pixels at {x}, {y}'
        else:
            name = ctypes.create_unicode_buffer(80)
            user.GetClassNameW(found, name, 80)
            self.fate = f'was behind "{name.value}", {size} pixels at {x}, {y}'
            float_above(int(self.winId()), x, y)

    def describe(self):
        ago = f' ({time.monotonic()-self.since:.0f} s ago)' if self.since else ''
        return self.fate+(', but the game has the screen for itself' if self.alone else '')+ago

    def hideEvent(self, event):
        super().hideEvent(event)
        self.guard.stop()

    def place(self, area):
        """area: the quest window on screen in real pixels, or None when it has closed."""
        self.area = area
        if not area:
            return self.hide()
        left, top, right, _ = area
        width = right-left
        # In the empty strip under the title, left of the quest level.
        size = max(24, round(.03*width))
        x, y = left+round(.011*width), top+round(.0235*width)
        ratio = self.devicePixelRatioF() or 1.
        self.setFixedSize(round(size/ratio), round(size/ratio))
        if user and QGuiApplication.platformName() == 'windows':
            if not self.isVisible():
                float_above(int(self.winId()), x, y)    # First the style, so that even appearing takes no focus.
                self.show()
            float_above(int(self.winId()), x, y)
            self.spot = x, y
            self.guard.start()
            QTimer.singleShot(150, lambda: self.isVisible() and self.stay())
        else:
            self.fate = 'shown'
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
        painter.fillRect(self.rect(), BACKGROUND)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = self.rect().adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(theme.GOLD_HIGH), 1.4))
        painter.setBrush(QColor(theme.GOLD_HIGH if self.hot else theme.GOLD))
        painter.drawEllipse(edge)
        size = round(self.width()*.56)
        icon = theme.icon(self.picture, theme.ON_GOLD, size)
        at = (self.width()-size)//2
        icon.paint(painter, at, at, size, size)
