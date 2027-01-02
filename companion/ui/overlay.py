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

WATCH = 2.          # Seconds after it has appeared in which the game must not be disturbed.
PATIENCE = 3        # Times in a row that it comes back on top. Then the game wants to stay in front.

if sys.platform == 'win32':
    import ctypes
    import ctypes.wintypes
    user = ctypes.WinDLL('user32')
    user.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, *[ctypes.c_int]*4, ctypes.c_uint]
    user.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    user.WindowFromPoint.argtypes = [ctypes.wintypes.POINT]
    user.WindowFromPoint.restype = user.GetForegroundWindow.restype = ctypes.c_void_p
    user.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    user.IsIconic.argtypes = user.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user.GetWindowRect.argtypes = user.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    user.MonitorFromWindow.restype = ctypes.c_void_p

    class Monitor(ctypes.Structure):
        _fields_ = [('size', ctypes.wintypes.DWORD), ('all', ctypes.wintypes.RECT), ('work', ctypes.wintypes.RECT), ('kind', ctypes.wintypes.DWORD)]


class Desk:
    """What the button asks Windows."""
    def float_above(self, handle, x, y):
        """Put a window on top at this place, in real pixels, and never let it become the active one."""
        handle = ctypes.c_void_p(handle)
        style = user.GetWindowLongPtrW(handle, -20)
        if not style & 0x08000000:
            user.SetWindowLongPtrW(handle, -20, style | 0x08000000)
        user.SetWindowPos(handle, ctypes.c_void_p(-1), x, y, 0, 0, 0x0001 | 0x0010 | 0x0040)

    def exclusive(self):
        """A game has the screen for itself. Another window on top of it would make Windows put the game away."""
        state = ctypes.c_int()
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value == 3:
            return True
        # Windows does not always say so. In that mode the game is as large as the screen and kept above all others.
        game = self.front()
        if not game or not user.GetWindowLongPtrW(game, -20) & 0x8:
            return False
        window, about = ctypes.wintypes.RECT(), Monitor(ctypes.sizeof(Monitor))
        return bool(user.GetWindowRect(game, ctypes.byref(window)) and user.GetMonitorInfoW(user.MonitorFromWindow(game, 2), ctypes.byref(about))
                    and window.left <= about.all.left and window.top <= about.all.top
                    and window.right >= about.all.right and window.bottom >= about.all.bottom)

    def at(self, x, y):
        return user.WindowFromPoint(ctypes.wintypes.POINT(x, y))

    def kind(self, handle):
        name = ctypes.create_unicode_buffer(80)
        user.GetClassNameW(handle, name, 80)
        return name.value

    def front(self):
        return user.GetForegroundWindow()

    def minimized(self, handle):
        return bool(user.IsIconic(handle))

    def give_back(self, handle):
        user.SetForegroundWindow(handle)

    def leaving(self):
        """Alt or a Windows key was pressed since the last time, so somebody wants to leave the game."""
        return any([user.GetAsyncKeyState(key) & 0x8001 for key in (0x12, 0x5B, 0x5C)])


class Overlay(QWidget):
    def __init__(self, press, trouble=lambda: None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        # An ordinary window without any transparency, because those are shown over every game.
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.press, self.trouble = press, trouble
        self.desk = Desk() if sys.platform == 'win32' and QGuiApplication.platformName() == 'windows' else None
        self.picture = 'play'
        self.hot = False
        self.area = None
        self.spot = 0, 0
        self.fate, self.alone, self.since = 'not shown yet', False, 0.      # For the report and the settings.
        self.game, self.shown, self.pushed = None, 0., 0
        self.guard = QTimer(self)
        self.guard.setInterval(600)
        self.guard.timeout.connect(self.stay)
        self.eye = QTimer(self)
        self.eye.setInterval(60)
        self.eye.timeout.connect(self.look)

    def stay(self):
        """Games like to put themselves in front. Come back on top a few times, and remember whether that was needed."""
        size = round(self.width()*(self.devicePixelRatioF() or 1.))
        x, y = self.spot
        self.since, self.alone = time.monotonic(), self.desk.exclusive()
        if self.alone:
            return self.step_aside()
        found = self.desk.at(x+size//2, y+size//2)
        if found == int(self.winId()):
            self.fate, self.pushed = f'on top, {size} pixels at {x}, {y}', 0
        else:
            self.fate = f'was behind "{self.desk.kind(found)}", {size} pixels at {x}, {y}'
            self.pushed += 1
            if self.pushed > PATIENCE:
                self.fate += ', and stays there'
                return self.guard.stop()
            self.desk.float_above(int(self.winId()), x, y)

    def step_aside(self):
        self.fate = 'not shown, because the game has the screen for itself'
        self.hide()

    def look(self):
        """The button must never put the game away or take the keyboard from it. If it does, it is not shown again."""
        after = time.monotonic()-self.shown
        front = self.desk.front()
        taken = front == int(self.winId())
        if taken or self.desk.minimized(self.game):
            self.eye.stop()
            if not taken and self.desk.leaving():
                return
            self.hide()
            if taken:
                self.desk.give_back(self.game)
            self.fate = f'{"took the keyboard from the game" if taken else "the game was minimized"} {after:.1f} s after it appeared'
            self.trouble()
        elif after > WATCH:
            self.eye.stop()

    def describe(self):
        ago = f' ({time.monotonic()-self.since:.0f} s ago)' if self.since else ''
        return self.fate+ago

    def hideEvent(self, event):
        super().hideEvent(event)
        self.guard.stop()
        self.eye.stop()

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
        if self.desk:
            self.since, self.alone = time.monotonic(), self.desk.exclusive()
            if self.alone:
                return self.step_aside()
            self.setFixedSize(round(size/ratio), round(size/ratio))
            self.spot, self.pushed = (x, y), 0
            if not self.isVisible():
                self.game = self.desk.front()
                self.desk.leaving()         # Forget the keys that were pressed earlier.
                self.shown = time.monotonic()
                self.desk.float_above(int(self.winId()), x, y)    # First the style, so that even appearing takes no focus.
                self.show()
                self.eye.start()
            self.desk.float_above(int(self.winId()), x, y)
            self.guard.start()
            QTimer.singleShot(150, lambda: self.isVisible() and self.stay())
        else:
            self.setFixedSize(round(size/ratio), round(size/ratio))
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
