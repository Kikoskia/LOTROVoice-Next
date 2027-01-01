"""Global shortcuts. Windows requires registration and messages on one thread."""
import ctypes
from ctypes import wintypes
import threading

import controls
import screen


class Hotkeys:
    def __init__(self, keys, notify):
        self.keys, self.notify = keys, notify
        self.changed = threading.Event()
        self.changed.set()
        self.closed = False

    def start(self):
        if screen.user:
            threading.Thread(target=self.run, name='shortcuts', daemon=True).start()
        return self

    def rebind(self, keys):
        self.keys = keys
        self.changed.set()

    def close(self):
        self.closed = True
        self.changed.set()

    def run(self):
        user, msg, bound = screen.user, wintypes.MSG(), {}
        while not self.closed:
            if self.changed.is_set():
                self.changed.clear()
                bound, failed = controls.register(user, self.keys, bound)
                self.notify('keys', failed)
            while user.PeekMessageW(ctypes.byref(msg), None, 0x312, 0x312, 1):
                if bound.get(msg.wParam) == (msg.lParam & 0xf, (msg.lParam >> 16) & 0xffff):
                    self.notify('key', msg.wParam-114)
            self.changed.wait(.04)
        controls.register(user, [], bound)
