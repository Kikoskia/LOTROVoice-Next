"""LOTRO Voice Next. Opens, prepares itself and starts listening."""
import sys
# Python looks in the folder of the program first. Put it last, so that a file that somebody has placed there, such as
# a traceback.py in a folder of downloads, can never stand in for a part of Python.
if sys.path and __name__ == '__main__':
    sys.path.append(sys.path.pop(0))

from contextlib import suppress     # noqa: E402
import faulthandler
import os
import threading
import time
import traceback

# These would let any other program choose what Qt loads into this one.
for setting in ('QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH', 'QT_QPA_PLATFORMTHEME'):
    os.environ.pop(setting, None)

# Must come first. The Windows text reader carries an older C++ runtime, and Qt
# crashes when that copy is already loaded.
import PySide6.QtCore  # noqa: F401

import access
import core
import priority
import screen
from hotkeys import Hotkeys

VERSION = '0.9.6 preview'
IDENTITY = 'Kikoskia.LOTROVoiceNext'


def record(root):
    """Write unexpected errors to a small log. It holds code locations, never dialogue."""
    path = root/'companion.log'
    with suppress(OSError):
        if path.exists() and path.stat().st_size > 200_000:
            path.unlink()

    def write(kind, error, trace):
        with suppress(OSError):
            with path.open('a', encoding='utf-8') as out:
                out.write(time.strftime('%Y-%m-%d %H:%M:%S ')+VERSION+'\n'
                          + ''.join(traceback.format_tb(trace))+f'{kind.__name__}\n\n')
        if sys.stderr:
            traceback.print_exception(kind, error, trace)
    with suppress(OSError):
        # Crashes inside a library never reach Python, so they get a file of their own.
        crashes = (root/'crash.log').open('a', encoding='utf-8')
        faulthandler.enable(crashes)
    sys.excepthook = write
    threading.excepthook = lambda args: write(args.exc_type, args.exc_value, args.exc_traceback)


def already_running():
    """Ask an open copy to come forward. Returns False when this is the first."""
    from PySide6.QtNetwork import QLocalSocket
    socket = QLocalSocket()
    socket.connectToServer(IDENTITY)
    if not socket.waitForConnected(300):
        return False
    socket.write(b'show')
    socket.waitForBytesWritten(300)
    return True


def announce():
    """Let the installer see that the app is open, even when the app has more rights than the installer."""
    import ctypes
    from ctypes import wintypes as w

    class Attributes(ctypes.Structure):
        _fields_ = [('size', w.DWORD), ('descriptor', ctypes.c_void_p), ('inherit', w.BOOL)]
    kernel, security = ctypes.WinDLL('kernel32'), ctypes.WinDLL('advapi32')
    descriptor = ctypes.create_string_buffer(64)
    security.InitializeSecurityDescriptor(descriptor, 1)
    security.SetSecurityDescriptorDacl(descriptor, True, None, False)      # Anyone may see it. There is nothing to change.
    kernel.CreateMutexW.restype = w.HANDLE
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, w.BOOL, w.LPCWSTR]
    # It is gone when the program ends.
    return kernel.CreateMutexW(ctypes.byref(Attributes(ctypes.sizeof(Attributes), ctypes.addressof(descriptor), False)),
                               False, IDENTITY)


def build(root, sink=None, begin=lambda companion: None):
    """Everything except the event loop. The checks use this too."""
    from PySide6.QtCore import QObject, Signal

    class Bridge(QObject):
        """Carries news from worker threads over to the interface."""
        news = Signal(str, object)

        def tell(self, kind, value=None):
            self.news.emit(kind, value)
    bridge = Bridge()
    companion = core.Companion(root, bridge.tell, sink)
    begin(companion)        # The voices open while the window is still being drawn.
    from ui.window import Window
    window = Window(companion, bridge, VERSION)
    window.bridge = bridge
    return companion, window


def application(arguments):
    from PySide6.QtWidgets import QApplication
    from ui import theme
    app = QApplication(arguments)
    app.setApplicationName('LOTRO Voice Next')
    app.setStyle('Fusion')
    font = app.font()
    font.setFamilies(theme.SANS)
    app.setFont(font)
    app.setStyleSheet(theme.SHEET)
    app.setWindowIcon(theme.app_icon())
    app.setQuitOnLastWindowClosed(False)
    return app


def main():
    if screen.WINDOWS:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(IDENTITY)
    app = application(sys.argv)
    if already_running():
        return 0
    if screen.WINDOWS and access.wanted(core.data_folder()) and access.limited() and access.restart():
        return 0        # The copy with more rights takes over.
    if screen.WINDOWS:
        announce()
        with suppress(OSError, AttributeError):
            priority.steady()
    from PySide6.QtNetwork import QLocalServer
    QLocalServer.removeServer(IDENTITY)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.WorldAccessOption)    # So that a normal start finds it, too.
    server.listen(IDENTITY)
    def begin(companion):
        record(companion.root)
        companion.start()
    companion, window = build(core.data_folder(), begin=begin)
    last = [0.]

    def called():
        """Another start of the app. Any program could do that, so it may not do it all the time."""
        server.nextPendingConnection().deleteLater()
        if time.monotonic()-last[0] > 2:
            last[0] = time.monotonic()
            window.reveal()
    server.newConnection.connect(called)
    keys = Hotkeys(companion.prefs['shortcuts'], window.bridge.tell).start()
    window.rebind = lambda: keys.rebind(companion.prefs['shortcuts'])
    window.show()
    try:
        return app.exec()
    finally:
        keys.close()
        companion.close()
        from ui import theme
        theme.draw.cache_clear()        # Pictures must go before the application does.
        theme.icon.cache_clear()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as problem:
        if screen.WINDOWS and not sys.stderr:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f'The app could not open.\n\n{problem}', 'LOTRO Voice Next', 0x10)
        raise
