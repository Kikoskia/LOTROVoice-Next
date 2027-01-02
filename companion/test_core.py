"""The whole companion with a pretend game, a pretend voice and no Windows calls."""
import json
from pathlib import Path
import random
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

try:
    import numpy
    from PIL import Image
except ImportError:
    numpy = None
import core
from ensemble import FEMALE, NAMES, NARRATOR, valid
from performance import perform
import quest_index
import screen
from test_audio import Engine, wait
from test_learning import panel
import voice

WINDOW = (7, 0, 0, 1600, 900)


class Silent:
    """A device that plays in real time, only much faster."""
    def write(self, data):
        time.sleep(.0005)

    def close(self):
        pass


class Camera:
    """An empty desktop. The words come from the reader below."""
    def __init__(self, base):
        self.base = base

    def grab(self, x, y, width, height):
        # Any change of the words changes the picture as well.
        seen = self.base.seen
        if str(self.base.boxes) not in seen:
            seen.append(str(self.base.boxes))
        tone = 60+50*(seen.index(str(self.base.boxes)) % 4)
        return numpy.full((height, width, 4), tone, numpy.uint8)


class Reader:
    def __init__(self, base):
        self.base = base

    def words(self, page, parts=1):
        return list(self.base.boxes)


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sounds = self.root/'sounds'
        self.sounds.mkdir()
        self.voice = Engine(self.sounds)
        self.voice.root, self.voice.cache, self.voice.troupe = self.root, self.sounds, voice.troupe.Troupe(self.root)
        self.events = []
        self.installed = True
        self.window, self.boxes, self.seen = WINDOW, [], []
        for target, name, value in (
                (core.voice, 'Engine', lambda root: self.voice),
                (core.voice, 'installed', lambda root: self.installed),
                (core.voice, 'mend', lambda root: False),
                (quest_index.Library, 'install', lambda *_: None),
                (quest_index.Library, 'ready', True),
                (screen, 'game', lambda: self.window),
                (screen, 'Camera', lambda: Camera(self)),
                (screen, 'Reader', lambda: Reader(self)),
                (screen, 'npc', lambda: ''), (screen, 'running', lambda: bool(self.window))):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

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
        with patch.object(quest_index.Library, 'ready', False), \
                patch.object(quest_index.Library, 'install', side_effect=OSError('offline')):
            app = self.app()
            app.prepare()
        self.assertTrue(app.voices_ready)
        self.assertEqual(self.count('note'), 1)

    def test_a_quest_open_before_the_app_is_still_read(self):
        opened = threading.Event()
        self.voice.warm = lambda sid: opened.wait(5)
        self.boxes = panel()
        app = self.app()
        app.start()
        self.assertTrue(wait(lambda: app.early))
        self.assertFalse(app.history)
        opened.set()
        self.assertTrue(wait(lambda: self.count('line')))
        self.assertEqual(len(app.history), 1)

    def test_stop_and_listening_off_count_during_startup(self):
        for act, heard in ((lambda a: a.stop(), False), (lambda a: a.listen(False), False), (lambda a: None, True)):
            opened = threading.Event()
            self.voice.warm = lambda sid: opened.wait(5)
            self.boxes, self.events = panel(), []
            app = self.app()
            app.start()
            self.assertTrue(wait(lambda: app.early))
            act(app)
            opened.set()
            self.assertTrue(wait(lambda: app.voices_ready))
            self.assertEqual(wait(lambda: self.count('line') > 0, 3 if heard else .6), heard)
            app.close()

    def test_a_quest_closed_during_startup_is_not_read_later(self):
        app = self.app()
        app.listening = True
        app.event('dialogue', ('The gate is open.', '', False, time.monotonic(), 0))
        app.watcher.framed, app.watcher.open = True, False
        app.prepare()
        self.assertFalse(app.history)

    def test_closed_files_are_repaired_with_one_press(self):
        closed = [True]
        def warm(sid):
            if closed[0]:
                raise PermissionError(13, 'Access is denied', 'model.q8.gguf')
        self.voice.warm = warm
        app = self.app()
        app.prepare()
        self.assertTrue(app.locked)
        self.assertIn('administrator', app.status()[2])
        self.assertNotIn('model.q8.gguf', app.status()[2])
        with patch.object(core.access, 'repair', lambda root, named: False):
            app.unlock()
            self.assertTrue(wait(lambda: self.count('note')))       # Declined, or still in use.
        self.assertFalse(app.voices_ready)
        with patch.object(core.access, 'repair', lambda root, named: True):
            app.unlock()
            self.assertTrue(wait(lambda: app.problem and not app.locked))   # Repaired, but something else blocks them.
        self.assertIn('security program', app.status()[2])
        self.assertIn('PermissionError 13', app.report('x'))
        closed[0] = False
        with patch.object(core.access, 'repair', lambda root, named: True):
            app.unlock()
            self.assertTrue(wait(lambda: app.voices_ready))
        self.assertFalse(app.problem or app.locked)

    def test_listening_can_start_switched_off(self):
        app = self.app(listen=False)
        app.start(audio=False)
        self.assertTrue(wait(lambda: app.voices_ready))
        self.assertEqual(app.status()[0], 'off')

    def test_bad_settings_are_repaired_and_backed_up(self):
        app = self.app(policy='Loud', listen='yes', volume=40, narrator_pitch=99)
        self.assertEqual((app.prefs['policy'], app.prefs['listen'], app.prefs['volume']), ('switch', True, 40))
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

    def test_the_opening_is_prepared_before_confirmation(self):
        self.live.event('sighted', ('The gate stands open tonight.', 'Aldith Greenway'))
        self.assertTrue(wait(lambda: self.voice.openings and self.voice.openings[-1][0] == 'The gate stands open tonight.'))
        self.assertEqual(len(self.spoken()), 1)
        self.assertEqual([c['name'] for c in self.live.characters()], ['Mirabel'])      # Nobody was met by this.
        self.live.event('dialogue', ('The gate stands open tonight.', 'Aldith Greenway', False, time.monotonic(), 0))
        self.assertTrue(wait(lambda: self.voice.asked[-1] == self.voice.openings[-1]))  # So it was not in vain.
        count = len(self.voice.openings)
        self.live.event('sighted', ('The gate stands open tonight.', 'Aldith Greenway'))
        time.sleep(.1)
        self.assertEqual(len(self.voice.openings), count)       # It is being read already.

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


