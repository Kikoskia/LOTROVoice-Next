"""A stand-in for the game: a real window with a moving world and drawn quest windows.

The check starts it under the name of the game's own program. It takes one command
per line and answers with the moment at which the change was on screen.
"""
import json
import queue
import sys
import threading
import time

# Everything must be loaded before a thread begins to wait for input. Windows would block otherwise.
import numpy as np
from PIL import Image
from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

import stage


class Game(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Stand-in game')
        area = QApplication.primaryScreen().geometry()
        self.size_ = area.width(), area.height()
        self.world = self.convert(stage.scenery(self.size_, 'moving'))
        self.sheet = None
        self.answer = None
        self.step = 0
        self.orders = queue.Queue()
        threading.Thread(target=self.listen, daemon=True).start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)

    @staticmethod
    def convert(image):
        data = image.convert('RGBA').tobytes()
        return QImage(data, image.width, image.height, image.width*4, QImage.Format.Format_RGBA8888).copy()

    def listen(self):
        for line in sys.stdin:
            self.orders.put(json.loads(line))
        self.orders.put(dict(do='quit'))

    def tick(self):
        self.step += 1
        while not self.orders.empty():
            order = self.orders.get()
            if order['do'] == 'quit':
                return QApplication.quit()
            if order['do'] == 'front':
                self.front()
                print(json.dumps(dict(at=time.perf_counter())), flush=True)
                continue
            self.sheet = None
            if order['do'] in ('quest', 'plain'):
                # A picture with only the window in it. The rest stays see-through.
                blank = Image.new('RGB', self.size_, '#010203')
                if order['do'] == 'quest':
                    zoom = min(1., self.size_[0]/1120, self.size_[1]/860)
                    stage.quest(blank, order['text'], (round(40*zoom), round(30*zoom)), zoom, order.get('size', 17))
                else:
                    stage.plain(blank, order['name'], order['text'])
                clear = blank.convert('RGBA')
                pixels = np.array(clear)
                pixels[(pixels[:, :, :3] == (1, 2, 3)).all(axis=2)] = 0
                self.sheet = self.convert(Image.fromarray(pixels))
            self.answer = True
        self.update()

    def front(self):
        if sys.platform != 'win32':
            return
        import ctypes
        user = ctypes.windll.user32
        user.keybd_event(0x87, 0, 0, 0)     # Windows lets a program to the front after a key press. This is F24.
        user.keybd_event(0x87, 0, 2, 0)
        user.SetForegroundWindow(ctypes.c_void_p(int(self.winId())))

    def paintEvent(self, _):
        painter = QPainter(self)
        shift = self.step*7 % self.size_[0]     # The world never stands still.
        painter.drawImage(-shift, 0, self.world)
        painter.drawImage(self.size_[0]-shift, 0, self.world)
        if self.sheet:
            painter.drawImage(0, 0, self.sheet)
        painter.end()
        if self.answer:
            self.answer = None
            print(json.dumps(dict(at=time.perf_counter())), flush=True)


if __name__ == '__main__':
    app = QApplication(sys.argv)
    game = Game()
    game.showFullScreen()
    game.front()
    sys.exit(app.exec())
