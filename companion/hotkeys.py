"""Global shortcuts. Windows requires registration and messages on one thread."""
import ctypes
from ctypes import wintypes
import threading

import controls
import screen

HOTKEY, WAKE = 0x312, 0x8001      # A shortcut was pressed, and our own "look again".


class Hotkeys:
    """Sleeps inside Windows until a shortcut is pressed."""
    def __init__(self, keys, notify):
        self.keys, self.notify = keys, notify
        self.changed = True
        self.closed = False
        self.thread = None

    def start(self):
        if screen.user:
            self.running = threading.Event()
            threading.Thread(target=self.run, name='shortcuts', daemon=True).start()
            self.running.wait(2)
        return self

    def wake(self):
        if self.thread:
            screen.user.PostThreadMessageW(self.thread, WAKE, 0, 0)

    def rebind(self, keys):
        self.keys, self.changed = keys, True
        self.wake()

    def close(self):
        self.closed = True
        self.wake()

    def run(self):
        user, msg, bound = screen.user, wintypes.MSG(), {}
        user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)     # Creates the queue that others post to.
        self.thread = screen.kernel.GetCurrentThreadId()
        self.running.set()
        while not self.closed:
            if self.changed:
                self.changed = False
                bound, failed = controls.register(user, self.keys, bound)
                self.notify('keys', failed)
            if user.GetMessageW(ctypes.byref(msg), None, 0, 0) <= 0:
                break
            if msg.message == HOTKEY and bound.get(msg.wParam) == (msg.lParam & 0xf, (msg.lParam >> 16) & 0xffff):
                self.notify('key', msg.wParam-114)
        controls.register(user, [], bound)