class Moment(Base):
    """When a quest begins to be read."""
    def start(self, **prefs):
        app = self.app(**prefs)
        app.start()
        self.assertTrue(wait(lambda: app.voices_ready and app.watcher.state == 'watching'))   # It starts from scratch.
        return app

    def quest(self, app, text='The gate is open. Come inside.', closed=False):
        """closed: the watcher sees an empty screen, so a window it has read would be gone."""
        app.watcher.framed = closed
        app.event('dialogue', (text, 'Mirabel', False, time.monotonic(), 0))

    def test_waiting_leaves_time_for_a_greeting(self):
        app = self.start(wait=.5)
        began = time.monotonic()
        self.quest(app)
        self.assertTrue(wait(lambda: self.voice.openings, .4))      # How it begins is settled meanwhile.
        self.assertFalse(app.history)
        self.assertTrue(wait(lambda: self.count('line')))
        self.assertEqual(self.voice.asked[0], self.voice.openings[0])
        self.assertGreater(time.monotonic()-began, .45)

    def test_a_forgotten_pause_does_not_silence_later_quests(self):
        long = 'One sentence here is long enough. '*12
        for policy in ('switch', 'queue'):
            for text in ('Another quest entirely, and it should be heard.', long):      # A new one, and the same again.
                with self.subTest(policy=policy, same=text == long):
                    app = self.start(policy=policy)
                    self.quest(app, long)
                    self.assertTrue(wait(lambda: app.current))
                    app.hold()
                    self.assertEqual(app.status()[0], 'held')
                    self.quest(app, text)
                    self.assertTrue(wait(lambda: app.current and app.current.text.strip() == text.strip() and not app.player.paused))
                    app.close()

    def test_the_rest_of_a_text_does_not_interrupt_its_beginning(self):
        """Smaller letters or scrolling bring it into view while the first part is still being spoken."""
        app = self.start(policy='switch')
        self.quest(app, 'One sentence here is long enough. '*12)
        self.assertTrue(wait(lambda: app.current))
        with patch.object(app.narrator, 'say', wraps=app.narrator.say) as say:
            app.dialogue('And this is what came after all of that.', '', False, time.monotonic(), 0, True)
            self.assertEqual(say.call_args.args[1], 'queue')
            app.dialogue('Another quest entirely, and it should be heard.', '', False, time.monotonic())
            self.assertEqual(say.call_args.args[1], 'switch')
        app.close()

    def test_the_button_reads_on_after_a_pause(self):
        app = self.start()
        self.quest(app, 'One sentence here is long enough. '*12)
        self.assertTrue(wait(lambda: app.current))
        asked = []
        with patch.object(app.watcher, 'ask', asked.append):
            app.hold()
            app.press()
            self.assertEqual(asked, ['read'])
            app.hold()
            app.press()
        self.assertEqual(asked, ['read'])
        self.assertTrue(wait(lambda: not app.narrator.busy))

    def test_a_sample_never_keeps_a_quest_silent(self):
        """Listening to someone in Characters, perhaps pausing it, and then playing on."""
        line = 'One sentence here is long enough to go on for quite a while. '*3
        for policy in ('switch', 'queue'):
            for paused in (False, True):
                for text in ('Another quest entirely, and it should be heard.', line):  # Samples use the person's own words.
                    with self.subTest(policy=policy, paused=paused, same=text == line):
                        app = self.start(policy=policy)
                        app.preview('Mirabel', line)
                        self.assertTrue(wait(lambda: app.current and app.current.sample))
                        if paused:
                            app.hold()
                        self.quest(app, text)
                        self.assertTrue(wait(lambda: app.current and not app.current.sample and not app.player.paused))
                        self.assertEqual(app.current.text.strip(), text.strip())
                        app.close()

    def test_a_quest_closed_while_waiting_is_left_alone(self):
        app = self.start(wait=.3)
        self.quest(app, closed=True)
        time.sleep(.5)
        self.assertFalse(app.history)
        self.quest(app, 'Another quest that is stopped.')
        app.stop()
        time.sleep(.5)
        self.assertFalse(app.history)

    def test_a_quest_hidden_for_a_moment_is_still_read(self):
        app = self.start(wait=.2)
        self.quest(app, closed=True)            # Something lies over it just when the time has come.
        time.sleep(.3)
        app.watcher.framed = False
        self.assertTrue(wait(lambda: self.count('line')))

    def test_reading_only_when_asked(self):
        app = self.start(ask=True)
        self.quest(app)
        time.sleep(.3)
        self.assertFalse(app.history)
        self.assertEqual(app.status()[1], 'A quest is waiting')
        app.press()
        self.assertTrue(wait(lambda: self.count('line')))
        app.press()                         # Once more stops it.
        self.assertTrue(wait(lambda: not app.narrator.busy))
        with patch.object(app.watcher, 'ask') as ask:
            app.press()                     # And again reads what is on screen, known or not.
            ask.assert_called_once_with('read')
        self.quest(app, 'A quest that is closed unread.')
        app.event('quest', None)
        self.assertFalse(app.pending)


