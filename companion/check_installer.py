"""Opens the app from its own installer, as a person does after an update.

Only for a GitHub machine: it replaces the app's Python and ends every open copy of the app.
Not part of the package. Setup made with "ISCC /DCheck" opens the app without anyone clicking.
"""
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
PIPE = 'Kikoskia.LOTROVoiceNext'


def guarded(command):
    """Run a program that may not follow folder links made without administrator rights, like one opened by Setup 6.7."""
    policy = ctypes.c_uint32(1)
    if not ctypes.WinDLL('kernel32').SetProcessMitigationPolicy(16, ctypes.byref(policy), 4):
        print('This Windows has no such protection')
        return 99
    return subprocess.call(command)


def as_person(command):
    """Run a command line without the administrator rights this machine always has."""
    from ctypes import wintypes as w
    kernel, security = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('advapi32', use_last_error=True)

    class Startup(ctypes.Structure):
        _fields_ = [('size', w.DWORD), ('names', w.LPWSTR*3), ('numbers', w.DWORD*8), ('show', w.WORD), ('more', w.WORD),
                    ('rest', ctypes.c_void_p), ('pipes', w.HANDLE*3)]

    class Started(ctypes.Structure):
        _fields_ = [('process', w.HANDLE), ('thread', w.HANDLE), ('ids', w.DWORD*2)]

    class Label(ctypes.Structure):
        _fields_ = [('sid', ctypes.c_void_p), ('attributes', w.DWORD)]

    def sure(result):
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
    kernel.GetCurrentProcess.restype = w.HANDLE
    handle, pointer = ctypes.POINTER(w.HANDLE), ctypes.c_void_p
    security.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, handle]
    security.CreateRestrictedToken.argtypes = [w.HANDLE, w.DWORD, *[w.DWORD, pointer]*3, handle]
    security.ConvertStringSidToSidW.argtypes = [w.LPCWSTR, pointer]
    security.SetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, pointer, w.DWORD]
    security.CreateProcessAsUserW.argtypes = [w.HANDLE, w.LPCWSTR, w.LPWSTR, pointer, pointer, w.BOOL, w.DWORD, pointer,
                                              w.LPCWSTR, pointer, pointer]
    own, less, sid, code = w.HANDLE(), w.HANDLE(), pointer(), w.DWORD()
    sure(security.OpenProcessToken(kernel.GetCurrentProcess(), 0xF01FF, ctypes.byref(own)))
    sure(security.CreateRestrictedToken(own, 4, 0, None, 0, None, 0, None, ctypes.byref(less)))
    sure(security.ConvertStringSidToSidW('S-1-16-8192', ctypes.byref(sid)))      # The level of an ordinary program.
    label = Label(sid, 0x20)
    sure(security.SetTokenInformation(less, 25, ctypes.byref(label), ctypes.sizeof(label)))
    begin, process = Startup(size=ctypes.sizeof(Startup)), Started()
    sure(security.CreateProcessAsUserW(less, None, ctypes.create_unicode_buffer(command), None, None, False, 0x08000000, None,
                                       None, ctypes.byref(begin), ctypes.byref(process)))
    kernel.WaitForSingleObject(w.HANDLE(process.process), 30_000)
    kernel.GetExitCodeProcess(w.HANDLE(process.process), ctypes.byref(code))
    return code.value


def is_open():
    return any(PIPE in name for name in os.listdir(r'\\.\pipe'))


def end():
    subprocess.run(['powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
                    r"Where-Object CommandLine -Match '\bapp\.py' | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"], check=True)
    until(lambda: not is_open(), 15, 'the app to end')


def until(condition, seconds, what):
    limit = time.monotonic()+seconds
    while not condition():
        assert time.monotonic() < limit, f'Waited {seconds} s for {what}'
        time.sleep(.3)


def main(setup, folder):
    base = Path(os.environ['LOCALAPPDATA'])/'LOTRO Voice Next'
    room, uv = base/'runtime-020', base/'tools'/'uv.exe'
    python = room/'Scripts'/'python.exe'
    env = dict(os.environ, UV_PYTHON_INSTALL_DIR=str(base/'python'), UV_CACHE_DIR=str(base/'download-cache'))

    def home():
        lines = (room/'pyvenv.cfg').read_text('utf-8').splitlines()
        return Path(next(line.split('=', 1)[1].strip() for line in lines if line.startswith('home')))

    def start(*options):
        began = time.monotonic()
        code = subprocess.run([setup, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={folder}', *options]).returncode
        return code, began

    def opened(began, what):
        until(is_open, 150, f'the app, {what}')
        time.sleep(3)
        assert is_open(), f'The app closed by itself, {what}'
        print(f'Opened by the installer, {what}, after {time.monotonic()-began-3:.1f} s')

    # What versions up to 0.9.1 set up, on the computer of someone without administrator rights.
    subprocess.run([uv, '--no-config', 'venv', '--clear', '--managed-python', '--python', '3.12', room], env=env, check=True)
    subprocess.run([uv, '--no-config', 'pip', 'install', '-q', '--only-binary', ':all:', '--python', python,
                    '-r', HERE/'requirements.txt'], env=env, check=True)
    link = home()
    target = link.resolve()
    print('Python is reached through', link.name, '->', target.name)
    if os.path.isjunction(link):
        link.rmdir()
        code = as_person(f'cmd.exe /d /c mklink /J "{link}" "{target}"')
        assert link.exists() and os.path.isjunction(link), f'The link was not made again, {code}'
    assert subprocess.call([python, '-c', '']) == 0
    blocked = subprocess.run([sys.executable, __file__, 'guarded', str(python), '-c', ''], capture_output=True, text=True)
    print('Opened by Setup 6.7 it says:', blocked.returncode, (blocked.stdout+blocked.stderr).strip() or 'nothing, it works')

    shutil.copyfile(HERE/'Fresh copy'/'requirements.txt', room/'ready.txt')
    _, began = start()
    opened(began, 'after an update')
    assert home() == link, 'It was set up again without need'
    code, _ = start()
    assert code, 'The installer did not notice the open app'
    print('The installer noticed the open app')
    end()

    _, began = start('/REDIRECTIONGUARD')       # Whatever opens it: what is out of reach is set up again.
    opened(began, 'with the protection')
    print('Python is now', home().name)
    if blocked.returncode not in (0, 99):
        assert home() != link, 'The protection had no effect, so this showed nothing'
    end()


if __name__ == '__main__':
    if sys.argv[1] == 'guarded':
        sys.exit(guarded(sys.argv[2:]))
    main(*sys.argv[1:])
