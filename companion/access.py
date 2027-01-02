"""Windows permissions: files of our own that we may not read, and starting as administrator.

The app needs no special rights. But files that were made by a copy started as
administrator could be closed to a normal start. Windows then has to be asked once.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

WINDOWS = sys.platform == 'win32'
QUIET = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def denied(exc):
    return isinstance(exc, PermissionError) or getattr(exc, 'winerror', None) == 5


def locked(root):
    """The entries of our data folder that hold something unreadable."""
    def closed(path):
        try:
            if path.is_dir():
                return any(closed(p) for p in sorted(path.iterdir())[:200] if p.is_file())
            with path.open('rb'):
                return False
        except OSError as exc:
            return denied(exc)
    return [path for path in sorted(Path(root).iterdir()) if closed(path)]


def commands(paths, owner):
    """Give the files back to this person, with the ordinary permissions of the folder around them."""
    for path in paths:
        yield f'icacls "{path}" /setowner "{owner}" /t /c /q'
        yield f'icacls "{path}" /reset /t /c /q'


def account():
    """Who we are, as Windows identifies people. Names may be translated or belong to two accounts."""
    line = subprocess.run(['whoami', '/user', '/fo', 'csv', '/nh'], capture_output=True, text=True, creationflags=QUIET).stdout
    return '*'+line.strip().rsplit(',', 1)[-1].strip('"')


def administrator():
    if not WINDOWS:
        return False
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def elevated(program, arguments, wait=False, show=0):
    """Run a program as administrator, after Windows has asked. False when that was declined."""
    import ctypes
    from ctypes import wintypes as w

    class Info(ctypes.Structure):
        _fields_ = [('size', w.DWORD), ('mask', w.ULONG), ('window', w.HWND), ('verb', w.LPCWSTR), ('file', w.LPCWSTR),
                    ('parameters', w.LPCWSTR), ('folder', w.LPCWSTR), ('show', ctypes.c_int), ('instance', w.HINSTANCE),
                    ('list', ctypes.c_void_p), ('name', w.LPCWSTR), ('key', w.HKEY), ('hotkey', w.DWORD),
                    ('icon', w.HANDLE), ('process', w.HANDLE)]
    info = Info(ctypes.sizeof(Info), 0x40, None, 'runas', str(program), arguments, None, show)
    shell, kernel = ctypes.WinDLL('shell32'), ctypes.WinDLL('kernel32')
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        return False
    if info.process:
        if wait:
            kernel.WaitForSingleObject(w.HANDLE(info.process), 180_000)
        kernel.CloseHandle(w.HANDLE(info.process))
    return True


def repair(root):
    """Make our own files readable again. Returns whether they are."""
    paths = locked(root)
    if paths:
        line = ' & '.join(commands(paths, account()))
        if administrator():
            subprocess.run(f'cmd.exe /d /s /c "{line}"', capture_output=True, creationflags=QUIET)
        elif not elevated('cmd.exe', f'/d /s /c "{line}"', wait=True):
            return False
    return not locked(root)


def wanted(root):
    """The person chose to start the app as administrator."""
    try:
        return json.loads((Path(root)/'settings.json').read_text('utf-8')).get('admin') is True
    except (OSError, ValueError, AttributeError):
        return False


def restart():
    """Start again as administrator. False when Windows or the person said no; then this copy carries on."""
    arguments = subprocess.list2cmdline([os.path.abspath(sys.argv[0]), *sys.argv[1:]])
    return elevated(sys.executable, arguments, show=1)