class Leafing(Base):
    """Going through the quests of a bulletin board faster than they can be read."""
    FIRST = ('The old mill is quiet today, and nobody has seen the miller since the storm. Bring him this letter. His sister wrote '
             'it three weeks ago, and she has waited for an answer ever since. Do not let the rain get at it, and do not read it either.')
    SECOND = ('Wolves came down from the hills last night. They took nine of our sheep, and two of the dogs. Drive them off before they '
              'come back for the rest! You will find their den beyond the old bridge, where the river bends.')

    def start(self, **prefs):
        app = self.app(**prefs)
        self.window = None
        app.start()
        app.listening = True
        self.assertTrue(wait(lambda: app.voices_ready))
        return app

    def quest(self, app, text, name='', line=0):
        app.event('dialogue', (text, name, False, time.monotonic(), line))

    def spoken(self):
        """What was heard, piece after piece."""
        return [e[1][0].text[slice(*e[1][1])] for e in self.events if e[0] == 'line']

    def quiet(self, app):
        self.assertTrue(wait(lambda: not app.narrator.busy and not app.pending, 9))

    def test_going_back_to_a_quest_reads_it_again(self):
        """The one before is still making way, or its voice is still being made. That is not the same as being read."""
        for loud in (False, True):
            for policy in ('switch', 'queue'):
                with self.subTest(policy=policy, loud=loud):
                    self.events.clear()
                    app = self.start(policy=policy)
                    (self.voice.hold.set if loud else self.voice.hold.clear)()
                    self.quest(app, self.FIRST)
                    self.assertTrue(wait(lambda: app.current if loud else app.narrator.working))
                    self.voice.hold.clear()
                    self.quest(app, self.SECOND)
                    self.quest(app, self.FIRST)
                    self.voice.hold.set()
                    self.quiet(app)
                    rest = ' '.join(self.spoken())
                    self.assertIn(self.FIRST, rest)
                    self.assertEqual(rest.endswith(self.FIRST), policy == 'switch')
                    app.close()

    def test_a_quest_that_was_read_is_read_again_behind_another(self):
        app = self.start(policy='queue')
        self.quest(app, self.FIRST)
        self.assertTrue(wait(lambda: len(self.spoken()) == len(perform(self.FIRST)[0]) and not app.narrator.busy))
        self.assertTrue(app.current)            # It was over this very moment.
        self.quest(app, self.SECOND)
        self.quest(app, self.FIRST)
        self.quiet(app)
        self.assertEqual(' '.join(self.spoken()), ' '.join((self.FIRST, self.SECOND, self.FIRST)))

    def test_going_back_forgets_the_quest_that_was_waiting(self):
        for prefs in (dict(wait=.3), dict(ask=True)):
            with self.subTest(**prefs):
                self.events.clear()
                app = self.start(**prefs)
                long = ' '.join([self.FIRST]*6)
                self.quest(app, long)
                app.let_go()
                self.assertTrue(wait(lambda: app.current))
                self.quest(app, self.SECOND)
                self.quest(app, long)           # It is still being read, and that goes on.
                self.assertFalse(app.pending)
                self.quiet(app)
                self.assertEqual(' '.join(self.spoken()), long)
                app.close()

    def test_scrolling_on_does_not_cut_off_what_is_being_read(self):
        for line in (7, 8):
            with self.subTest(line=line):
                self.events.clear()
                app = self.start()
                self.quest(app, self.FIRST, line=7)
                self.assertTrue(wait(lambda: app.current))
                self.quest(app, self.SECOND, line=line)     # The rest of the same text, or another one.
                self.quiet(app)
                said = ' '.join(self.spoken())
                self.assertTrue(said.endswith(self.SECOND))
                self.assertEqual(said == self.FIRST+' '+self.SECOND, line == 7)
                app.close()

    def test_tasks_that_differ_in_one_word_are_both_read(self):
        first, second = (f'Wanted: {kind} Sword Sheaths from the Eastemnet. Collect them to earn a reward suitable for a collector in Rohan.'
                         for kind in ('Decorative', 'Ornate'))
        app = self.start(policy='queue')
        for text, line in ((first, 7), (second, 8), (second.replace('Ornate', 'Omate'), 0)):
            self.quest(app, text, 'Tasks Bulletin Board', line)     # The last one is only misread.
        self.quiet(app)
        self.assertEqual(' '.join(self.spoken()), first+' '+second)

    def test_a_press_after_stop_reads_again(self):
        """Even while the engine is still busy with what was stopped."""
        app = self.start()
        self.voice.hold.clear()
        self.quest(app, self.FIRST)
        self.assertTrue(wait(lambda: app.narrator.working))
        with patch.object(app.watcher, 'ask') as ask:
            app.press()
            ask.assert_not_called()
            app.press()
            ask.assert_called_once_with('read')
        self.voice.hold.set()

    def test_the_last_quest_is_always_heard_to_its_end(self):
        """Many quick changes at random moments."""
        luck = random.Random(4)
        words = 'miller road bridge river lantern wolf letter mountain shadow cave iron axe bread horse gate tower'.split()
        pool = [' '.join(f'{luck.choice(words).capitalize()} {k} {i} {" ".join(luck.choices(words, k=luck.randint(2, 9)))}.'
                         for i in range(luck.randint(1, 6))) for k in range(4)]
        make = self.voice.make
        def slow(*what):
            time.sleep(luck.random()*.006)
            return make(*what)[:960*12]
        for policy, prefs in (('switch', {}), ('queue', {}), ('switch', dict(wait=.02))):
            self.voice.make = slow
            app = self.start(policy=policy, **prefs)
            text = None
            for _ in range(25):
                self.events.clear()
                for _ in range(luck.randint(2, 6)):
                    text = luck.choice([t for t in pool if t != text])
                    self.quest(app, text)
                    time.sleep(luck.choice((0, .005, .03))*luck.random())
                self.quiet(app)
                said = ' '.join(self.spoken())
                self.assertTrue(said.endswith(text) if policy == 'switch' else text in said, (policy, prefs, text, said))
            app.close()


