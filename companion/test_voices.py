"""The characters, the director and the engine. Almost everything here runs on sounds that are drawn, not spoken."""
import hashlib
import importlib.util
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

try:
    import numpy as np
except ImportError:
    np = None
from ensemble import GROUPS, REGISTERS
import troupe
from troupe import ROLES
import voice
from voice import Engine, Shelf

RATE = 24000
CHECK = Path(__file__).resolve().parent/'check'
HOME = 0        # A voice at home 7.3 semitones above 100 Hz, which is 152 Hz.


def sung(pitch, seconds=.6, loud=.2):
    """A voice on one note, in semitones above 100 Hz."""
    t = np.arange(round(seconds*RATE))/RATE
    hz = 100*2**(pitch/12)
    return (loud*sum(np.sin(2*np.pi*hz*k*t)/k for k in range(1, 7))).astype(np.float32)


def silence(seconds):
    return np.zeros(round(seconds*RATE), np.float32)


def samples(pcm):
    return np.frombuffer(pcm, '<i2').astype(np.float32)/32768


class Characters(unittest.TestCase):
    def test_every_character_can_be_made(self):
        for role in ROLES:
            with self.subTest(role=role.name):
                self.assertIn(role.first, troupe.SOURCES)
                self.assertTrue(0 < role.share <= 1)
                if role.second:
                    self.assertIn(role.second, troupe.SOURCES)
                    self.assertTrue(role.share < 1 and role.second != role.first)
                else:
                    self.assertEqual(role.share, 1)
                self.assertIn(role.gender, ('Male', 'Female'))
                self.assertIn(role.manner, REGISTERS)
                self.assertTrue(set(role.peoples.split()) <= {*GROUPS, 'Child'})
                self.assertTrue(-30 < role.level < -10 and -6 < role.pitch < 18)
        used = {name for role in ROLES for name in (role.first, role.second) if name}
        self.assertEqual(used, set(troupe.SOURCES))         # Nothing is downloaded for nobody.
        self.assertEqual(len({role[1:4] for role in ROLES}), len(ROLES))

    def test_every_download_is_pinned(self):
        for digest in [d for _, d in troupe.FILES.values()]+[d for _, d in troupe.SOURCES.values()]:
            self.assertRegex(digest, r'^[0-9a-f]{64}$')
        for commit in (troupe.MODEL_AT, troupe.VOICES_AT):
            self.assertRegex(commit, r'^[0-9a-f]{40}$')
        self.assertEqual(len({key for key, _ in troupe.SOURCES.values()}), len(troupe.SOURCES))


