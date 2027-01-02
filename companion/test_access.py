"""Our own files stay readable, however the app was started."""
import contextlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import access
from health import workspace

WINDOWS = sys.platform == 'win32'


def rights(path):
    return subprocess.run(['icacls', str(path)], capture_output=True, text=True).stdout


def given_to_administrators(path):
    """Windows makes them the owner of what a program with their rights creates, on most computers."""
    subprocess.run(['icacls', str(path), '/setowner', '*S-1-5-32-544', '/t', '/q'], capture_output=True, check=True)


@contextlib.contextmanager
def ordinary(level=None):
    """What a start without administrator rights would be allowed to do. Only for this thread.

    level: also the integrity level of an ordinary program, S-1-16-8192.
    """
    import ctypes
    from ctypes import wintypes as w
    kernel, security = ctypes.WinDLL('kernel32'), ctypes.WinDLL('advapi32')
    kernel.GetCurrentProcess.restype = w.HANDLE
    handle = ctypes.POINTER(w.HANDLE)
    security.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, handle]
    security.CreateRestrictedToken.argtypes = [w.HANDLE, w.DWORD, *[w.DWORD, ctypes.c_void_p]*3, handle]
    security.ImpersonateLoggedOnUser.argtypes = [w.HANDLE]
    own, less = w.HANDLE(), w.HANDLE()
    assert security.OpenProcessToken(kernel.GetCurrentProcess(), 0xF01FF, ctypes.byref(own))
    assert security.CreateRestrictedToken(own, 4, 0, None, 0, None, 0, None, ctypes.byref(less))
    if level:
        class Label(ctypes.Structure):
            _fields_ = [('sid', ctypes.c_void_p), ('attributes', w.DWORD)]
        security.ConvertStringSidToSidW.argtypes = [w.LPCWSTR, ctypes.c_void_p]
        security.SetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        sid = ctypes.c_void_p()
        assert security.ConvertStringSidToSidW(level, ctypes.byref(sid))
        label = Label(sid, 0x20)
        assert security.SetTokenInformation(less, 25, ctypes.byref(label), ctypes.sizeof(label))
    assert security.ImpersonateLoggedOnUser(less)
    try:
        yield
    finally:
        security.RevertToSelf()
        kernel.CloseHandle(own)
        kernel.CloseHandle(less)


class Access(unittest.TestCase):
    def setUp(self):
        room = workspace(tempfile.gettempdir(), 'lvn-test-')    # A folder from tempfile would be closed itself.
        self.root = room.__enter__()
        self.addCleanup(room.__exit__, None, None, None)

    def test_a_workspace_leaves_only_what_was_moved_out(self):
        with self.assertRaises(ValueError), workspace(self.root) as folder:
            (folder/'half').write_text('x')
            (folder/'kept').write_text('y')
            (folder/'kept').rename(self.root/'kept')
            raise ValueError
        self.assertEqual([p.name for p in self.root.iterdir()], ['kept'])

    def test_what_is_closed_is_found(self):
        (self.root/'voices').mkdir()
        for name in ('voices/model', 'voices/words', 'settings'):
            (self.root/name).write_text('x')
        self.assertEqual(access.locked(self.root), [])
        real = Path.open
        def opened(path, *rest, **options):
            if path.name == 'model':
                raise PermissionError(13, 'Access is denied')
            return real(path, *rest, **options)
        with patch.object(Path, 'open', opened):
            self.assertEqual([p.name for p in access.locked(self.root)], ['voices'])
        line, *_ = access.commands([Path('C:/Users/A & B/data')], '*S-1-5-21-1')
        self.assertIn('B', line.split('"')[1])

    def test_the_choice_to_start_as_administrator(self):
        self.assertTrue(access.wanted(self.root))       # The first start has no settings yet.
        for text, expected in (('{"admin": false}', False), ('{"admin": true}', True), ('{}', True), ('[]', True), ('{', True)):
            (self.root/'settings.json').write_text(text)
            self.assertEqual(access.wanted(self.root), expected, text)

    def test_the_entry_an_error_is_about(self):
        about = lambda name: access.entry(self.root, PermissionError(13, 'Access is denied', name))
        self.assertEqual(about(str(self.root/'voices'/'model.onnx')), self.root/'voices')
        for other in (None, '/elsewhere/file', str(self.root), 7):
            self.assertIsNone(about(other))
        self.assertIsNone(access.entry(self.root, ValueError()))

    def test_in_use_is_not_denied(self):
        busy = PermissionError(13, 'in use')
        busy.winerror = 32
        self.assertFalse(access.denied(busy))
        self.assertTrue(access.denied(PermissionError(13, 'Access is denied')))

    @unittest.skipUnless(WINDOWS, 'Windows permissions')
    def test_who_is_asked(self):
        self.assertFalse(access.limited() and access.administrator())

    @unittest.skipUnless(WINDOWS and access.administrator(), 'Windows would ask somebody')
    def test_starting_again_with_more_rights(self):
        proof = self.root/'a proof'
        code = 'import sys; open(sys.argv[1], "w").write("started")'
        self.assertTrue(access.elevated(sys.executable, subprocess.list2cmdline(['-c', code, str(proof)]), wait=True))
        self.assertEqual(proof.read_text(), 'started')

    @unittest.skipUnless(WINDOWS and access.administrator(), 'Needs the rights it takes away')
    def test_a_normal_start_reads_what_an_administrator_unpacked(self):
        with workspace(self.root) as folder:
            (folder/'voices').mkdir()
            (folder/'voices'/'model').write_text('x')
            (folder/'voices').rename(self.root/'voices')
        given_to_administrators(self.root/'voices')
        with ordinary():
            self.assertEqual(access.locked(self.root), [])
            self.assertEqual((self.root/'voices'/'model').read_text(), 'x')

    @unittest.skipUnless(WINDOWS and access.administrator(), 'Needs the rights it takes away')
    def test_closed_files_are_repaired(self):
        """Exactly what versions before 0.9.1 left behind, in a folder whose name is awkward for a command line."""
        voices = self.root/'voices & more'
        with tempfile.TemporaryDirectory(dir=self.root) as folder:
            (Path(folder)/'voices'/'deep').mkdir(parents=True)
            for name in ('words', 'deep/model'):
                (Path(folder)/'voices'/name).write_text('x')
            (Path(folder)/'voices').rename(voices)
        given_to_administrators(voices)
        with ordinary():
            found = access.locked(self.root)
            with self.assertRaises(PermissionError) as caught:
                (voices/'words').is_file()
        self.assertEqual(found, [voices], rights(voices))
        print('A normal start gets:', str(caught.exception).split(':')[0])
        self.assertEqual(access.entry(self.root, caught.exception), voices)
        self.assertTrue(access.repair(self.root, voices))       # Here nothing looks closed, it has to be named.
        with ordinary():
            found = access.locked(self.root)
        self.assertEqual(found, [], rights(voices))
        with ordinary():
            self.assertEqual((voices/'deep'/'model').read_text(), 'x')


if __name__ == '__main__':
    unittest.main()
