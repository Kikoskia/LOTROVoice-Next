"""One test for every fault that was found by breaking the app on purpose before 0.9.6."""
import ctypes, collections, json, pathlib, threading, time, unittest
from unittest.mock import Mock, patch
import numpy as np
import access, core, ensemble, live_audio, troupe, voice
from live_audio import Stream
from narration import Request
from player import BLOCK, Clip, Player
from test_audio import tone, wait
from test_core import Base, Silent
import test_ui


class Core(Base):
    def test_a_damaged_voice_file_is_fetched_again(self):
        data = {name: name.encode()*9 for name in ('config.json', 'model.q8.gguf')}
        import hashlib
        files = {n: (len(d), hashlib.sha256(d).hexdigest()) for n, d in data.items()}
        folder = self.root/troupe.FOLDER
        folder.mkdir()
        for n, d in data.items():
            (folder/n).write_bytes(d)
        (folder/'model.q8.gguf').write_bytes(bytes(len(data['model.q8.gguf'])))     # As after a power cut.
        def install(root, report=None):
            for n, d in data.items():
                (folder/n).write_bytes(d)
        def warm(sid):
            if not (folder/'model.q8.gguf').read_bytes().strip(b'\0'):
                raise RuntimeError('unknown magic 0x00000000')
        self.voice.warm = warm
        with patch.object(troupe, 'FILES', files), patch.object(troupe, 'SOURCES', {}), patch.object(voice, 'install', install), \
                patch.object(voice, 'installed', lambda root: all((folder/n).is_file() for n in files)), \
                patch.object(voice, 'mend', getattr(troupe, 'mend', None), create=True):
            app = self.app()
            app.prepare()
            app.prepare()           # "Try again"
            self.assertTrue(app.voices_ready, app.problem)

    def test_a_file_that_is_locked_for_a_moment_costs_nobody(self):
        (self.root/'settings.json').write_text(json.dumps(dict(cast=core.CAST, assignments={'bob': 5}, cast_notes={'bob': {'name': 'Bob'}})))
        real, turns = pathlib.Path.read_bytes, iter([1])
        def read(path):
            if path.name == 'settings.json' and next(turns, None):
                raise PermissionError(13, 'being used by another process')
            return real(path)
        with patch.object(pathlib.Path, 'read_bytes', read):
            app = core.Companion(self.root, sink=Silent)
            self.addCleanup(app.close)
            app.request('Well met.', 'Alice')
            app.save()
        self.assertEqual(json.loads((self.root/'settings.json').read_text())['assignments']['bob'], 5)

    def test_whoever_is_added_by_hand_gets_a_fitting_voice(self):
        app = self.app()
        names = ['Esme', 'Ada', 'Roamingstar', 'Annaethel', 'Mirabel']
        app.library.folk = {n.casefold(): 'Female' for n in names}
        for n in names:
            self.assertEqual(app.character(n)['sid'], app.request('Well met.', n, save=False).sid)
            app.assign(n)
            self.assertIn(app.character(n)['sid'], ensemble.FEMALE)

    def test_choices_of_old_versions_that_nobody_can_see_any_more(self):
        app = self.app(group='Dwarf', style='Female', cast=core.CAST)
        app.request('Well met.', 'Gandalf')
        self.assertNotIn(app.character('Gandalf')['sid'], ensemble.FEMALE)

    def test_listen_ends_with_a_sentence(self):
        app = self.app()
        app.voices_ready = True
        app.history.append(Request('The road is long and dark and nobody knows its end. '*9, name='Bob'))
        app.preview('Bob')
        self.assertTrue(app.latest.text.endswith('end.'), app.latest.text[-20:])

    def test_the_sound_test_always_ends(self):
        app = self.app()
        app.voices_ready = True
        app.player.start()
        app.dialogue('The road is long and dark and nobody knows its end. '*9, 'Bob', False, 0)
        self.assertTrue(wait(lambda: app.current))
        app.hold()
        app.test_sound()
        self.assertTrue(wait(lambda: app.testing == 'passed', 2), app.testing)

    def test_settings_that_cannot_be_written_do_not_end_the_saving(self):
        app = self.app()
        app.prefs['words'] = {'\ud800': 'x'}
        app.save()

    def test_nested_settings_do_not_stop_the_start(self):
        (self.root/'settings.json').write_text('['*200000)
        self.assertTrue(access.wanted(self.root))

    def test_nobody_is_left_in_the_voice_library_at_the_end(self):
        app = self.app()
        app.voices_ready, inside = True, threading.Event()
        def live(*_, **__):
            inside.set()
            time.sleep(.3)          # In there nobody can be stopped.
            yield b''
        self.voice.live = live
        app.dialogue('Well met. The road is long.', 'Bob', False, 0)
        inside.wait(2)
        here = [t for t in threading.enumerate() if t.name == 'narration']
        app.close()
        self.assertFalse(here[-1].is_alive())


