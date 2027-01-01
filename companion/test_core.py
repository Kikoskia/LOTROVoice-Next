"""The whole companion with a pretend game, a pretend voice and no Windows calls."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

try:
    import numpy
except ImportError:
    numpy = None
import core
from ensemble import FEMALE, NAMES
import quest_index
import screen
from test_audio import Engine, wait
from test_learning import panel
import voice
import watcher

WINDOW = (7, 0, 0, 1600, 900)


class Silent:
    """A device that plays in real time, only much faster."""
    def write(self, data):
        time.sleep(.0005)

    def close(self):
        pass


class Frame:
    size = (1600, 900)

    def __init__(self, tag):
        self.tag = tag

    def tobytes(self, *_):
        return self.tag.encode()


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sounds = self.root/'sounds'
        self.sounds.mkdir()
        self.voice = Engine(self.sounds)
        self.voice.warm = lambda wanted=(): None
        self.voice.root, self.voice.cache = self.root, self.sounds
        self.events = []
        self.installed = True
        self.window, self.boxes = WINDOW, []
        for target, name, value in (
                (core.voice, 'Engine', lambda root: self.voice),
                (core.voice, 'installed', lambda root: self.installed),
                (core, 'graphics', lambda: None),
                (quest_index, 'complete', lambda path: True),
                (screen, 'game', lambda: self.window),
                (screen, 'frame', lambda g: Frame(str(self.boxes))),
                (screen, 'npc', lambda: ''),
                (watcher.quest_panel, 'locate', lambda image: None),
                (screen, 'recognize', self.recognize)):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    async def recognize(self, image, positioned=False, pixels=None):
        return list(self.boxes)

    def app(self, **prefs):
        (self.root/'settings.json').write_text(json.dumps(prefs))
        app = core.Companion(self.root, lambda *e: self.events.append(e), Silent)
        self.addCleanup(app.close)
        return app

    def count(self, kind):
        return sum(e[0] == kind for e in self.events)


class Startup(Base):
    def test_first_run_needs_no_input(self):
        self.installed = False
        steps = []
        def download(root, report):
            report('Downloading voices', .5)
            steps.append(app.status()[:2])
            self.installed = True
        with patch.object(voice, 'install', download):
            app = self.app()
            app.start(audio=False)
            self.assertTrue(wait(lambda: app.voices_ready and app.step is None))
        self.assertEqual(steps, [('setup', 'Getting ready')])
        self.assertTrue(app.listening)
        self.assertTrue(wait(lambda: app.status()[0] == 'listening'))

    def test_failed_download_can_be_retried(self):
        self.installed = False
        with patch.object(voice, 'install', side_effect=OSError('<urlopen error>')):
            app = self.app()
            app.start(audio=False)
            self.assertTrue(wait(lambda: app.problem))
        self.assertEqual(app.status()[0], 'problem')
        self.assertIn('internet', app.problem)
        self.installed = True
        app.prepare()
        self.assertTrue(app.voices_ready)
        self.assertFalse(app.problem)

    def test_missing_quest_library_is_not_fatal(self):
        with patch.object(quest_index, 'complete', lambda _: False), \
                patch.object(quest_index, 'install', side_effect=OSError('offline')):
            app = self.app()
            app.prepare()
        self.assertTrue(app.voices_ready)
        self.assertEqual(self.count('note'), 1)

    def test_a_quest_open_before_the_app_is_still_read(self):
        opened = threading.Event()
        self.voice.warm = lambda wanted=(): opened.wait(5)
        self.boxes = panel()
        app = self.app()
        app.start()
        self.assertTrue(wait(lambda: app.early))
        self.assertFalse(app.history)
        opened.set()
        self.assertTrue(wait(lambda: self.count('line')))
        self.assertEqual(len(app.history), 1)

    def test_listening_can_start_switched_off(self):
        app = self.app(listen=False)
        app.start(audio=False)
        self.assertTrue(wait(lambda: app.voices_ready))
        self.assertEqual(app.status()[0], 'off')

    def test_bad_settings_are_repaired_and_backed_up(self):
        app = self.app(quality='Loud', listen='yes', volume=40, narrator_pitch=99)
        self.assertEqual((app.prefs['quality'], app.prefs['listen'], app.prefs['volume']), ('Automatic', True, 40))
        app.save()
        self.assertTrue(list(self.root.glob('settings-recovery-*')))


@unittest.skipUnless(numpy, 'Run with the app dependencies')
class Listening(Base):
    def setUp(self):
        super().setUp()
        self.live = self.app()
        self.live.start()
        self.assertTrue(wait(lambda: self.live.voices_ready))
        self.boxes = panel()
        self.assertTrue(wait(lambda: self.live.history and self.count('line')))

    def spoken(self):
        return [r.text for r in self.live.history]

    def test_speech_survives_everything_but_stop(self):
        first = self.live.history[0]
        self.assertEqual(first.name, 'Mirabel')
        with patch.object(self.live.player, 'stop') as stop, \
                patch.object(self.live.player, 'finish_line') as finish:
            self.window = None                                  # Alt-tab
            self.assertTrue(wait(lambda: self.live.watcher.state == 'waiting'))
            self.window = (7, 300, 80, 1600, 900)               # Back, and the window has moved
            self.assertTrue(wait(lambda: self.live.watcher.state == 'watching'))
            noisy = [(t.replace('lantern', 'lantem'), *box) for t, *box in panel()]
            self.boxes = noisy                                  # Recognition flickers
            time.sleep(1.2)
            stop.assert_not_called()
            finish.assert_not_called()
        self.assertEqual(len(self.spoken()), 1)

    def test_next_quest_is_read(self):
        self.boxes = [(t.replace('We should take the long road home.', 'Bring these letters to the miller.'), *b)
                      for t, *b in panel()]
        self.assertTrue(wait(lambda: len(self.live.history) == 2))
        self.assertIn('letters', self.spoken()[0])

    def test_opening_was_prepared_before_confirmation(self):
        # Once when it was first seen, once when it was confirmed. The real engine answers the second from its cache.
        self.assertTrue(wait(lambda: self.voice.made.count('We should take the long road home.') == 2))

    def test_layouts_are_learned_without_words(self):
        self.assertTrue(wait(lambda: self.live.watcher.path.exists()))
        self.assertNotIn('lantern', self.live.watcher.path.read_text())
        self.live.watcher.clear()
        self.assertFalse(self.live.watcher.path.exists())

    def test_switching_off_stops_reading(self):
        self.live.listen(False)
        time.sleep(.1)
        self.boxes = [(t.replace('long road', 'short path'), *b) for t, *b in panel()]
        time.sleep(1)
        self.assertEqual(len(self.spoken()), 1)


class Characters(Base):
    def setUp(self):
        super().setUp()
        self.live = self.app(assignments={'ruby hollowbanks': NAMES.index('George')},
                             cast_notes={'ruby hollowbanks': dict(name='Ruby Hollowbanks', manual=False)})
        quest_index.index(self.live.watcher.db, [('A line long enough to be stored here.', 'Ruby Hollowbanks')])
        quest_index.add_people(self.live.watcher.db, b'<NPCs><NPC name="Ruby Hollowbanks" gender="FEMALE"/>'
                               b'<NPC name="Halson Tubwort" gender="MALE"/><NPC name="Sam Guard" gender="MALE"/>'
                               b'<NPC name="Sam Guard" gender="FEMALE"/></NPCs>')

    def test_known_gender_guides_casting(self):
        for name, female in (('Ruby Hollowbanks', True), ('Halson Tubwort', False)):
            sid = self.live.request('Good day.', name).sid
            self.assertEqual(sid in FEMALE, female)
            self.assertEqual(self.live.request('Good day again.', name).sid, sid)
        self.assertIsNone(quest_index.gender(self.live.watcher.db, 'Sam Guard'))

    def test_a_chosen_voice_is_never_overruled(self):
        george = NAMES.index('George')
        self.live.assign('Ruby Hollowbanks', george, -1.)
        request = self.live.request('Good day.', 'Ruby Hollowbanks')
        self.assertEqual((request.sid, request.pitch), (george, -1.))
        self.live.release('Ruby Hollowbanks')
        self.assertIn(self.live.request('Good day.', 'Ruby Hollowbanks').sid, FEMALE)

    def test_narrator(self):
        self.live.assign('', 3, .5)
        request = self.live.request('The road goes on.')
        self.assertEqual((request.sid, request.pitch), (3, .5))
        self.live.release('')
        self.assertEqual(self.live.request('The road goes on.').sid, 26)

    def test_looking_does_not_cast(self):
        before = json.dumps(self.live.prefs, sort_keys=True)
        self.live.character('Nobody Yet')
        self.live.request('Good day.', 'Nobody Yet', save=False)
        self.assertEqual(json.dumps(self.live.prefs, sort_keys=True), before)


if __name__ == '__main__':
    unittest.main()