class Reliability(Base):
    def test_pausing_silence_does_not_mute_the_next_quest(self):
        app = self.app()
        app.start()
        self.assertTrue(wait(lambda: app.voices_ready))
        app.hold()
        self.assertFalse(app.player.paused)
        app.dialogue('The gate is open.', '', False, time.monotonic())
        self.assertTrue(wait(lambda: self.count('line') == 1))

    def test_sound_that_windows_refuses_is_shown_as_such(self):
        open_now = []
        class Sink:
            def write(self, data):
                if any(data) and not open_now:
                    raise OSError('refused')
                time.sleep(.001)
            def close(self):
                pass
        app = self.app()
        app.player.open_sink = Sink
        app.start()
        self.assertTrue(wait(lambda: app.voices_ready))
        app.test_sound()
        self.assertTrue(wait(lambda: app.testing == 'failed'))
        self.assertEqual(app.status()[1], 'No sound')
        app.stop()
        app.speak(app.request('The gate is open.'))
        self.assertTrue(wait(lambda: app.stage == 'made'))
        self.assertFalse(app.current)
        self.assertFalse(self.count('line'))
        open_now.append(1)
        self.assertTrue(wait(lambda: app.stage == 'played' and not app.silent))
        app.test_sound()
        self.assertTrue(wait(lambda: app.testing == 'passed'))

    def test_the_same_greeting_from_someone_else_is_heard(self):
        app = self.app()
        app.start()
        self.assertTrue(wait(lambda: app.voices_ready))
        greeting = 'Good day to you, traveller. The road is long.'
        for name in ('Tom Reed', 'Aldith Greenway', 'Aldith Greenvay'):     # The last one is only misread.
            app.dialogue(greeting, name, False, time.monotonic())
        self.assertEqual([r.name for r in app.history], ['Aldith Greenway', 'Tom Reed'])

    def test_a_running_game_behind_other_windows_is_recognised(self):
        open_windows = [False]
        with patch.object(screen, 'running', lambda: open_windows[0]):
            app = self.app()
            self.window = None
            app.start()
            self.assertTrue(wait(lambda: app.voices_ready and app.watcher.state == 'waiting'))
            self.assertEqual(app.status()[1], 'Waiting for the game')
            open_windows[0], app.watcher.search_next = True, 0
            self.assertTrue(wait(lambda: app.status()[1] == 'LOTRO is running'))

    def test_the_report_holds_facts_and_no_dialogue(self):
        app = self.app()
        app.start()
        self.assertTrue(wait(lambda: app.voices_ready))
        app.assign('Tom Reed')
        app.event('dialogue', ('The silver lantern burns tonight.', 'Tom Reed', False, time.monotonic(), 0))
        self.assertTrue(wait(lambda: self.count('line')))
        text = app.report('0.0')
        self.assertIn('last look: ', text)
        for private in ('lantern', 'Tom', 'Reed'):
            self.assertNotIn(private, text)

    def test_the_details_are_saved_in_one_file(self):
        from watcher import Reading
        app = self.app()
        app.watcher.detail = r"Scan failed. [Errno 13] Permission denied: 'C:\\Users\\Samwise Gamgee\\AppData\\voices\\a.bin'"
        app.problem = 'Cannot open '+str(Path.home()/'somewhere'/'b.bin')
        now = time.monotonic()
        app.watcher.recent.extend((
            Reading(now-9, 'Quest buttons · Dialogue', 'The silver lantem', 'The silver lantern', 'Tom Reed', 12,
                    (1, 2, 3, 4), (1600, 900), numpy.full((30, 40), 255, numpy.uint8)),
            Reading(now-4, 'No quest on screen', '', '', '', 0, None, (1600, 900), None)))
        path = app.save_report('0.0', 'button on the quest: shown')
        self.assertEqual(path.parent, self.root/'reports')
        self.assertRegex(path.name, r'^LOTRO Voice \d{4}-\d\d-\d\d \d\d-\d\d\.zip$')
        with zipfile.ZipFile(path) as pack:
            self.assertEqual(sorted(pack.namelist()), ['reading-2.png', 'readings.txt', 'report.txt'])
            report, readings = (pack.read(name).decode() for name in ('report.txt', 'readings.txt'))
            with Image.open(pack.open('reading-2.png')) as picture:
                self.assertEqual((picture.size, picture.mode), ((40, 30), 'L'))
        self.assertIn('version: 0.0', report)
        self.assertTrue(report.endswith('button on the quest: shown'))
        self.assertIn("denied: 'a.bin'", report)
        for private in ('Samwise', 'Users', str(Path.home()), str(self.root), 'lantern', 'Reed'):
            self.assertNotIn(private, report)
        newest, oldest = readings.split('\n\n')
        self.assertIn('reading 1, 4 s ago\ndecision: No quest on screen', newest)
        self.assertIn('quest window: not found', newest)
        for part in ('9 s ago', 'quest window: 1, 2, 3, 4', '1600 x 900', 'reading-2.png', 'library: 12', 'speaker: Tom Reed',
                     'read: The silver lantem', 'to be spoken: The silver lantern'):
            self.assertIn(part, oldest)

    def test_only_the_newest_details_are_kept(self):
        app = self.app()
        folder = self.root/'reports'
        folder.mkdir()
        for day in range(1, 8):
            (folder/f'LOTRO Voice 2020-01-0{day} 10-00.zip').write_bytes(b'')
        (folder/'mine.zip').write_bytes(b'')
        path = app.save_report('0.0')
        self.assertEqual(sorted(p.name for p in folder.iterdir()),
                         [*(f'LOTRO Voice 2020-01-0{day} 10-00.zip' for day in range(4, 8)), path.name, 'mine.zip'])

    def test_the_device_stays_ready_while_playing(self):
        app = self.app()
        self.window = None
        app.start()
        self.assertTrue(wait(lambda: app.watcher.state == 'waiting'))
        self.assertFalse(app.player.ready)
        self.window = WINDOW
        self.assertTrue(wait(lambda: app.player.ready))
        app.listen(False)
        self.assertFalse(app.player.ready)

    def test_settings_are_written_in_the_background(self):
        app = self.app()
        app.start(audio=False)
        slow = threading.Event()
        with patch.object(Path, 'write_text', side_effect=lambda *_, **__: slow.wait(2)):
            start = time.monotonic()
            for volume in range(60):
                app.set('volume', volume)
            self.assertLess(time.monotonic()-start, .1)
            slow.set()
        app.set('volume', 33)
        self.assertTrue(wait(lambda: json.loads(app.path.read_text()).get('volume') == 33))

    def test_leftovers_of_an_aborted_start_are_removed(self):
        (self.root/'unfinished-abc').mkdir()
        (self.root/'unfinished-abc'/'voices').write_bytes(b'x'*100)
        (self.root/'my folder').mkdir()
        blend = self.root/core.voice.troupe.FOLDER/'unfinished-def'      # Where characters are blended.
        blend.mkdir(parents=True)
        app = self.app()
        app.start(audio=False)
        self.assertFalse((self.root/'unfinished-abc').exists())
        self.assertFalse(blend.exists())
        self.assertTrue((self.root/'my folder').exists())

    def test_asking_for_setup_twice_runs_it_once(self):
        opened, calls = threading.Event(), []
        self.voice.warm = lambda sid: (calls.append(1), opened.wait(2))
        app = self.app()
        for _ in range(4):
            app.retry()
        self.assertTrue(wait(lambda: calls))
        time.sleep(.05)
        opened.set()
        self.assertTrue(wait(lambda: app.voices_ready))
        self.assertEqual(len(calls), 1)