class Setup(unittest.TestCase):
    """Fetching the voices, from a server that is not there."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root, self.asked, self.broken = Path(temp.name), [], set()
        sha = lambda data: hashlib.sha256(data).hexdigest()
        for target, name, value in (
                (troupe, 'FILES', {'config.json': (5, sha(b'setup')), 'model.q8.gguf': (900, sha(b'm'*900))}),
                (troupe, 'SOURCES', {'Aldric': ('abc', sha(b'aldric')), 'Hugh': ('def', sha(b'hugh'))}),
                (voice, 'download', self.download)):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def download(self, url, target, limit, report):
        self.asked.append(url.rsplit('/', 1)[-1])
        report(.5)
        data = {'config.json': b'setup', 'model.q8.gguf': b'm'*900, 'abc.safetensors': b'aldric', 'def.safetensors': b'hugh'}[self.asked[-1]]
        target.write_bytes(b'something else' if self.asked[-1] in self.broken else data)
        report(1.)

    def files(self):
        return sorted(p.name for p in self.root.rglob('*') if p.is_file())

    def test_everything_arrives_once(self):
        seen = []
        self.assertFalse(troupe.installed(self.root))
        troupe.install(self.root, lambda text, fraction=None: seen.append(fraction))
        self.assertTrue(troupe.installed(self.root))
        self.assertEqual(self.files(), ['Aldric.safetensors', 'Hugh.safetensors', 'config.json', 'model.q8.gguf'])
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(seen[-1], 1)
        self.asked.clear()
        troupe.install(self.root)
        self.assertFalse(self.asked)

    def test_a_wrong_file_is_refused_and_not_kept(self):
        for wrong, name in (('model.q8.gguf', 'model.q8.gguf'), ('def.safetensors', 'Hugh.safetensors')):
            with self.subTest(name=name):
                self.broken = {wrong}
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    troupe.install(self.root)
                self.assertFalse([f for f in self.files() if f.startswith(name)])
                self.assertFalse(troupe.installed(self.root))
                # What was right stays, and the next attempt fetches only the rest.
                self.broken, kept = set(), len(self.files())
                self.asked.clear()
                troupe.install(self.root)
                self.assertEqual(len(self.asked), 4-kept)
                self.assertTrue(troupe.installed(self.root))
                (self.root/troupe.FOLDER/'sources'/'Hugh.safetensors').unlink()

    def test_processors_that_cannot_run_the_engine(self):
        kernel = Mock()
        for build, answer, able in ((22631, 1, True), (22631, 0, False), (19041, 0, False), (18363, 0, True)):     # The last one cannot tell.
            kernel.windll.kernel32.IsProcessorFeaturePresent.return_value = answer
            with self.subTest(build=build, answer=answer), patch.object(sys, 'platform', 'win32'), patch.dict(sys.modules, ctypes=kernel), \
                    patch.object(sys, 'getwindowsversion', lambda: Mock(build=build), create=True):
                self.assertEqual(troupe.able(), able)
        with patch.object(sys, 'platform', 'linux'):
            self.assertTrue(troupe.able())
        # It is said in words. Loading the engine would end the whole program.
        with patch.object(troupe, 'able', lambda: False), patch.dict(sys.modules, ptts=Mock()) as modules:
            with self.assertRaisesRegex(RuntimeError, 'AVX2'):
                troupe.Troupe(self.root).load()
            modules['ptts'].TTS.assert_not_called()


@unittest.skipUnless(np, 'Run with the app dependencies')
class Blending(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/troupe.FOLDER/'sources').mkdir(parents=True)
        self.tables = {name: np.random.default_rng(n).normal(size=12).astype('<f4') for n, name in enumerate(troupe.SOURCES)}
        for name, values in self.tables.items():
            troupe.write_table(self.root/troupe.FOLDER/'sources'/(name+'.safetensors'), values)

    def test_a_blend_is_the_weighted_mean(self):
        cast, added = troupe.Troupe(self.root), {}
        cast.stage = Mock(add_voice=lambda name, path: added.update({name: troupe.table(Path(path))}))
        for number, role in enumerate(ROLES):
            name = cast.enter(number)
            first, second = self.tables[role.first], self.tables.get(role.second, 0)
            np.testing.assert_allclose(added[name], role.share*first+(1-role.share)*second, atol=1e-6)
        self.assertEqual(len(added), len(ROLES))
        added.clear()
        cast.enter(3)
        self.assertFalse(added)         # They are ready by now.
        self.assertEqual([p.name for p in (self.root/troupe.FOLDER).iterdir()], ['sources'])

    def test_what_the_engine_is_asked_for(self):
        asked, ended = [], []
        def stream(text, **how):
            asked.append((text, how))
            try:
                yield from [silence(.08)]*3
            finally:
                ended.append(text)
        cast = troupe.Troupe(self.root)
        cast.stage = Mock(stream=stream)
        self.assertEqual(len(cast.take('Come in.', 1, 1., 5, .8)), round(.24*RATE))
        self.assertEqual(asked, [('Come in.', dict(voice='role-1', temperature=.8, seed=1005))])
        longer = lambda: float(cast.stage.set_conditions.call_args.args[0]['duration_delta'])
        self.assertEqual(longer(), 0)
        for tempo, way in ((.8, 1), (1.3, -1)):
            cast.take('Come in.', 1, tempo)
            self.assertGreater(longer()*way, .1)
            self.assertLessEqual(abs(longer()), .35)
        # Several may be open at once, and one that nobody wants any more is ended.
        ended.clear()
        first, second = cast.begin('One.', 1), cast.flow('Two.', 1)
        next(first), next(second)
        second.close()
        self.assertEqual(ended, ['Two.'])
        self.assertEqual(len(list(first)), 2)


@unittest.skipUnless(np, 'Run with the app dependencies')
class Director(unittest.TestCase):
    def test_silence_around_a_take_goes(self):
        import director
        x = director.trim(np.concatenate((silence(.7), sung(5), silence(.9))))
        self.assertAlmostEqual(len(x)/RATE, .6, delta=.16)
        self.assertAlmostEqual(float((x**2).sum()), float((sung(5)**2).sum()), delta=.01)
        for odd in (silence(0), silence(.005), silence(1)):
            self.assertEqual(len(director.trim(odd)), len(odd))

    def lengths(self, x):
        import director
        return [(b-a)*10 for a, b in director.runs(director.quiet(x))]

    TEXT = 'Come in, friend. Sit down and eat with us.'

    def read(self, comma, stop, within=0.):
        """That text, in the rhythm of its letters: 6, 6 and 20 of them, with these rests in seconds."""
        half = sung(6, .7)
        return np.concatenate((sung(5, .42), silence(comma), sung(3, .42), silence(stop), half, silence(within), half))

    def test_marks(self):
        import director
        marks = lambda text, rest=500: director.Phrasing(text, rest).marks
        self.assertEqual(marks(self.TEXT), [(6, 210.), (12, 500.)])     # The end of a passage is no rest within it.
        self.assertEqual([n for n, _ in marks('Mr. Took saw Dr. Bell. He left.')], [15])
        goal = lambda text: marks(text)[0][1]
        self.assertTrue(goal('So, it is.') < goal('So; it is.') < goal('So! It is.') < goal('So... It is.'))
        self.assertEqual(marks('Already—hurry up.'), marks('Already — hurry up.'))
        self.assertEqual(len(marks('"Aye," said he. (Or so they say.) Good.')), 3)
        for odd in ('', '...', '— —', 'Yes', '?!'):
            phrasing = director.Phrasing(odd, 500)
            phrasing.match([(0, 300)])
            self.assertEqual(len(director.phrased(sung(5), phrasing)[0]), len(sung(5)))

    def test_each_rest_belongs_to_its_mark(self):
        import director
        match = director.Phrasing(self.TEXT, 500).match
        goals, wrong = match([(6.5, 400), (11.5, 450)])
        self.assertEqual(goals, [210., 500.])
        self.assertEqual(match([(12.5, 450)])[0], [500.])           # A comma may pass without one.
        goals, worse = match([(6, 400), (12, 450), (24, 400)])
        self.assertEqual(goals, [210., 500., None])                 # Nobody rests in the middle of a phrase.
        self.assertGreater(worse, wrong+1)
        self.assertGreater(match([(6, 400)])[1], wrong+.5)           # Nor runs from one sentence into the next.
        self.assertEqual(match([])[0], [])

    def test_rests_are_as_long_as_their_marks_ask_for(self):
        import director
        phrasing = director.Phrasing(self.TEXT, 500)
        for comma, stop, within in ((.4, .45, 0), (.9, 1.4, 0), (.4, .2, 0), (.4, .5, .4)):
            x = self.read(comma, stop, within)
            y, wrong, speed = director.phrased(x, phrasing)
            lengths = self.lengths(y)
            self.assertTrue(200 <= lengths[0] < 380, lengths)
            self.assertTrue(360 <= lengths[1] < 720, lengths)
            self.assertGreater(lengths[1], lengths[0]+100)
            self.assertTrue(all(ms <= 130 for ms in lengths[2:]), lengths)
            self.assertAlmostEqual(speed, 32/2.24, delta=1.5)
            self.assertAlmostEqual(float((y**2).sum()), float((x**2).sum()), delta=1e-3)          # Nothing audible goes.
            self.assertLessEqual(np.abs(np.diff(y)).max(), np.abs(np.diff(x)).max()*1.01)       # No click.
        for odd in (silence(0), silence(.005), silence(1), sung(5)):
            self.assertEqual(len(director.phrased(odd, phrasing)[0]), len(odd))

    def test_the_same_while_it_is_made(self):
        import director
        noise = np.random.default_rng(1).normal(size=9*RATE).astype(np.float32)*1e-4       # Silence is never quite empty.
        x = np.concatenate((silence(.8), self.read(.45, .9), silence(1.1)))
        x += noise[:len(x)]
        heard = []
        for size in (1920, 777, len(x)):
            flow = director.Flow(director.Phrasing(self.TEXT, 500), -17)
            parts = [flow.push(x[at:at+size]) for at in range(0, len(x), size)]
            self.assertTrue(size > 1920 or len(parts[0]) == 0)      # Nothing is heard before the first word.
            y = np.concatenate((*parts, flow.finish()))
            heard.append(y)
            loud = np.flatnonzero(np.abs(y) > .01)/RATE
            self.assertLess(loud[0], .08)
            self.assertLess(len(y)/RATE-loud[-1], .09)
            comma, stop = [ms for ms in self.lengths(y) if ms > 150]
            self.assertTrue(200 <= comma < 320, comma)
            self.assertTrue(480 <= stop < 680, stop)
            self.assertAlmostEqual(float((y**2).sum()), float((x**2).sum()), delta=.1)
            self.assertLessEqual(np.abs(np.diff(y)).max(), np.abs(np.diff(x)).max()*1.01)
        for other in heard[1:]:
            np.testing.assert_array_equal(heard[0], other)          # However it arrives.
        flow = director.Flow(director.Phrasing(self.TEXT, 500), -17)
        self.assertEqual(len(flow.push(silence(3)))+len(flow.finish()), 0)

    def test_loudness_settles_while_it_is_heard(self):
        import director
        def heard(off, wanted=0., seconds=6):
            """Loudness at its start and end, for a take that is this much louder than usual."""
            loud = 10**((-17+off-director.Sound(sung(5, loud=1.)).level)/20)
            fader, x = director.Fader(-17, wanted), sung(5, seconds, loud)
            y = np.concatenate([fader.push(x[at:at+1920]) for at in range(0, len(x), 1920)])
            self.assertEqual(len(y), len(x))
            gains = np.array([20*np.log10(np.abs(y[at:at+1920]).max()/np.abs(x[at:at+1920]).max()) for at in range(0, len(x), 1920)])
            self.assertLessEqual(np.abs(np.diff(gains)).max(), fader.SLEW*.08*1.1)      # Too slowly to be noticed.
            return [director.Sound(part).level-director.LOUD for part in (y[:2400], y[-2400:])]
        for off in (0, 4, -4):
            start, end = heard(off)
            self.assertAlmostEqual(start, off, delta=.5)
            self.assertAlmostEqual(end, 0, delta=.5)
        self.assertAlmostEqual(heard(4, -5.)[1], -5, delta=.5)
        self.assertLess(heard(-20)[1], -10)             # A whisper is not blown up.
        fader = director.Fader(-17)
        for x in (silence(0), silence(1), silence(.01)):
            self.assertFalse(np.any(fader.push(x)))

    def test_melody(self):
        import director
        x = (.3*np.sin(2*np.pi*200*np.arange(RATE)/RATE)).astype(np.float32)
        p = director.melody(x)
        self.assertGreater(len(p), 40)
        self.assertLess(np.abs(p-12).max(), .2)             # An octave above 100 Hz.
        for pitch in (-5, 2, 9, 16):
            self.assertAlmostEqual(float(np.median(director.melody(sung(pitch)))), pitch, delta=.3)
        # A guess at a deep voice may be an octave off, unless its home is known.
        deep = sung(-2)+sung(10, loud=.6)
        self.assertAlmostEqual(float(np.median(director.melody(deep, -2))), -2, delta=.3)
        self.assertEqual(len(director.melody(silence(.03))), 0)
        self.assertEqual(len(director.melody(silence(1))), 0)
        sound = director.Sound(np.concatenate((sung(4), sung(10))))
        self.assertAlmostEqual(sound.start, 4, delta=.3)
        self.assertAlmostEqual(sound.end, 10, delta=.3)
        self.assertAlmostEqual(sound.seconds, 1.2)

    def test_the_take_that_goes_on_from_there_follows_best(self):
        import director
        before = director.Sound(np.concatenate((sung(9), sung(4))))
        costs = [director.strain(director.Sound(np.concatenate((sung(start), sung(7)))), 7, before) for start in (5.5, 10, 14)]
        self.assertEqual(costs, sorted(costs))
        self.assertGreater(costs[-1], costs[0]+4)
        strain = lambda pitch, **how: director.strain(director.Sound(sung(pitch)), 7, **how)
        self.assertLess(strain(7), strain(3))               # Nothing came before, so their usual pitch decides.
        self.assertLess(strain(8.2, energy=1), strain(7, energy=1))     # Who is roused speaks higher.
        self.assertLess(strain(7, wrong=.2), strain(7, wrong=2.))       # Rests in the wrong places.
        steady, hasty = director.Sound(sung(7)), director.Sound(sung(7))
        before.speed, steady.speed, hasty.speed = 15., 15.5, 21.
        self.assertLess(director.strain(steady, 7, before), director.strain(hasty, 7, before)-.5)
        # The first second tells the same, or nothing when it is mostly silent.
        away = lambda pitch, before=None: director.stray(sung(pitch), 7, before)
        self.assertLess(away(8), away(10))
        self.assertLess(away(10), away(14))
        self.assertGreater(away(8, director.Sound(sung(0))), away(8, director.Sound(sung(6)))+1)
        self.assertIsNone(director.stray(silence(1), 7))


class Cast:
    """Stands in for the real one. Each take is the next sound in line."""
    ready = True

    def __init__(self, *sounds):
        self.sounds, self.asked, self.streams = list(sounds), [], []

    def take(self, text, sid, tempo=1., take=0, freedom=.7, cancelled=lambda: False):
        self.asked.append((text, sid, take))
        return self.sounds.pop(0) if len(self.sounds) > 1 else self.sounds[0]

    def begin(self, *what):
        stream = Open(self.take(*what))
        self.streams.append(stream)
        return stream


class Open:
    """One take while it is being made, in pieces of 80 ms."""
    def __init__(self, x):
        self.x, self.read, self.closed = x, 0, False

    def __iter__(self):
        return self

    def __next__(self):
        if self.closed or self.read*1920 >= len(self.x):
            raise StopIteration
        self.read += 1
        return self.x[(self.read-1)*1920:self.read*1920]

    def close(self):
        self.closed = True


@unittest.skipUnless(np, 'Run with the app dependencies')
class Takes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def engine(self, *sounds):
        engine = Engine(self.root)
        engine.troupe = Cast(*sounds)
        self.addCleanup(engine.shelf.flush)         # Before the folder goes.
        return engine

    def heard(self, pcm):
        import director
        return director.Sound(samples(pcm))

    def test_the_best_take_is_kept(self):
        home = ROLES[HOME].pitch
        engine = self.engine(sung(home-5), sung(home+2), sung(home+6))
        with patch.object(voice, 'GOOD', 0.):       # Nothing is ever good enough, so all of them are heard.
            self.assertAlmostEqual(self.heard(engine.speech('Come in.', HOME)).middle, home+2, delta=.3)
        self.assertEqual(len(engine.troupe.asked), engine.TAKES)
        self.assertEqual(len({take for *_, take in engine.troupe.asked}), engine.TAKES)     # Each is another one.
        # One that is good enough needs no rival.
        with patch.object(voice, 'GOOD', 9.):
            engine.troupe = Cast(sung(home+2), sung(home))
            self.assertAlmostEqual(self.heard(engine.speech('Go on.', HOME)).middle, home+2, delta=.3)
        self.assertEqual(len(engine.troupe.asked), 1)
        # The next one follows that, and not only the habit of this voice.
        key = engine.key('Come in.', HOME)
        glide = lambda start: np.concatenate((sung(start), sung(home+1)))
        engine.troupe = Cast(glide(home+9), glide(home+2), glide(home-7))
        pcm = engine.speech('Sit down.', HOME, 1., 0., 0., 400, 0., key)
        self.assertAlmostEqual(self.heard(pcm).start, home+2, delta=.3)

    def test_one_take_has_to_do_in_a_hurry(self):
        home = ROLES[HOME].pitch
        engine = self.engine(sung(home-5), sung(home))
        pcm = engine.speech('Come in.', HOME, hurry=lambda: True)
        self.assertAlmostEqual(self.heard(pcm).middle, home-5, delta=.3)
        self.assertEqual(len(engine.troupe.asked), 1)

    def test_what_was_made_once_is_kept(self):
        engine = self.engine(sung(7))
        what = 'Come in.', HOME, 1.05, -1., .2, 380, .5, ''
        self.assertIsNone(engine.shelved(*what))
        pcm = engine.speech(*what)
        self.assertEqual(engine.speech(*what), pcm)
        self.assertEqual(engine.shelved(*what), pcm)
        self.assertLessEqual(len(engine.troupe.asked), engine.TAKES)
        engine.shelf.flush()
        later = self.engine(sung(2))
        self.assertEqual(later.speech(*what), pcm)          # After a restart as well.
        self.assertFalse(later.troupe.asked)
        for n, other in enumerate(('Come out.', 1, 1., 0., 0., 400, 0., 'before')):
            self.assertIsNone(later.shelved(*what[:n], other, *what[n+1:]))

    def test_sound_that_is_no_use_is_not_kept(self):
        home = ROLES[HOME].pitch
        for bad in (silence(0), silence(1), sung(home, .05), sung(home, 1, .0005)):
            with self.subTest(seconds=len(bad)/RATE):
                engine = self.engine(bad)
                with self.assertRaisesRegex(ValueError, 'No usable speech'):
                    engine.speech('Come in.', HOME)
                self.assertIsNone(engine.shelved('Come in.', HOME))
        engine = self.engine(silence(1), silence(0), sung(home))
        self.assertAlmostEqual(self.heard(engine.speech('Come in.', HOME)).middle, home, delta=.3)

    def test_silence_is_not_kept_when_somebody_waits_for_it(self):
        for bad in (silence(0), silence(1)):
            with self.subTest(seconds=len(bad)/RATE):
                engine = self.engine(bad)
                with self.assertRaisesRegex(ValueError, 'No usable speech'):
                    list(engine.live('Come in.', HOME))
                self.assertIsNone(engine.shelved('Come in.', HOME))     # Or this passage would stay silent for good.

    def test_everybody_is_equally_loud(self):
        import director
        for sid, loud in ((0, .02), (7, .1), (20, .5)):
            engine = self.engine(sung(ROLES[sid].pitch, loud=loud))
            for level in (0., -5.):
                self.assertAlmostEqual(self.heard(engine.speech('Come in.', sid, 1., level)).level, director.LOUD+level, delta=.3)
        shout = samples(self.engine(sung(7, loud=.3)).speech('Run!', HOME, 1., 3.+18))
        self.assertLess(np.abs(shout).max(), .99)               # It is rounded off before it crackles.

    def test_it_is_heard_while_it_is_made(self):
        engine = self.engine(sung(ROLES[HOME].pitch+1, 4))
        live = engine.live('Come in.', HOME)
        self.assertTrue(next(live))
        stream, = engine.troupe.streams
        self.assertLess(stream.read, 15)        # About a second of it, to know how it begins.
        self.assertGreater(len(b''.join(live)), 2*2.5*RATE)
        self.assertEqual(stream.read, 50)
        self.assertAlmostEqual(len(engine.shelved('Come in.', HOME))/2/RATE, 4, delta=.02)      # For the next time.
        # Nobody wants it any more.
        stop = threading.Event()
        live = engine.live('Go away.', HOME, cancelled=stop.is_set)
        next(live)
        stop.set()
        self.assertEqual(list(live), [])
        self.assertLess(engine.troupe.streams[-1].read, 16)
        self.assertTrue(engine.troupe.streams[-1].closed)
        self.assertIsNone(engine.shelved('Go away.', HOME))

    def begins(self, engine, **how):
        """Somebody waits for a line. Which pitch they hear, for how long, and whether everything was closed."""
        sound = self.heard(b''.join(engine.live('Come in.', HOME, **how)))
        self.assertTrue(all(stream.closed for stream in engine.troupe.streams))
        return sound

    def test_what_is_waited_for_begins_where_the_voice_belongs(self):
        home = ROLES[HOME].pitch
        engine = self.engine(sung(home+9, 3), sung(home-6, 3), sung(home+1, 3), sung(home+1.5, 3))
        sound = self.begins(engine)
        self.assertAlmostEqual(sound.middle, home+1, delta=.3)
        self.assertAlmostEqual(sound.seconds, 3, delta=.1)          # Nothing of the others in it, and nothing missing.
        first, second, third = engine.troupe.streams
        self.assertLess(max(first.read, second.read), 15)           # Those were not made to their end.
        # When none of them fits, the nearest has to do.
        far = home+9, home+5, home+10, home+9, home-8
        engine.shelf, engine.troupe = Shelf(self.root/'other'), Cast(*(sung(pitch, 3) for pitch in far))
        self.assertAlmostEqual(self.begins(engine).middle, home+5, delta=.3)
        self.assertEqual(len(engine.troupe.streams), engine.OPENINGS)

    def test_nobody_waits_long_for_a_choice(self):
        home, clock = ROLES[HOME].pitch, [0.]
        engine = self.engine(*(sung(home+9-n, 3) for n in range(5)))
        begin = engine.troupe.begin
        def slow(*what):
            clock[0] += engine.SOON*.6
            return begin(*what)
        engine.troupe.begin = slow
        with patch.object(voice, 'monotonic', lambda: clock[0]):
            self.assertAlmostEqual(self.begins(engine).middle, home+8, delta=.3)
        self.assertEqual(len(engine.troupe.streams), 2)

    def test_everything_is_closed_when_somebody_stops_listening(self):
        home = ROLES[HOME].pitch
        for moment in range(1, 40, 3):          # Before, during and after the choice.
            engine, asked = self.engine(*(sung(home+9, 2) for _ in range(5))), []
            def cancelled():
                asked.append(1)
                return len(asked) >= moment
            self.assertFalse(list(engine.live('Come in.', HOME, cancelled=cancelled)) and len(asked) < moment)
            self.assertTrue(engine.troupe.streams)
            self.assertTrue(all(stream.closed for stream in engine.troupe.streams), moment)
            self.assertIsNone(engine.shelved('Come in.', HOME))
        # The narrator simply walks away.
        def leave():
            for _ in engine.live('Come in.', HOME):
                return
        leave()
        self.assertTrue(all(stream.closed for stream in engine.troupe.streams))

    def test_an_opening_chosen_beforehand_is_used_once(self):
        home = ROLES[HOME].pitch
        what = 'Come in.', HOME, 1., 0., 0., 400, 0., ''
        engine = self.engine(sung(home+9, 3), sung(home+1, 3))
        engine.prepare(*what)
        engine.prepare(*what)       # Twice is no more than once.
        other, chosen = engine.troupe.streams
        self.assertEqual((other.closed, chosen.closed), (True, False))
        self.assertLess(chosen.read, 15)
        sound = self.begins(engine)
        self.assertEqual(len(engine.troupe.streams), 2)
        self.assertAlmostEqual(sound.middle, home+1, delta=.3)
        self.assertAlmostEqual(sound.seconds, 3, delta=.1)
        self.assertIsNone(engine.early)
        # What was finished before needs no opening.
        engine.prepare(*what)
        self.assertEqual(len(engine.troupe.streams), 2)

    def test_a_guess_that_was_wrong_is_given_up(self):
        engine = self.engine(sung(ROLES[HOME].pitch+1, 3))
        for other in (lambda: engine.prepare('Sit down.', HOME, 1., 0., 0., 400, 0., ''), lambda: list(engine.live('Stand up.', HOME)), engine.forgo):
            engine.prepare('Go away.', HOME, 1., 0., 0., 400, 0., '')
            wrong = engine.troupe.streams[-1]
            self.assertFalse(wrong.closed)
            other()
            self.assertTrue(wrong.closed)
        engine.prepare('Come in.', HOME, 1., 0., 0., 400, 0., '', cancelled=lambda: True)
        self.assertIsNone(engine.early)
        self.assertTrue(all(stream.closed for stream in engine.troupe.streams))

    def test_a_loud_beginning_fades_to_the_usual_loudness(self):
        import director
        role = ROLES[HOME]
        loud = 10**((role.level+6-director.Sound(sung(role.pitch, loud=1.)).level)/20)
        engine = self.engine(sung(role.pitch, 1.5, loud), sung(role.pitch, 1.5, .05))
        levels = [self.heard(b''.join(engine.live('One.', HOME))).level-director.LOUD]
        key = engine.key('One.', HOME)
        self.assertAlmostEqual(self.heard(engine.shelved('One.', HOME)).level, director.LOUD, delta=.3)     # The next time it is as it should be.
        for text in ('Two.', 'Three.', 'Four.', 'Five.', 'Six.', 'Seven.'):
            what = text, HOME, 1., 0., 0., 400, 0., key
            levels.append(self.heard(engine.speech(*what)).level-director.LOUD)
            key = engine.key(*what)
        self.assertTrue(.3 < levels[0] < 3, levels)
        self.assertAlmostEqual(levels[1], .6*levels[0], delta=.1)
        for before, after in zip(levels, levels[1:]):
            self.assertLess(abs(after), abs(before)+.02, levels)        # No step that anybody would notice.
        self.assertAlmostEqual(levels[-1], 0, delta=.15)

    def test_a_beginning_from_the_shelf_is_followed_as_well(self):
        """How it ends is found in the finished sound, without the build of the character."""
        home = ROLES[HOME].pitch
        engine = self.engine(np.concatenate((sung(home), sung(home-4))))
        engine.speech('One.', HOME, 1., 0., 0., 400, 2.)
        key = engine.key('One.', HOME, 1., 0., 0., 400, 2.)
        engine.shelf.flush()
        later = self.engine(sung(home))
        self.assertAlmostEqual(later.ending(key, home, 2.).end, home-4, delta=.4)
        self.assertIsNone(later.ending(key, home, 2.).drift)
        self.assertIsNone(later.ending('', home, 0.))
        self.assertIsNone(later.ending('gone', home, 0.))
        self.assertTrue(later.speech('Two.', HOME, after=key))
        self.assertTrue(later.speech('Two.', HOME, after='gone'))


@unittest.skipUnless(np and troupe.installed(CHECK) and importlib.util.find_spec('ptts'), 'The real voices are not here')
class RealVoices(unittest.TestCase):
    """The only one that really speaks."""
    def test_a_short_scene(self):
        import director
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        engine = Engine(CHECK, Shelf(Path(temp.name)))
        self.addCleanup(engine.shelf.flush)
        self.assertFalse(engine.ready())
        for sid in (2, 16):         # A dwarf, and an elf who is a blend.
            role = ROLES[sid]
            engine.warm(sid)
            self.assertTrue(engine.ready())
            first = 'The short road is watched, and I have no wish to meet whoever is watching it.', sid
            second = 'We should take the long one home.', sid, 1., 0., 0., 400, 0., engine.key(*first)
            blocks = list(engine.live(*first))
            self.assertLess(len(blocks[0]), .95*len(b''.join(blocks)))      # It begins before it is finished.
            for pcm, least, most in ((b''.join(blocks), 3., 8.), (engine.speech(*second), 1., 4.)):
                sound = director.Sound(samples(pcm))
                self.assertTrue(least < sound.seconds < most, sound.seconds)
                self.assertAlmostEqual(sound.level, director.LOUD, delta=5)
                self.assertAlmostEqual(sound.middle, role.pitch, delta=5)
            self.assertAlmostEqual(sound.level, director.LOUD, delta=3)


if __name__ == '__main__':
    unittest.main()
