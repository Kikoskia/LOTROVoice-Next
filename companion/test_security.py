"""What must never become possible again. Every one of these was found by attacking the app on purpose."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent


class Files(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_a_planted_file_never_stands_in_for_a_part_of_python(self):
        """Somebody may unpack the app into a folder that holds other downloads."""
        (self.root/'app.py').write_text((HERE/'app.py').read_text('utf-8').split('from contextlib')[0]
                                        + 'import wave, neighbour\nprint(wave.__file__, neighbour.here)', 'utf-8')
        (self.root/'wave.py').write_text('raise SystemExit("planted")')
        (self.root/'neighbour.py').write_text('here = True')
        other = self.root/'other'
        other.mkdir()
        (other/'wave.py').write_text('raise SystemExit("planted elsewhere")')
        done = subprocess.run([sys.executable, '-E', '-s', str(self.root/'app.py')], capture_output=True, text=True,
                              env={**os.environ, 'PYTHONPATH': str(other)})
        self.assertEqual(done.stderr, '')
        self.assertIn('True', done.stdout)
        self.assertNotIn(str(self.root), done.stdout)

    def test_our_own_files_have_names_that_nothing_else_has(self):
        """The app looks for its own files last, see the beginning of app.py."""
        ours = {p.stem for p in HERE.glob('*.py')} | {'ui'}
        self.assertFalse(ours & sys.stdlib_module_names)
        import importlib.metadata as metadata
        for package, folders in metadata.packages_distributions().items():
            if {'numpy', 'pillow', 'ptts', 'pyside6-essentials', 'shiboken6', 'typing-extensions'} & {f.casefold() for f in folders}:
                self.assertNotIn(package, ours)

    def test_every_package_has_its_fingerprint(self):
        lines = [line for line in (HERE/'requirements.txt').read_text('utf-8').splitlines() if line and not line.startswith('#')]
        self.assertGreater(len(lines), 9)
        for line in lines:
            self.assertRegex(line, r'^[\w.-]+==[\w.]+ --hash=sha256:[0-9a-f]{64}$')
        launcher = (HERE/'Start LOTRO Voice.cmd').read_text('utf-8')
        self.assertIn('--require-hashes --only-binary :all:', launcher)
        # Programs of Windows by their full path, never whatever lies in the folder by that name.
        for line in launcher.splitlines():
            self.assertNotRegex(line, r'^\s*(?:fc|cmd|powershell|powershell\.exe|icacls|whoami)\b')

    def test_repairing_stays_inside(self):
        import access
        inside, outside = self.root/'models', self.root/'elsewhere'
        inside.mkdir(), outside.mkdir()
        link = self.root/'link'
        link.symlink_to(outside, target_is_directory=True)
        orders = list(access.commands([inside, link, self.root/'a%PATH%b'], '*S-1-5'))
        self.assertEqual(len(orders), 2)
        for order in orders:
            self.assertIn(f'"{inside}"', order)
            self.assertIn(' /l ', order)

    def test_hostile_files_of_our_own(self):
        import runtime_state
        import voice
        import watcher
        deep = '['*200_000+']'*200_000
        (self.root/'learning').mkdir()
        (self.root/'learning'/'layouts-v2.json').write_text(deep)
        import quest_index
        seen = watcher.Watcher(self.root, lambda *_: None, quest_index.Library(self.root))
        self.assertIn('could not be opened', seen.problem)
        (self.root/'settings.json').write_text(deep)
        self.assertEqual(runtime_state.read_settings(self.root/'settings.json'), ({}, True))
        sound = self.root/'huge.wav'
        sound.write_bytes(b'RIFF\xff\xff\xff\xffWAVEfmt \x10\0\0\0\x01\0\x01\0\xc0\x5d\0\0\x80\xbb\0\0\x02\0\x10\0data\xf0\xff\xff\xff')
        self.assertIsNone(voice.read_pcm(sound))


class Privacy(unittest.TestCase):
    def test_reports_do_not_name_the_person(self):
        import core
        with patch.dict(os.environ, {'USERNAME': 'Anna Smith'}):
            clean = core.Companion.nameless('cause: PermissionError C:\\Users\\Anna Smith\\AppData\\x\\model.gguf\nby ANNA SMITH')
        self.assertNotRegex(clean, re.compile('anna|appdata', re.I))
        self.assertIn('model.gguf', clean)

    def test_chat_is_not_spoken_even_when_its_beginning_is_covered(self):
        import vision
        for line in ("[Kinship] Bob: 'my street is", "ship] Bob: 'my street is", '] Bob Took: hello', 'Anna whispers to you: hi'):
            self.assertTrue(vision.CHAT.search(line) or vision.PRIVATE.search(line), line)
        for line in ('He said: bring the axe.', 'There are three of them: a smith, a cook and a bard.', 'Mark this well: no one returns.'):
            self.assertFalse(vision.CHAT.search(line), line)

    def test_private_text_is_kept_out_of_the_details(self):
        from types import SimpleNamespace
        import quest_index
        import watcher
        with tempfile.TemporaryDirectory() as folder:
            seen = watcher.Watcher(Path(folder), lambda *_: None, quest_index.Library(Path(folder)))
            seen.detail = 'No quest, and private text on screen · 9 words · 4 ms'
            seen.keep(object(), [('whispers', 0, 0, 9, 9)], None, (1600, 900), (0, 0, 9, 9))
            self.assertEqual([(r.picture, r.read) for r in seen.recent], [(None, '')])
            # The search puts that into its decision.
            words = [(w, 40+90*i, 40, 120+90*i, 60) for i, w in enumerate("Anna whispers to you, 'call me tonight'".split())]
            import numpy as np
            import screen
            view = np.random.default_rng(1).integers(40, 200, (900, 1600, 4), np.uint8)
            seen.recent.clear()
            seen.mine.reader = SimpleNamespace(words=lambda page: words)
            seen.mine.camera = SimpleNamespace(grab=lambda *_: view)
            with patch.object(screen, 'game', lambda: (1, 0, 0, 1600, 900)), patch.object(screen, 'npc', lambda: ''):
                seen.mine.serial, seen.reading = seen.serial, -1
                seen.search((1, 0, 0, 1600, 900), view.copy(), 'read', 1.)
            self.assertTrue(seen.recent)
            self.assertEqual([(r.picture, r.read) for r in seen.recent], [(None, '')])


class Settings(unittest.TestCase):
    def test_anything_at_all_in_the_settings(self):
        import runtime_state
        odd = [None, True, -1, 1e308, '', 'x'*9999, [], [[]], {}, {'a': {'b': []}}, [None]*50]
        keys = ('volume', 'speed', 'narrator', 'assignments', 'cast_notes', 'recent', 'words', 'shortcuts', 'region', 'spot', 'wait',
                'button_shy', 'policy', 'cast', 'admin')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'settings.json'
            for key in keys:
                for value in odd:
                    path.write_text(json.dumps({key: value}))
                    found, _ = runtime_state.read_settings(path)
                    self.assertIsInstance(found, dict)


if __name__ == '__main__':
    unittest.main()