class Characters(Base):
    MAN = NAMES.index('Bramwell')

    def setUp(self):
        super().setUp()
        self.live = self.app(cast=core.CAST, assignments={'ruby hollowbanks': self.MAN},
                             cast_notes={'ruby hollowbanks': dict(name='Ruby Hollowbanks', manual=False)})
        self.live.library.folk = dict(quest_index.people(
            b'<NPCs><NPC name="Ruby Hollowbanks" gender="FEMALE"/>'
            b'<NPC name="Halson Tubwort" gender="MALE"/><NPC name="Sam Guard" gender="MALE"/>'
            b'<NPC name="Sam Guard" gender="FEMALE"/></NPCs>'))

    def test_known_gender_guides_casting(self):
        for name, female in (('Ruby Hollowbanks', True), ('Halson Tubwort', False)):
            sid = self.live.request('Good day.', name).sid
            self.assertEqual(sid in FEMALE, female)
            self.assertEqual(self.live.request('Good day again.', name).sid, sid)
        self.assertIsNone(self.live.library.gender('Sam Guard'))

    def test_a_chosen_voice_is_never_overruled(self):
        self.live.assign('Ruby Hollowbanks', self.MAN, -1.)
        request = self.live.request('Good day.', 'Ruby Hollowbanks')
        self.assertEqual((request.sid, request.pitch), (self.MAN, -1.))
        self.live.release('Ruby Hollowbanks')
        self.assertIn(self.live.request('Good day.', 'Ruby Hollowbanks').sid, FEMALE)

    def test_narrator(self):
        self.live.assign('', 3, .5)
        request = self.live.request('The road goes on.')
        self.assertEqual((request.sid, request.pitch), (3, .5))
        self.live.release('')
        self.assertEqual(self.live.request('The road goes on.').sid, NARRATOR)

    def test_previews_sound_as_in_the_game(self):
        app, said = self.live, []
        app.voices_ready = True
        app.assign('Tom Reed', pitch=-2.)
        met = app.request('The road is long.', 'Tom Reed', save=False)
        with patch.object(app, 'speak', lambda request, **_: said.append(request)):
            app.preview('Tom Reed')
            app.preview('Tom Reed', 'A line of my own.')
            app.another('Tom Reed')
            app.preview('Tom Reed')
        for request in said:
            self.assertTrue(request.sample)
            self.assertEqual((request.pitch, request.temper, request.mode), (-2., met.temper, met.mode))
        self.assertEqual([r.sid == met.sid for r in said], [True, True, False])
        self.assertEqual([r.text for r in said], [core.GREETING, 'A line of my own.', core.GREETING])

    def test_trying_others_offers_someone_new_each_time(self):
        for name, female in (('Ruby Hollowbanks', True), ('Tom Reed', False), ('', False)):
            seen = [self.live.character(name)['sid']]
            for _ in range(4):
                seen.append(self.live.another(name))
                self.assertEqual(self.live.character(name)['sid'], seen[-1])
            self.assertEqual(len(set(seen)), 5, name)
            if name:
                self.assertEqual({sid in FEMALE for sid in seen[1:]}, {female}, name)
        boy = self.live.character('Farm boy')['sid']        # Few voices suit a child, but there is more than one.
        self.assertNotEqual(self.live.another('Farm boy'), boy)

    def test_boards_are_read_by_the_narrator(self):
        self.live.assign('', 5)
        request = self.live.request('Wanted: Lanterns.', 'Tasks Bulletin Board')
        self.assertEqual(request.sid, 5)
        self.assertNotIn('Tasks Bulletin Board', [c['name'] for c in self.live.characters()])

    def test_looking_does_not_cast(self):
        before = json.dumps(self.live.prefs, sort_keys=True)
        self.live.character('Nobody Yet')
        self.live.request('Good day.', 'Nobody Yet', save=False)
        self.assertEqual(json.dumps(self.live.prefs, sort_keys=True), before)


