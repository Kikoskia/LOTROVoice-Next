"""Small reusable pieces."""
import hashlib
import html
import math
import os
import subprocess
import sys

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRect, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QScrollArea, QSizePolicy, QSlider, QToolButton, QVBoxLayout, QWidget)

from access import system
from ui import theme


def open_by_windows(what):
    """Show a folder or a page of the Windows settings.

    The Explorer that is already running does it, with the ordinary rights of the person, even if this app has more.
    """
    if sys.platform == 'win32':
        explorer = os.path.join(os.path.dirname(system()), 'explorer.exe')
        subprocess.Popen(f'"{explorer}" "{what}"')
    else:
        QDesktopServices.openUrl(QUrl(what) if ':' in what else QUrl.fromLocalFile(what))


def plain(text):
    """For places that Qt would read as formatted text, such as tooltips."""
    return f'<span>{html.escape(text)}</span>' if '<' in text else text


def label(text='', kind='', wrap=False):
    item = QLabel()
    item.setTextFormat(Qt.TextFormat.PlainText)     # Names and dialogue come off the screen. They are shown and never interpreted.
    item.setText(text)
    item.setObjectName(kind)
    item.setWordWrap(wrap)
    return item


class Elided(QLabel):
    """One line that shortens itself when there is no room."""
    def __init__(self, kind=''):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setObjectName(kind)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.full = ''

    def setText(self, text):
        self.full = ' '.join(text.split())
        self.fit()

    def fit(self):
        short = self.fontMetrics().elidedText(self.full, Qt.TextElideMode.ElideRight, max(40, self.width()))
        super().setText(short)
        self.setToolTip(plain(self.full) if short != self.full else '')

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


def button(text, action=None, kind='', tip=''):
    item = QPushButton(text)
    item.setObjectName(kind)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.setToolTip(tip)
    item.setFocusPolicy(Qt.FocusPolicy.TabFocus)     # No focus ring after a mouse click.
    if action:
        item.clicked.connect(lambda *_: action())
    return item


def tool(name, tip, action, colour=theme.TEXT, kind='', size=20):
    item = QToolButton()
    item.setObjectName(kind)
    item.setIcon(theme.icon(name, colour, size))
    item.setIconSize(QSize(size, size))
    item.setToolTip(tip)
    item.setAccessibleName(tip)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    item.clicked.connect(lambda *_: action())
    return item


def row(*items, gap=10, margins=(0, 0, 0, 0)):
    box = QHBoxLayout()
    box.setSpacing(gap)
    box.setContentsMargins(*margins)
    for item in items:
        if item is None:
            box.addStretch(1)
        elif isinstance(item, (QHBoxLayout, QVBoxLayout)):
            box.addLayout(item)
        else:
            box.addWidget(item)
    return box


def column(*items, gap=8, margins=(0, 0, 0, 0)):
    box = QVBoxLayout()
    box.setSpacing(gap)
    box.setContentsMargins(*margins)
    for item in items:
        if item is None:
            box.addStretch(1)
        elif isinstance(item, (QHBoxLayout, QVBoxLayout)):
            box.addLayout(item)
        else:
            box.addWidget(item)
    return box


def card(*items, gap=10, pad=20):
    frame = QFrame()
    frame.setObjectName('card')
    frame.setLayout(column(*items, gap=gap, margins=(pad, pad-2, pad, pad-2)))
    return frame


def empty(box):
    """Remove everything from a layout at once, so that nothing overlaps its replacement."""
    while item := box.takeAt(0):
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()


def rule():
    line = QFrame()
    line.setObjectName('rule')
    return line


def scroll(body):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(body)
    return area


class Switch(QAbstractButton):
    def __init__(self, name, on=False, changed=None):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setAccessibleName(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 28)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._at = float(on)
        self.slide = QPropertyAnimation(self, b'at', self)
        self.slide.setDuration(130)
        self.slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._move)
        if changed:
            self.clicked.connect(lambda *_: changed(self.isChecked()))

    def _move(self, on):
        self.slide.stop()
        self.slide.setEndValue(float(on))
        self.slide.start()

    def _get(self):
        return self._at

    def _set(self, value):
        self._at = value
        self.update()

    at = Property(float, _get, _set)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(2, 3, 42, 22)
        p.setPen(QColor(theme.GOLD) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(theme.mix('#3a5356', theme.GREEN, self._at))
        p.drawRoundedRect(box, 11, 11)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.mix(theme.TEXT, theme.BACK, self._at))
        p.drawEllipse(QRectF(5+20*self._at, 6, 16, 16))


