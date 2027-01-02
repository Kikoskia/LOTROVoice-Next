"""Our own files stay readable, however the app was started."""
import json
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


class Access(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)/'data'
        self.root.mkdir()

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
        self.assertFalse(access.wanted(self.root))
        for text, expected in (('{"admin": true}', True), ('{"admin": 1}', False), ('[]', False), ('{', False)):
            (self.root/'settings.json').write_text(text)
            self.assertEqual(access.wanted(self.root), expected, text)

    @unittest.skipUnless(WINDOWS, 'Windows permissions')
    def test_unpacked_files_have_ordinary_permissions(self):
        with workspace(self.root) as folder:
            (folder/'model').write_text('x')
            (folder/'model').rename(self.root/'model')
        (self.root/'plain').write_text('x')
        self.assertEqual(rights(self.root/'model').split(' ', 1)[1].replace('model', ''),
                         rights(self.root/'plain').split(' ', 1)[1].replace('plain', ''))

    @unittest.skipUnless(WINDOWS and access.administrator(), 'Changes permissions as administrator')
    def test_closed_files_are_repaired(self):
        voices = self.root/'voices & more'
        voices.mkdir()
        (voices/'model').write_text('x')
        for path in (voices/'model', voices):
            subprocess.run(['icacls', str(path), '/inheritance:r', '/grant:r', '*S-1-5-18:F'], capture_output=True, check=True)
        self.assertEqual(access.locked(self.root), [voices])
        self.assertTrue(access.repair(self.root), rights(voices))
        self.assertEqual((voices/'model').read_text(), 'x')


if __name__ == '__main__':
    unittest.main()
