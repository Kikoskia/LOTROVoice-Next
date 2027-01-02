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
    from test_access import ordinary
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
    linked = os.path.isjunction(link)
    if linked:
        import _winapi
        link.rmdir()
        with ordinary():
            _winapi.CreateJunction(str(target), str(link))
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