class Moods(Base):
    """What somebody felt goes on when they speak again soon."""
    WORRIED = 'They are coming! Run, run for your life, the gate is down and we are trapped!'

    def setUp(self):
        super().setUp()
        self.live = self.app()
        self.live.voices_ready = True

    def say(self, name, text=WORRIED):
        request = self.live.request(text, name)
        self.live.speak(request)
        return request

    def test_it_goes_on_for_a_while(self):
        first = self.say('Tom Reed')
        self.assertGreater(first.feeling.tension, .3)
        self.assertIsNone(first.before)
        self.assertIsNone(self.say('Mirabel').before)           # Someone else feels nothing of it.
        self.assertIsNone(self.say('').before)
        second = self.say('Tom Reed', 'The mill stands by the river.')
        self.assertEqual(second.before, first.feeling)
        self.assertEqual(self.say('Tom Reed', second.text).before, first.feeling)       # The same words again sound the same again.
        request, at = self.live.moods['tom reed']
        self.live.moods['tom reed'] = request, at-core.LINGERS-1
        self.assertIsNone(self.say('Tom Reed').before)

    def test_a_sample_leaves_no_mood_behind(self):
        first = self.say('Tom Reed')
        self.live.preview('Tom Reed', 'A happy day! We did it, we have won!')
        self.assertEqual(self.say('Tom Reed', 'The mill stands by the river.').before, first.feeling)

    def test_a_quest_that_was_not_read_changes_no_mood(self):
        first = self.say('Tom Reed')
        self.live.set('ask', True)
        self.live.dialogue('The mill stands by the river.', 'Tom Reed', False, time.monotonic())
        self.assertTrue(self.live.pending)
        self.live.event('quest', None)                          # Closed without having been read.
        self.assertEqual(self.say('Tom Reed').before, first.feeling)


