"""Global shortcuts. Windows requires registration and messages on one thread."""
import ctypes
from ctypes import wintypes
import threading
import time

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
        self.mouse = threading.Event()      # There may be a mouse button to watch.

    def start(self):
        if screen.user:
            self.running = threading.Event()
            threading.Thread(target=self.run, name='shortcuts', daemon=True).start()
            threading.Thread(target=self.watch, name='mouse', daemon=True).start()
            self.running.wait(2)
        return self

    def wake(self):
        if self.thread:
            screen.user.PostThreadMessageW(self.thread, WAKE, 0, 0)

    def rebind(self, keys):
        self.keys, self.changed = keys, True
        self.wake()
        self.mouse.set()

    def close(self):
        self.closed = True
        self.wake()
        self.mouse.set()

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

    def watch(self):
        """Windows has no shortcuts for mouse buttons. So look at them, without standing in their way."""
        held = {}
        while not self.closed:
            wanted = {controls.MOUSE[key]: action for action, key in enumerate(self.keys) if key in controls.MOUSE}
            if not wanted:
                self.mouse.wait()
                self.mouse.clear()
                continue
            for button, action in wanted.items():
                state = screen.user.GetAsyncKeyState(button)
                down = bool(state & 0x8000)
                # The last bit tells of a click that began and ended since the last look.
                if (down or state & 1) and not held.get(button) and screen.game():
                    self.notify('key', action)
                held[button] = down
            time.sleep(.02)