class Dot(QWidget):
    """Status light. Breathes gently while listening."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(18, 18)
        self.colour, self.live, self.time = theme.MUTED, False, 0.

    def show_state(self, colour, live):
        self.colour, self.live = colour, live
        self.update()

    def tick(self):
        if self.live:
            self.time += .09
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if self.live:
            halo = QColor(self.colour)
            halo.setAlpha(round(45+35*math.sin(self.time)))
            size = 13+4*math.sin(self.time)
            p.setBrush(halo)
            p.drawEllipse(QRectF(9-size/2, 9-size/2, size, size))
        p.setBrush(QColor(self.colour))
        p.drawEllipse(QRectF(5, 5, 8, 8))


class Portrait(QWidget):
    """An initial on a colour that always belongs to the same character."""
    def __init__(self, size=44):
        super().__init__()
        self.setFixedSize(size, size)
        self.name = ''

    def show_name(self, name):
        self.name = name
        self.update()

    def paintEvent(self, _):
        draw_portrait(QPainter(self), 0, 0, self.width(), self.name)


def draw_portrait(p, x, y, size, name):
    p.save()
    p.translate(x, y)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pick = hashlib.sha256(name.casefold().encode('utf-8', 'replace')).digest()[0]
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(theme.PORTRAITS[pick % len(theme.PORTRAITS)] if name else '#35565a'))
    p.drawEllipse(0, 0, size, size)
    if name:
        p.setPen(QColor(theme.TEXT))
        p.setFont(theme.serif(round(size*.46), QFont.Weight.DemiBold))
        p.drawText(QRect(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, name[:1].upper())
    else:
        p.drawPixmap(round(size*.22), round(size*.22), theme.draw(theme.ICONS['now'], round(size*.56)))
    p.restore()


class Meter(QWidget):
    """A few bars that follow the actual loudness of the voice."""
    def __init__(self, bars=5):
        super().__init__()
        self.setFixedSize(bars*6, 26)
        self.bars = [0.]*bars

    def tick(self, level):
        target = min(1., level*6)
        self.bars = [*self.bars[1:], .55*target+.45*self.bars[-1]]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.GOLD))
        for i, value in enumerate(self.bars):
            height = 3+21*value
            p.drawRoundedRect(QRectF(i*6, 13-height/2, 3.2, height), 1.6, 1.6)


class Segments(QFrame):
    """Two to four choices that are visible at once."""
    picked = Signal(str)

    def __init__(self, options, value):
        super().__init__()
        self.setObjectName('segments')
        self.setStyleSheet(f'QFrame#segments{{background:{theme.BACK};border:1px solid {theme.LINE};border-radius:10px;}}'
                           f'QPushButton{{background:transparent;border:1px solid transparent;color:{theme.MUTED};padding:6px 14px;border-radius:8px;}}'
                           f'QPushButton:hover{{color:{theme.TEXT};}}'
                           f'QPushButton:checked{{background:{theme.RAISED};color:{theme.TEXT};border:1px solid {theme.LINE};}}'
                           f'QPushButton:focus{{border:1px solid {theme.GOLD};}}')
        self.group = QButtonGroup(self)
        self.items = {}
        box = row(gap=2, margins=(3, 3, 3, 3))
        for key, text in options:
            item = button(text, lambda key=key: self.picked.emit(key))
            item.setCheckable(True)
            item.setChecked(key == value)
            self.group.addButton(item)
            self.items[key] = item
            box.addWidget(item)
        self.setLayout(box)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Maximum)

    def choose(self, key):
        if key in self.items:
            self.items[key].setChecked(True)


class Slide(QSlider):
    """Ignores the wheel, so scrolling a page never changes a setting."""
    def __init__(self, name, low, high, value, changed, step=1):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(low, high)
        self.setSingleStep(step)
        self.setPageStep(step*5)
        self.setValue(value)
        self.setAccessibleName(name)
        self.valueChanged.connect(changed)

    def wheelEvent(self, event):
        event.ignore()


class Choice(QComboBox):
    def __init__(self, name, options, value, changed):
        super().__init__()
        self.setAccessibleName(name)
        for key, text in options:
            self.addItem(text, key)
        self.setCurrentIndex(max(0, self.findData(value)))
        self.activated.connect(lambda *_: changed(self.currentData()))

    def wheelEvent(self, event):
        event.ignore()

    def paintEvent(self, event):
        super().paintEvent(event)
        QPainter(self).drawPixmap(self.width()-26, self.height()//2-9, theme.draw(theme.ICONS['down'], 18, theme.MUTED))