class Upgrade(Base):
    """Settings and files of versions that had other voices."""
    OLD = dict(quality='Automatic', prepare=True, trail=[5], narrator=150, narrator_pitch=-1., speed=1.1, words={'Bree': 'Bri'},
               assignments={'tom reed': 200, 'gimli': 17, 'ruby hollowbanks': 3, 'farm boy': 9}, recent=[200, 17, 3],
               studio_cast={'gimli': dict(actor='Ryan')}, recent_actors=['Ryan'],
               cast_notes={'tom reed': dict(name='Tom Reed', group='Human', style='Male', register='Grave', mode='Hushed', manual=True, pitch=-1.6),
                           'gimli': dict(name='Gimli', group='Dwarf', style='Male', register='Grave', mode='Follow dialogue', manual=False, pitch=-2.1),
                           'ruby hollowbanks': dict(name='Ruby Hollowbanks', group='Hobbit', style='Female', register='Bright'),
                           'farm boy': dict(name='Farm Boy')})

    def test_everybody_met_gets_a_new_voice_and_stays_who_they_are(self):
        app = self.app(**self.OLD)
        self.assertEqual([c['name'] for c in app.characters()], ['Farm Boy', 'Gimli', 'Ruby Hollowbanks', 'Tom Reed'])
        for key, old in self.OLD['cast_notes'].items():
            note, sid = app.prefs['cast_notes'][key], app.prefs['assignments'][key]
            self.assertTrue(valid(sid))
            for part in ('name', 'group', 'style', 'register', 'mode'):
                self.assertEqual(note[part], old.get(part, note[part]), (key, part))
            self.assertEqual(sid in FEMALE, note['style'] == 'Female')
            if 'group' in old:
                self.assertIn(old['group'], core.ensemble.ROLES[sid].peoples)
            self.assertLess(abs(note['pitch']), 2)
        self.assertEqual(app.request('Good day.', 'Tom Reed').mode, 'Hushed')
        self.assertEqual((app.prefs['narrator'], app.prefs['cast']), (NARRATOR, core.CAST))
        self.assertEqual((app.prefs['speed'], app.prefs['words']), (1.1, {'Bree': 'Bri'}))
        self.assertFalse({'quality', 'prepare', 'trail', 'studio_cast', 'recent_actors', 'narrator_pitch'} & set(app.prefs))

    def test_it_happens_once(self):
        app = self.app(**self.OLD)
        given = dict(app.prefs['assignments'])
        app.assign('Gimli', 40, 1.5)
        app.assign('', 12)
        app.close()
        again = core.Companion(self.root, lambda *_: None, Silent)
        self.addCleanup(again.close)
        self.assertEqual(again.prefs['assignments'], {**given, 'gimli': 40})
        self.assertEqual((again.character('Gimli')['pitch'], again.prefs['narrator']), (1.5, 12))

    def test_people_get_the_voices_of_their_people(self):
        """The quest library knows where they are met."""
        say = 'This is line number {} of a long story about a mill and its keeper.'.format
        quest_index.build(self.root/quest_index.NAME, [(1, [(say(1), 'Mirabel Reed'), (say(2), 'Gathrin')], [], [], 20, {268437678}),
                                                       (2, [(say(3), 'Gathrin')], [], [], 20, {268437722})])
        notes = {name.casefold(): dict(name=name, group=group, style='Male', register='Balanced')
                 for name, group in (('Mirabel Reed', 'Any'), ('Gathrin', 'Elf'), ('Somebody Else', 'Any'))}
        with patch.object(quest_index.Library, 'ask', autospec=True, side_effect=quest_index.Library.ask) as ask:
            app = self.app(cast_notes=notes, assignments={key: 5 for key in notes})
            self.assertEqual(ask.call_count, 1)         # Once for everybody.
        self.assertEqual({c['name']: c['group'] for c in app.characters()}, {'Mirabel Reed': 'Hobbit', 'Gathrin': 'Elf', 'Somebody Else': 'Any'})
        self.assertIn('Hobbit', core.ensemble.ROLES[app.character('Mirabel Reed')['sid']].peoples)
        # Those who are met from now on as well, unless that is switched off.
        self.assertEqual(app.hints('Mirabel Reed')[0], 'Hobbit')
        app.set('lore', False)
        self.assertEqual(app.hints('Mirabel Reed')[0], 'Any')

    def test_nobody_is_forgotten(self):
        """Very early versions kept no notes, and knew a people called British."""
        app = self.app(assignments={'tom reed': 3, 'aldith greenway': 7},
                       cast_notes={'aldith greenway': dict(name='Aldith Greenway', group='British', style='Female', register='Gentle')})
        self.assertEqual([c['name'].casefold() for c in app.characters()], ['aldith greenway', 'tom reed'])

    def test_broken_settings_are_no_obstacle(self):
        for broken in (dict(cast_notes='lost'), dict(cast_notes={'a': 5, 'b': {'name': 7}, 'd': None}), dict(assignments=[1]),
                       dict(cast='new', narrator='George', recent='all'), dict(cast_notes={'board': dict(name='Bulletin Board')}), {}):
            good = dict(name='Tom Reed', group='Human', style='Male', register='Grave')
            if isinstance(broken.get('cast_notes', {}), dict):
                broken['cast_notes'] = {**broken.get('cast_notes', {}), 'tom reed': good}
            with self.subTest(broken=broken):
                app = self.app(**broken)
                self.assertTrue(all(valid(sid) for sid in app.prefs.get('assignments', {}).values()))
                self.assertEqual((app.prefs['narrator'], app.prefs['cast']), (NARRATOR, core.CAST))
                self.assertEqual([c['name'] for c in app.characters()], ['Tom Reed'] if broken['cast_notes'] != 'lost' else [])
                app.close()

    def files(self):
        return {p.relative_to(self.root).as_posix() for p in self.root.rglob('*') if p.is_file()}

    def test_the_old_voices_go_when_asked_and_nothing_else(self):
        kept = ['tools/uv.exe', 'python/3.12/python.exe', 'runtime-020/ready.txt', 'quests-3.db', 'troupe-1/model.q8.gguf',
                'troupe-1/sources/Aldric.safetensors', 'speech/a.wav', 'learning/layouts.json', 'reports/mine.zip', 'my audio/song.wav', 'hub.txt']
        gone = ['kokoro-multi-lang-v1_0/model.onnx', 'studio-040/Lib/a/b.py', 'studio-model/model.bin', 'hub/x/y', 'numba/z', 'audio/old.wav',
                'voices.part', 'planned.json', 'Studio-setup.log', 'damaged-model-1700000000/model.onnx', 'download-cache/a/b']
        self.assertLessEqual(set(core.LEFTOVERS), {name.split('/')[0] for name in gone})
        for name in kept+gone:
            path = self.root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'x'*1000)
        app = self.app()
        app.start(audio=False)
        self.assertTrue(wait(lambda: app.leftovers))
        self.assertEqual(app.leftovers, 1000*len(gone))
        self.assertLessEqual({*kept, *gone}, self.files())      # Only when somebody asks for it.
        app.clear_leftovers()
        self.assertTrue(wait(lambda: not app.leftovers))
        self.assertLessEqual({*kept, 'settings.json'}, self.files())
        self.assertFalse(set(gone) & self.files())
        self.assertFalse([name for name in core.LEFTOVERS if (self.root/name).exists()])
        app.clear_leftovers()       # Nothing is there any more.
        time.sleep(.05)
        self.assertLessEqual(set(kept), self.files())


    def test_downloads_that_are_still_in_use_stay(self):
        """The setup of this app keeps its downloads in the same folder. Without the expressive voice there is nothing else in it."""
        for name in ('download-cache/a', 'audio/old.wav'):
            (self.root/name).parent.mkdir()
            (self.root/name).write_bytes(b'x'*1000)
        app = self.app()
        self.assertEqual(app.weigh(), 1000)
        app.clear_leftovers()
        self.assertTrue(wait(lambda: not (self.root/'audio').exists()))
        time.sleep(.05)
        self.assertTrue((self.root/'download-cache'/'a').exists())

    def test_only_space_that_becomes_free_is_counted(self):
        """Installers link one file to several places instead of copying it."""
        app = self.app()
        for folder in ('studio-040', 'download-cache', 'python'):
            (self.root/folder).mkdir()
        (self.root/'studio-040'/'a').write_bytes(b'x'*1000)
        (self.root/'download-cache'/'a').hardlink_to(self.root/'studio-040'/'a')
        self.assertEqual(app.weigh(), 1000)
        (self.root/'python'/'b').write_bytes(b'x'*500)
        (self.root/'studio-040'/'b').hardlink_to(self.root/'python'/'b')
        self.assertEqual(app.weigh(), 1000)         # The other one stays, so nothing is gained.
        app.clear_leftovers()
        self.assertTrue(wait(lambda: not (self.root/'studio-040').exists() and not app.weigh()))
        self.assertEqual((self.root/'python'/'b').read_bytes(), b'x'*500)


if __name__ == '__main__':
    unittest.main()
