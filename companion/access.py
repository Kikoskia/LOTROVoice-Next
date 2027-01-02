"""Windows permissions: files of our own that we may not read, and starting as administrator.

The app asks to start as administrator, which can be switched off: it also works without.
Files that were made by a copy with more rights could be closed to a normal start, though.
Windows then has to be asked once to open them again.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

WINDOWS = sys.platform == 'win32'
QUIET = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def system(*name):
    """A program of Windows by its full path, so that another one of the same name can never run in its place."""
    if not WINDOWS:
        return os.path.join('', *name)
    import ctypes
    folder = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetSystemDirectoryW(folder, 260)
    return os.path.join(folder.value, *name)


def denied(exc):
    """Not allowed, as opposed to being in use by another program."""
    return isinstance(exc, PermissionError) and getattr(exc, 'winerror', None) in (None, 5)


def locked(root, most=300):
    """The entries of our data folder that hold something unreadable. Looks at the first files of each."""
    def closed(path):
        nonlocal left
        try:
            if path.is_dir():
                return any(left > 0 and closed(p) for p in sorted(path.iterdir()))
            left -= 1
            with path.open('rb'):
                return False
        except OSError as exc:
            return denied(exc)
    found = []
    for path in sorted(Path(root).iterdir()):
        left = most
        if closed(path):
            found.append(path)
    return found


def entry(root, exc):
    """The entry of our data folder that an error is about, or None."""
    try:
        return Path(root)/Path(exc.filename).relative_to(root).parts[0]
    except (AttributeError, TypeError, ValueError, IndexError):
        return None


def commands(paths, owner):
    """Give the files back to this person, with the ordinary permissions of the folder around them."""
    tool = system('icacls.exe')
    for path in paths:
        # /l: a link is a link, and never the way to files elsewhere. A % would be a variable of the command line.
        if '%' not in str(path) and not (path.is_symlink() or path.is_junction()):
            yield f'{tool} "{path}" /setowner "{owner}" /t /c /l /q'
            yield f'{tool} "{path}" /reset /t /c /l /q'


def account():
    """Who we are, as Windows identifies people. Names may be translated or belong to two accounts."""
    line = subprocess.run([system('whoami.exe'), '/user', '/fo', 'csv', '/nh'], capture_output=True, text=True, creationflags=QUIET).stdout
    return '*'+line.strip().rsplit(',', 1)[-1].strip('"')


def administrator():
    if not WINDOWS:
        return False
    import ctypes
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def limited():
    """This person is an administrator, but this start has ordinary rights.

    Only then does it make sense to ask. Anyone else would have to name another account,
    and the app would open there, with other settings and voices.
    """
    if not WINDOWS:
        return False
    import ctypes
    from ctypes import wintypes as w
    kernel, security = ctypes.WinDLL('kernel32'), ctypes.WinDLL('advapi32')
    kernel.GetCurrentProcess.restype = w.HANDLE
    security.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    security.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
    token, kind, size = w.HANDLE(), w.DWORD(), w.DWORD()
    if not security.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
        return False
    known = security.GetTokenInformation(token, 18, ctypes.byref(kind), 4, ctypes.byref(size))
    kernel.CloseHandle(token)
    return bool(known) and kind.value == 3      # 1: no such distinction, 2: has the rights, 3: could get them.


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


def repair(root, named=None):
    """Make our own files readable again, above all the entry an error named. Returns whether they are."""
    paths = sorted({*locked(root), *([named] if named and named.exists() else [])})
    if paths:
        line = ' & '.join(commands(paths, account()))
        if not line:
            return False
        if administrator():
            subprocess.run(f'"{system("cmd.exe")}" /d /s /c "{line}"', capture_output=True, creationflags=QUIET)
        elif not elevated(system('cmd.exe'), f'/d /s /c "{line}"', wait=True):
            return False
    return not locked(root)


def wanted(root):
    """Start as administrator, unless the person switched that off."""
    try:
        return json.loads((Path(root)/'settings.json').read_text('utf-8')).get('admin') is not False
    except (OSError, ValueError, AttributeError, RecursionError):
        return True


def restart():
    """Start again as administrator. False when Windows or the person said no; then this copy carries on."""
    # -E and -s: nothing that another program may have set changes which files Python loads.
    arguments = subprocess.list2cmdline(['-E', '-s', os.path.abspath(sys.argv[0]), *sys.argv[1:]])
    return elevated(sys.executable, arguments, show=1)
