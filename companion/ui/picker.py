"""Mark the dialogue on a still picture of the game."""
import time

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QDialog, QWidget

import controls
import screen
from ui import theme
from ui.widgets import button, column, label, row


class Canvas(QWidget):
    def __init__(self, pixmap, done):
        super().__init__()
        self.pixmap, self.done = pixmap, done
        self.setFixedSize(pixmap.deviceIndependentSize().toSize())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.start = self.end = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.pixmap)
        if self.start:
            box = QRect(self.start, self.end).normalized()
            p.fillRect(box, QColor(232, 195, 119, 50))
            p.setPen(QPen(QColor(theme.GOLD), 2))
            p.drawRect(box)

    def mousePressEvent(self, event):
        self.start = self.end = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self.start:
            self.end = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if self.start:
            self.end = event.position().toPoint()
            self.done((self.start.x(), self.start.y()), (self.end.x(), self.end.y()), (self.width(), self.height()))


class Picker(QDialog):
    WAIT = 30

    def __init__(self, host, name=False):
        super().__init__(host)
        self.host, self.name = host, name
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)      # It holds a picture of the whole screen.
        self.setWindowTitle('Mark the name' if name else 'Mark the dialogue')
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.look)

    def begin(self):
        self.deadline = time.monotonic()+self.WAIT
        self.host.toast('Switch to the game and leave the quest open. A picture of it will appear here.')
        self.timer.start(200)

    def look(self):
        if time.monotonic() > self.deadline:
            self.timer.stop()
            self.host.toast('The game did not come to the front. Try again when it is open.')
            self.deleteLater()
            return
        window = screen.game()
        if not window:
            return
        try:
            image = screen.frame(window)
        except OSError:
            return
        if image is None:
            return
        self.timer.stop()
        self.window_size = window[3:]
        self.offer(image)

    def offer(self, image):
        data = image.convert('RGBA').tobytes('raw', 'RGBA')
        shot = QImage(data, image.width, image.height, image.width*4, QImage.Format.Format_RGBA8888).copy()
        room = self.screen().availableGeometry().size()*.8
        ratio = self.devicePixelRatioF()
        pixmap = QPixmap.fromImage(shot).scaled(room*ratio, Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation)
        pixmap.setDevicePixelRatio(ratio)
        self.note = label('Drag over the speaker name.' if self.name else 'Drag around the dialogue text.', 'head')
        self.setLayout(column(row(self.note, None, button('Cancel', self.reject)), Canvas(pixmap, self.finish),
                              gap=12, margins=(16, 14, 16, 16)))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.show()
        self.raise_()
        self.activateWindow()

    def finish(self, start, end, size):
        area = controls.rectangle(start, end, size, self.window_size, self.name)
        if not area:
            self.note.setText('That is too small. Drag a larger area.')
            return
        core = self.host.core
        core.set('name_region' if self.name else 'region', area)
        core.set('use_region', True)
        self.host.toast('Saved. Return to the game to hear the quest.')
        self.accept()