class Sound(unittest.TestCase):
    def test_a_stream_that_runs_dry_between_two_blocks_does_not_click(self):
        stream, p = Stream(9, 4.), Player(None)
        pcm = tone(2)
        stream.put(pcm[:2*BLOCK*19])        # Whole blocks, as the voices deliver them.
        p.add(Clip(stream))
        x = np.concatenate([p.next_block()[0] for _ in range(30)])
        self.assertLess(np.abs(np.diff(x)).max(), 2*np.abs(np.diff(np.frombuffer(pcm, '<i2').astype(float))).max())

    def test_a_refused_block_is_not_heard_twice(self):
        out = object.__new__(live_audio.Output)
        out.mm = Mock(**{'waveOutPrepareHeader.return_value': 0, 'waveOutUnprepareHeader.return_value': 0, 'waveOutWrite.return_value': 6})
        out.pending, out.depth, out.handle, out.event = collections.deque(), 8, ctypes.c_void_p(), None
        with self.assertRaises(OSError):
            out.write(b'\1\0'*BLOCK)
        self.assertEqual(out.close(), [])       # The player still has it.

    def test_what_a_vanished_device_left_over_survives_the_next_failure(self):
        p = Player(None)
        p.sink = Mock(**{'write.side_effect': OSError('gone')})
        p.unheard.append(b'\1\0'*BLOCK)
        with self.assertRaises(OSError):
            p._write(np.zeros(BLOCK, np.float32), True)
        self.assertEqual(len(p.unheard), 1)

    def test_a_full_disk_silences_nobody(self):
        t = troupe.Troupe(pathlib.Path('.'))
        t.stage = Mock()
        full = OSError(28, 'No space left on device')
        with patch.object(troupe, 'table', lambda path: np.zeros(64000, np.float32)), patch.object(troupe, 'write_table', Mock(side_effect=full)), \
                patch.object(troupe, 'workspace', Mock(side_effect=full)):
            t.enter(0)
            t.enter(12)         # Two voices in one.
        self.assertEqual(t.stage.add_voice.call_count, 2)

    def test_a_take_ends_when_nobody_wants_it(self):
        t, made = troupe.Troupe(pathlib.Path('.')), []
        def begin(*_, **__):
            for _ in range(50):
                made.append(1)
                yield np.zeros(1920, np.float32)
        t.begin = begin
        t.take('x', 0, cancelled=lambda: len(made) > 2)
        self.assertLess(len(made), 5)


class Interface(test_ui.Interface):
    def test_depth_belongs_to_whom_it_was_set_for(self):
        for n in 'Bob', 'Alice':
            self.core.request('Well met.', n)
        alice, cast = self.core.character('Alice')['pitch'], self.window.cast
        cast.open('Bob')
        cast.depth.setValue(-30)
        cast.show_name('Alice')             # Clicked within 0.38 s.
        self.pump(.6)
        self.assertEqual((self.core.character('Bob')['pitch'], self.core.character('Alice')['pitch']), (-3., alice))

    def test_forgetting_somebody_leaves_the_narrator_alone(self):
        self.core.request('Well met.', 'Bob')
        cast = self.window.cast
        cast.open('Bob')
        cast.depth.setValue(-30)
        cast.remove.click()
        self.pump(.6)
        self.assertFalse(self.core.prefs.get('narrator_pitch'))

    def test_long_words_push_nothing_out_of_reach(self):
        self.window.resize(1040, 740)
        self.core.set('words', {'w'*60: 's'*90})
        self.window.settings.show_words()
        self.core.dialogue('Well met. The road is long.', 'Meriadoc '*7, False, 0)
        from PySide6.QtWidgets import QScrollArea
        for n, page in (2, self.window.settings), (0, self.window.home):
            self.window.go(n)
            self.pump(.1)
            area = page.findChild(QScrollArea)
            self.assertLessEqual(area.widget().width(), area.viewport().width())

    def test_a_closed_picker_keeps_no_picture(self):
        from PIL import Image
        from PySide6.QtCore import QCoreApplication, QEvent
        from ui.picker import Picker
        p = Picker(self.window)
        p.window_size = 1600, 900
        p.offer(Image.new('RGBA', (1600, 900)))
        p.reject()
        self.pump(.05)
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.assertFalse(self.window.findChildren(Picker))


for name in [n for n in dir(Interface) if n.startswith('test_') and n not in vars(Interface)]:
    setattr(Interface, name, None)
if __name__ == '__main__':
    unittest.main()
