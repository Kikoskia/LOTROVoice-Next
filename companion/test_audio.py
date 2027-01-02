"""The promises of the audio path: no clicks, no chopped lines, no needless reloads."""
import io
from pathlib import Path
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from unittest.mock import Mock, patch

try:
    import numpy as np
except ImportError:
    np = None
import studio
from live_audio import Stream
from narration import Narrator, Request
from performance import Line, direct, speakable
from player import BLOCK, RATE, Clip, Player
import voice
from voice import Shelf, write_pcm


def tone(seconds, level=8000):
    t = np.arange(round(seconds*RATE))
    return (level*np.sin(2*np.pi*220*t/RATE)).astype('<i2').tobytes()


def play(player):
    """Play to the end on a device that takes everything."""
    while player.busy:
        player.taken(player.next_block()[0])


def wait(check, seconds=3):
    end = time.monotonic()+seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(.005)
    return False


@unittest.skipUnless(np, 'Run with the app dependencies')
class PlayerTests(unittest.TestCase):
    def setUp(self):
        self.player = Player(None)

    def run_blocks(self, count):
        return np.concatenate([self.player.next_block()[0] for _ in range(count)])

    def jump(self, x):
        return np.abs(np.diff(x)).max()

    def test_sentences_follow_with_the_directed_pause(self):
        self.player.add(Clip(tone(.4), pause=300))
        self.player.add(Clip(tone(.4)))
        x = self.run_blocks(60)
        heard = np.flatnonzero(np.abs(x) > 50)
        gap = np.diff(heard).max()/RATE
        self.assertAlmostEqual(gap, .3, delta=.03)

    def test_late_sentence_uses_up_its_pause(self):
        self.player.add(Clip(tone(.2), pause=400))
        self.run_blocks(10+15)          # 300 ms of the pause has already passed
        self.player.add(Clip(tone(.2)))
        x = self.run_blocks(20)
        self.assertLess(np.flatnonzero(np.abs(x) > 50)[0]/RATE, .13)

    def test_stop_fades_instead_of_clicking(self):
        steady = self.jump(np.frombuffer(tone(.2), '<i2').astype(float))
        self.player.add(Clip(tone(3)))
        self.player.add(Clip(tone(3)))
        self.run_blocks(10)
        self.player.stop()
        x = self.run_blocks(30)
        self.assertLess(self.jump(x), steady*1.15)
        self.assertGreater(np.abs(x[:BLOCK]).max(), 1000)
        self.assertFalse(np.any(x[10*BLOCK:]))
        self.assertFalse(self.player.busy)

    def test_pause_holds_the_exact_place(self):
        self.player.add(Clip(tone(1)))
        self.run_blocks(5)
        self.player.pause(True)
        self.run_blocks(8)
        left = self.player.ahead
        self.assertFalse(np.any(self.run_blocks(50)))
        self.assertEqual(self.player.ahead, left)
        self.player.pause(False)
        self.assertTrue(np.any(self.run_blocks(5)))

    def test_new_dialogue_lets_a_short_rest_finish(self):
        self.player.add(Clip(tone(.5)))
        self.player.add(Clip(tone(.5)))
        self.run_blocks(5)
        self.player.finish_line()
        x = self.run_blocks(40)
        self.assertEqual(round(np.count_nonzero(np.abs(x) > 50)/RATE, 1), .4)

    def test_new_dialogue_cuts_between_two_words(self):
        # 300 ms of sound, a gap of 60 ms, and a lot more sound.
        self.player.add(Clip(tone(.4)+bytes(2*BLOCK*3)+tone(5)))
        self.run_blocks(5)
        self.player.finish_line()
        self.player.add(Clip(tone(.3)))
        x = self.run_blocks(80)
        loud = np.flatnonzero(np.abs(x) > 50)
        gaps = np.flatnonzero(np.diff(loud) > 1000)
        self.assertEqual(len(gaps), 1)
        self.assertAlmostEqual(loud[gaps[0]]/RATE, .3, delta=.03)       # It ended where the gap was.
        self.assertFalse(self.player.busy)

    def test_a_sentence_without_any_gap_fades(self):
        steady = self.jump(np.frombuffer(tone(.2), '<i2').astype(float))
        self.player.add(Clip(tone(9)))
        self.run_blocks(5)
        self.player.finish_line()
        x = self.run_blocks(160)
        self.assertLess(np.flatnonzero(np.abs(x) > 50)[-1]/RATE, .8)
        self.assertLess(self.jump(x), steady*1.15)

    def test_new_dialogue_ends_a_pause(self):
        self.player.add(Clip(tone(2)))
        self.run_blocks(5)
        self.player.pause(True)
        self.run_blocks(8)
        self.player.finish_line()
        self.player.add(Clip(tone(.2)))
        self.assertTrue(np.any(self.run_blocks(20)))
        self.assertFalse(self.player.busy)

    def listen(self, pace, known=None, seconds=12., chunk=.8):
        """A voice made at this pace, with quiet spots as in speech. Returns when it starts and the silences within it."""
        now = [0.]
        stream = Stream(seconds, known, lambda: now[0])
        voice = np.frombuffer(tone(seconds), '<i2').copy()
        for spot in range(1, int(seconds/.45)+1):
            at = int(spot*.45*RATE)
            voice[at-1440:at] = 0       # 60 ms, as between words.
        sent, began, silent, gaps, torn, last = 0., None, 0, [], 0, None
        while now[0] < 60 and (sent < seconds or self.player.busy):
            if sent < seconds and (now[0]-.4)*pace >= min(seconds, sent+chunk):
                if not sent:
                    self.player.add(Clip(stream))
                end = min(seconds, sent+chunk)
                stream.put(voice[int(sent*RATE):int(end*RATE)].tobytes())
                sent = end
                if sent >= seconds:
                    stream.finish()
            block, _ = self.player.next_block()
            if np.abs(block).max() > 50:
                if began is None:
                    began = now[0]
                elif silent > 6:
                    gaps.append(silent*.02)
                    torn += last is not None and not last
                silent = 0
            else:
                if not silent:      # Did it stop in a quiet spot, or within a sound?
                    last = bool(self.player.current is None and self.player.clips and len(self.player.clips[0].data) > 960)
                silent += 1
            now[0] += .02
        return began, gaps, torn

    def test_a_voice_slower_than_the_listener_is_not_chopped_up(self):
        for pace in (1.5, 1.05):
            with self.subTest(pace=pace):
                began, gaps, _ = self.listen(pace)
                self.assertLess(began, 2.1)
                self.assertFalse(gaps)
        for pace, most in ((.9, 3), (.75, 3), (.6, 4)):
            with self.subTest(pace=pace):
                _, gaps, torn = self.listen(pace)
                self.assertLessEqual(len(gaps), most)       # It used to be 14, a third of a second apart.
                self.assertFalse(torn)                      # They fall between words.
        began, gaps, _ = self.listen(.9, known=.9)          # Known from the line before, so it starts later instead.
        self.assertFalse(gaps)
        self.assertLess(began, 4)

    def test_slow_stream_waits_for_a_reserve(self):
        stream = Stream()
        self.player.add(Clip(stream))
        stream.put(tone(.1))
        self.assertFalse(np.any(self.run_blocks(10)))      # Not enough to start on
        stream.put(tone(.4))
        self.assertTrue(np.any(self.run_blocks(25)))
        self.assertFalse(np.any(self.run_blocks(10)))      # Ran dry, silent, still waiting
        self.assertTrue(self.player.busy)
        stream.put(tone(.2))
        stream.finish()
        self.assertTrue(np.any(self.run_blocks(12)))
        self.assertFalse(self.player.busy)

    def test_unplugged_device_resumes_without_losing_a_word(self):
        heard = io.BytesIO()
        opened = []
        class Sink:
            def __init__(self):
                opened.append(self)
                self.left = 9 if len(opened) == 1 else 10**6
            def write(self, data):
                self.left -= 1
                if self.left < 0:
                    raise OSError('unplugged')
                heard.write(data)
            def close(self):
                pass
        player = Player(Sink)
        player.volume = 100
        clip = tone(.5)
        player.add(Clip(clip))
        with patch.object(player.wake, 'wait', lambda *_: time.sleep(.001)):
            player.start()
            self.assertTrue(wait(lambda: not player.busy))
            player.close()
        x = np.frombuffer(heard.getvalue(), '<i2')
        self.assertEqual(len(opened), 2)
        self.assertEqual(np.count_nonzero(x), np.count_nonzero(np.frombuffer(clip, '<i2')))

    def play(self, sink, **options):
        player = Player(sink, **options)
        player.volume = 100
        self.addCleanup(player.close)
        player.start()
        return player

    def test_headphones_plugged_in_mid_sentence(self):
        """Blocks that the old device still held are played by the new one."""
        heard, opened = io.BytesIO(), []
        class Sink:
            depth = 11
            def __init__(self):
                opened.append(self)
                self.held, self.stale = [], False
            def write(self, data):
                self.held.append(data)
                while len(self.held) > self.depth:
                    heard.write(self.held.pop(0))
                time.sleep(.002)
            def moved(self):
                return self.stale
            def close(self):
                left, self.held = self.held, []
                return left
        clock = [0.]
        def now():
            clock[0] += .01
            return clock[0]
        player = self.play(Sink, clock=now)
        clip = tone(1.5)
        player.add(Clip(clip))
        self.assertTrue(wait(lambda: len(heard.getvalue()) > 20000))
        opened[0].stale = True
        self.assertTrue(wait(lambda: len(opened) == 2 and not player.busy))
        for block in opened[1].held:
            heard.write(block)
        x = np.frombuffer(heard.getvalue(), '<i2')
        self.assertEqual(np.count_nonzero(x), np.count_nonzero(np.frombuffer(clip, '<i2')))

    def test_ready_means_running_with_almost_nothing_queued(self):
        sizes, writes = [], []
        class Sink:
            depth = 11
            def write(self, data):
                sizes.append(self.depth)
                writes.append(any(data))
                time.sleep(.002)
            def close(self):
                pass
        player = self.play(Sink)
        player.keep_ready(True)
        self.assertTrue(wait(lambda: len(writes) > 12))
        self.assertEqual(sizes[-1], 1)
        before = len(writes)
        player.add(Clip(tone(.5)))
        self.assertTrue(wait(lambda: True in writes))
        self.assertLessEqual(writes.index(True)-before, 2)
        self.assertEqual(sizes[writes.index(True)], 8)

    def test_speech_without_a_device_is_dropped_in_time(self):
        told = []
        def broken():
            raise OSError('no device')
        clock = [0.]
        def now():
            clock[0] += .5
            return clock[0]
        player = Player(broken, lambda *e: told.append(e[0]), now)
        self.addCleanup(player.close)
        player.add(Clip(tone(1)))
        with patch.object(player.wake, 'wait', lambda *_: time.sleep(.001)):
            player.start()
            self.assertTrue(wait(lambda: 'silent' in told))
        self.assertEqual(told.count('audio_error'), 1)
        self.assertFalse(player.busy)

    def test_a_lost_device_leaves_nothing_behind(self):
        """A sentence was making way when the sound went. What is said much later is heard in full."""
        works, heard, clock = [1], io.BytesIO(), [0.]
        class Sink:
            def write(self, data):
                if not works:
                    raise OSError('gone')
                heard.write(data)
            def close(self):
                pass
        def now():
            clock[0] += .01
            return clock[0]
        told = []
        player = Player(Sink, lambda *e: told.append(e[0]), now)
        player.volume = 100
        self.addCleanup(player.close)
        def later(seconds=None):
            clock[0] += seconds or 0
            player.wake.release()
            time.sleep(.0005)
            player.wake.acquire()
        with patch.object(player.wake, 'wait', later):
            player.current = Clip(tone(5))
            player.finish_line()
            self.assertTrue(player.ending)
            works.clear()
            player.start()
            self.assertTrue(wait(lambda: 'silent' in told))
            works.append(1)
            heard.seek(0), heard.truncate()
            player.add(Clip(tone(2)))
            self.assertTrue(wait(lambda: told.count('silent') == 2))
        x = np.frombuffer(heard.getvalue(), '<i2')
        self.assertAlmostEqual(np.count_nonzero(np.abs(x) > 50)/RATE, 2, delta=.05)

    def refusing(self, good=lambda data: not any(data)):
        """A device that opens without complaint and then turns sound away."""
        told, began, clock = [], [], [0.]
        class Sink:
            def write(self, data):
                if not good(data):
                    raise OSError('refused')
            def close(self):
                pass
        def now():
            clock[0] += .01
            return clock[0]
        player = Player(Sink, lambda *e: told.append(e[0]), now)
        self.addCleanup(player.close)
        def later(seconds=None):
            clock[0] += seconds or 0
            time.sleep(.0005)
        p = patch.object(player.wake, 'wait', later)
        p.start()
        self.addCleanup(p.stop)
        player.add(Clip(tone(1), on_start=lambda: began.append(clock[0])))
        player.start()
        return player, told, began, clock

    def test_a_line_counts_only_once_the_device_took_it(self):
        player, told, began, clock = self.refusing()
        self.assertTrue(wait(lambda: 'silent' in told))
        self.assertFalse(began)
        self.assertEqual(told.count('audio_error'), 1)
        self.assertNotIn('audio_ok', told)          # Silence that goes through proves nothing.
        self.assertLess(clock[0], 40)               # It does not try for ever.
        self.assertFalse(player.busy)

    def test_sound_that_passes_later_is_reported_then(self):
        open_now = []
        player, told, began, _ = self.refusing(lambda data: open_now or not any(data))
        self.assertTrue(wait(lambda: 'audio_error' in told))
        self.assertFalse(began)
        open_now.append(1)
        self.assertTrue(wait(lambda: began and 'audio_ok' in told and not player.busy))
        self.assertEqual(len(began), 1)

    def test_a_working_output_is_found(self):
        from live_audio import route
        found = {'Windows default': -1, '1 · Speakers': 0, '2 · Headset': 1}
        self.assertEqual(route(None, found, 1), [-1, 1, 0])
        self.assertEqual(route('1 · Headset', found, 0), [1, -1, 0])        # Windows has renumbered it.
        self.assertEqual(route('3 · Unplugged', found, 0), [-1, 0, 1])
        del found['Windows default']                                        # That route is broken on some computers.
        self.assertEqual(route(None, found, 1), [1, 0])
        self.assertEqual(route('Windows default', found, 4294967295), [0, 1])
        self.assertEqual(route(None, {}, 0), [])

    def test_a_failing_listener_does_not_end_playback(self):
        heard = []
        class Sink:
            def write(self, data):
                heard.append(any(data))
            def close(self):
                pass
        def bad(*_):
            raise RuntimeError('window is gone')
        player = Player(Sink, bad)
        self.addCleanup(player.close)
        with patch.object(sys, 'excepthook'):
            player.start()
            player.add(Clip(tone(.1), on_start=bad))
            self.assertTrue(wait(lambda: not player.busy and heard))
            heard.clear()
            player.add(Clip(tone(.1)))
            self.assertTrue(wait(lambda: any(heard)))


class Engine:
    """Instant speech. Each character lasts 20 ms."""
    def __init__(self, folder):
        self.folder, self.made, self.hold = folder, [], threading.Event()
        self.voices, self.ready_lines = [], set()
        self.bad, self.tried = set(), []    # What it cannot speak, and every attempt.
        self.shelf = Shelf(folder)
        self.hold.set()

    def understudy(self):
        return None

    def prepared(self, text, *_):
        return text in self.made

    def shelved(self, text, *_):
        return b'\1\1'*(BLOCK*len(text)) if text in self.ready_lines else None

    def ready(self, sid=0):
        return True

    def speech(self, text, sid=0, *_, **__):
        self.hold.wait(3)
        self.tried.append(text)
        if text in self.bad:
            raise ValueError('Speech too short.')
        self.made.append(text)
        self.voices.append(sid)
        return b'\1\1'*(BLOCK*len(text))


class NarratorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.events = []
        self.engine = Engine(Path(temp.name))
        self.player = Player(None)
        self.studio = None

    def narrator(self, studio=None):
        n = Narrator(self.engine, self.player, lambda *e: self.events.append(e), studio)
        self.addCleanup(n.close)
        return n

    def clips(self):
        return [c for c in self.player.clips]

    def test_new_dialogue_replaces_what_was_not_yet_spoken(self):
        n = self.narrator()
        n.say(Request('The first road is long. The second road is longer.'))
        self.assertTrue(wait(lambda: len(self.clips()) == 2))
        self.player.current = self.player.clips.popleft()
        n.say(Request('Turn back now.'))
        self.assertTrue(wait(lambda: self.engine.made[-1] == 'Turn back now.' and len(self.clips()) == 1))
        self.assertIsNotNone(self.player.current)      # Still finishing its sentence
        self.assertEqual(self.player.cut, 0)

    @unittest.skipUnless(np, 'Run with the app dependencies')
    def test_prepared_speech_follows_an_interrupted_sentence_at_once(self):
        n = self.narrator()
        self.player.current = Clip(tone(9))
        self.engine.hold.clear()                       # The engine is still making more of the old text.
        n.say(Request('An old line that takes long.'), 'queue')
        self.assertTrue(wait(lambda: n.working))
        self.engine.ready_lines = {'The gate is open.'}
        n.say(Request('The gate is open.'))
        self.assertEqual(len(self.clips()), 1)
        self.assertLess(self.player.ahead, 1.2)
        self.engine.hold.set()

    def test_queue_and_stop(self):
        n = self.narrator()
        n.say(Request('The first road is long.'))
        n.say(Request('The second road is longer.'), 'queue')
        self.assertTrue(wait(lambda: len(self.clips()) == 2))
        n.stop()
        self.assertFalse(self.clips())
        self.assertTrue(wait(lambda: not n.busy))

    def test_stop_during_synthesis(self):
        n = self.narrator()
        self.engine.hold.clear()
        n.say(Request('This one is cancelled.'))
        self.assertTrue(wait(lambda: n.working))
        n.stop()
        n.say(Request('This one is heard.'))
        self.engine.hold.set()
        self.assertTrue(wait(lambda: len(self.clips()) == 1 and not n.working))
        self.assertEqual(self.engine.made[-1], 'This one is heard.')

    @unittest.skipUnless(np, 'Run with the app dependencies')
    def test_highlight_follows_the_text_and_keeps_its_spelling(self):
        n = self.narrator()
        n.rules = {'Aelwyn': 'Ayl win'}
        text = 'Find Aelwyn. She waits by the old mill.'
        played = []
        n.say(Request(text, on_play=lambda: played.append(1)))
        self.assertTrue(wait(lambda: len(self.clips()) == 2))
        self.assertIn('Ayl win', self.engine.made[0])
        play(self.player)
        spans = [e[1][1] for e in self.events if e[0] == 'line']
        self.assertEqual([text[a:b] for a, b in spans], ['Find Aelwyn.', 'She waits by the old mill.'])
        self.assertEqual(played, [1])

    def test_standard_voice_covers_for_the_gpu(self):
        role = dict(actor='Ryan', role='Any', mode='Follow dialogue', note='', colour='Original')
        loading = Mock(ready=False, shelved=lambda _: None)
        self.narrator(loading).say(Request('The road is clear.', role=role))
        self.assertTrue(wait(lambda: self.engine.made == ['The road is clear.']))
        loading.make.assert_not_called()

        def broken(job, cancelled, live, shape):
            raise RuntimeError('GPU memory')
        self.player.stop()
        failing = Mock(ready=True, shelved=lambda _: None, make=broken)
        self.narrator(failing).say(Request('Run! Get to the bridge.', role=role))
        self.assertTrue(wait(lambda: len(self.engine.made) > 1))
        self.assertIn(('studio_error', 'GPU memory'), self.events)
        self.assertIn('bridge', ' '.join(self.engine.made[1:]))

    def test_a_piece_that_cannot_be_spoken_costs_only_itself(self):
        text = 'The gate is open. Hmph, 1. Come inside. Mind the step.'
        pieces = [l.text for l in direct(text)]
        for handed in (False, True):
            for bad in (pieces[:1], pieces[1:2], pieces[-1:], pieces[:2], [pieces[0], *pieces[2:]]):
                with self.subTest(bad=bad, handed=handed):
                    self.player, self.events[:] = Player(None), []
                    self.engine.bad = {speakable(t) for t in bad}
                    self.engine.ready_lines = {speakable(t) for t in pieces if t not in bad} if handed else set()
                    self.engine.made.clear()
                    n = self.narrator()
                    n.say(Request(text))
                    self.assertTrue(wait(lambda: not (n.jobs or n.working)))
                    play(self.player)
                    spans = [e[1][1] for e in self.events if e[0] == 'line']
                    self.assertEqual([text[a:b] for a, b in spans], [t for t in pieces if t not in bad])
                    self.assertNotIn('error', [e[0] for e in self.events])

    def test_a_voice_that_says_nothing_at_all_is_reported_once(self):
        text = ' '.join(f'Sentence number {i} is here.' for i in range(9))
        pieces = [speakable(l.text) for l in direct(text)]
        for count, closed in ((2, False), (9, False), (9, True)):       # A short text, a dumb voice, a model that will not open.
            with self.subTest(count=count, closed=closed):
                self.events.clear(), self.engine.tried.clear()
                self.engine.bad = set(pieces)
                with patch.object(self.engine, 'ready', lambda sid=0: not closed):
                    n = self.narrator()
                    n.say(Request(' '.join(pieces[:count])))
                    self.assertTrue(wait(lambda: 'rendered' in [e[0] for e in self.events]))
                self.assertEqual([e for e in self.events if e[0] == 'error'], [('error', 'Speech too short.')])
                self.assertLessEqual(len(self.engine.tried), 1 if closed else 3)
        # It is not stuck after that.
        self.engine.bad = set()
        n.say(Request('The gate is open.'))
        self.assertTrue(wait(lambda: self.clips()))

    def test_working_ahead_steps_over_a_piece_that_cannot_be_spoken(self):
        self.engine.bad = {'The gate is open.'}
        text = 'The gate is open. Come inside. Mind the step.'
        for ask in (lambda n: n.prepare(Request(text)), lambda n: n.foresee([Request(text)])):
            self.engine.made.clear()
            ask(self.narrator())
            self.assertTrue(wait(lambda: 'Come inside.' in self.engine.made))
        self.assertFalse(self.events)

    def test_the_deepest_and_highest_voices_speak_every_line(self):
        """The depth of a character and that of a sentence can add up to more than the voice takes."""
        real = self.engine = voice.Engine(self.engine.folder)
        real.tts = Mock(generate=lambda text, sid, speed: Mock(samples=np.ones(9000)*.1, sample_rate=RATE))
        n = self.narrator()
        for pitch in (-4., 4.):
            with patch.object(n, 'plan', lambda *_: iter([Line('The gate is open.', 1., d, 0., 300, 'Natural') for d in (0., 3., -3.)])):
                n.say(Request('The gate is open.', pitch=pitch), 'queue')
                self.assertTrue(wait(lambda: not (n.jobs or n.working)))
        self.assertEqual(len(self.clips()), 6)
        real.shelf.flush()          # Before the folder goes.

    def test_what_is_still_promised(self):
        n = self.narrator()
        first, second = Request('The first road is long.'), Request('The second road is longer.')
        n.say(first)
        self.assertTrue(wait(lambda: self.clips() and not n.working))
        self.player.next_block()
        n.say(second, 'queue')
        self.assertTrue(wait(lambda: n.promised == [first, second]))
        self.engine.hold.clear()
        third = Request('The third road is the longest of them.')
        n.say(third)
        self.assertTrue(self.player.current)            # The first is fading, and that no longer counts.
        self.assertEqual(n.promised, [third])
        n.stop()
        self.assertEqual(n.promised, [])                # Though the engine is still at it.
        self.engine.hold.set()

    def test_opening_is_ready_before_confirmation(self):
        n = self.narrator()
        n.prepare(Request('The gate is open. Come inside.'))
        self.assertTrue(wait(lambda: self.engine.made == ['The gate is open.']))
        self.assertFalse(self.player.busy)

    def test_predicted_lines_are_made_in_quiet_moments_only(self):
        n = self.narrator()
        ahead = 'The pass is open again after the long winter storms. You may cross it now.'
        n.say(Request('One moment.'))
        self.assertTrue(wait(lambda: self.clips()))
        n.foresee([Request(ahead)])
        time.sleep(.4)
        self.assertEqual(self.engine.made, ['One moment.'])     # Something is waiting to be heard.
        self.player.stop()
        self.assertTrue(wait(lambda: len(self.engine.made) > 1))
        time.sleep(.1)
        self.assertEqual(' '.join(self.engine.made[1:]), ahead)
        self.assertFalse(self.player.busy)
        # A line that is really needed goes first.
        self.engine.hold.clear()
        n.foresee([Request(f'Guess number {i} is a fairly long sentence.') for i in range(5)])
        self.assertTrue(wait(lambda: len(n.later) == 4))
        n.say(Request('Now!'))
        self.engine.hold.set()
        self.assertTrue(wait(lambda: 'Now!' in self.engine.made))
        self.assertLessEqual(self.engine.made.index('Now!'), 4)     # After one guess that was under way.

    def test_prepared_speech_does_not_wait_for_a_busy_engine(self):
        n = self.narrator()
        self.engine.hold.clear()
        n.say(Request('An old line that takes long.'))
        self.assertTrue(wait(lambda: n.working))
        self.engine.ready_lines = {'The gate is open.'}
        n.say(Request('The gate is open. Come inside.'))
        self.assertEqual(len(self.clips()), 1)          # At once, in the very same moment.
        self.engine.hold.set()
        self.assertTrue(wait(lambda: len(self.clips()) == 2))
        self.assertEqual(self.engine.made[-1], 'Come inside.')
        play(self.player)
        text = 'The gate is open. Come inside.'
        spans = [e[1][1] for e in self.events if e[0] == 'line']
        self.assertEqual([text[a:b] for a, b in spans], ['The gate is open.', 'Come inside.'])

    def test_a_wrong_guess_never_holds_up_a_real_line(self):
        helper = Engine(self.engine.folder)
        helper.hold.clear()         # It is busy with something long.
        self.engine.understudy = lambda: helper
        n = self.narrator()
        n.foresee([Request('The pass is open again after the long winter storms.'), Request('Then we can go.')])
        self.assertTrue(wait(lambda: n.guessing))
        started = time.monotonic()
        n.say(Request('Something else entirely.'))
        self.assertTrue(wait(lambda: self.clips()))
        self.assertLess(time.monotonic()-started, .3)
        self.assertEqual(self.engine.made, ['Something else entirely.'])
        helper.hold.set()
        self.assertTrue(wait(lambda: len(helper.made) == 2 and not n.guessing))

    def test_the_helper_waits_for_the_line_being_said(self):
        helper = Engine(self.engine.folder)
        calls = []
        self.engine.understudy = lambda: (calls.append(1), helper)[1]
        n = self.narrator()
        self.engine.hold.clear()
        n.say(Request('The first line of a new quest.'))
        self.assertTrue(wait(lambda: n.working))
        n.foresee([Request('Then we can go.')])
        time.sleep(.3)
        self.assertFalse(calls)             # Not even loaded, while the processor is needed.
        self.engine.hold.set()
        self.assertTrue(wait(lambda: helper.made == ['Then we can go.']))

    def test_an_exception_in_a_listener_is_survived(self):
        n = Narrator(self.engine, self.player, Mock(side_effect=RuntimeError('window is gone')))
        self.addCleanup(n.close)
        with patch.object(sys, 'excepthook'):
            n.say(Request('The first.'))
            self.assertTrue(wait(lambda: not n.working and self.clips()))
            n.say(Request('The second.'))
            self.assertTrue(wait(lambda: 'The second.' in self.engine.made))


@unittest.skipUnless(np, 'Run with the app dependencies')
class DepthTests(unittest.TestCase):
    def voice(self, seconds=1.5, pitch=140):
        t = np.arange(round(seconds*RATE))/RATE
        x = sum(np.sin(2*np.pi*pitch*k*t)/k for k in range(1, 9))*(.6+.4*np.sin(2*np.pi*3*t))
        return (x*6000).astype('<i2').tobytes()

    def pitch(self, pcm):
        x = np.frombuffer(pcm, '<i2')[4000:-4000].astype(float)
        spectrum = np.abs(np.fft.rfft(x*np.hanning(len(x)), 1 << 18))
        low = round(60*(1 << 18)/RATE)
        return (spectrum[low:round(260*(1 << 18)/RATE)].argmax()+low)*RATE/(1 << 18)

    def test_deeper_and_lighter_at_the_same_pace(self):
        from depth import shifted
        raw = self.voice()
        for semitones in (-4, -1.5, 1.5, 4):
            out = shifted(raw, semitones)
            self.assertEqual(len(out), len(raw))
            self.assertAlmostEqual(12*np.log2(self.pitch(out)/140), semitones, delta=.25)
        self.assertEqual(shifted(raw, 0), raw)

    def test_pieces_of_any_size_give_the_same_sound(self):
        from depth import Depth, shifted
        raw, shape = self.voice(), Depth(-3)
        parts = [shape.push(raw[i:i+999]) for i in range(0, len(raw), 999)]
        self.assertTrue(any(parts[:12]))            # It does not wait for the end.
        self.assertEqual(b''.join(parts)+shape.finish(), shifted(raw, -3))

    def test_the_expressive_voice_follows_the_slider(self):
        raw = self.voice()
        role = dict(actor='Ryan', role='Any', mode='Follow dialogue', note='', colour='Original')
        heard = {}
        for semitones in (-4, 4):
            player = Player(None)
            with tempfile.TemporaryDirectory() as tmp:
                n = Narrator(Engine(Path(tmp)), player, lambda *e: None, Mock(ready=True, shelved=lambda _: raw))
                n.say(Request('The road is clear.', pitch=semitones, role=role))
                self.assertTrue(wait(lambda: player.clips))
                heard[semitones] = bytes(player.clips[0].data)
                n.close()
        self.assertGreater(self.pitch(heard[4]), 1.4*self.pitch(heard[-4]))


class ShelfTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_answers_at_once_and_writes_later(self):
        shelf = Shelf(self.folder)
        started, slow = threading.Event(), threading.Event()
        with patch('voice.write_pcm', lambda path, pcm: (started.set(), slow.wait(2), write_pcm(path, pcm))):
            shelf.put('a', b'\1\0'*50)
            self.assertTrue(started.wait(1))
            self.assertEqual(shelf.get('a'), b'\1\0'*50)        # The disk is still busy.
            slow.set()
            shelf.flush()
        self.assertEqual(Shelf(self.folder).get('a'), b'\1\0'*50)
        shelf.path('a').write_bytes(b'RIFF')
        self.assertIsNone(Shelf(self.folder).get('a'))

    def test_stays_within_its_room(self):
        shelf = Shelf(self.folder)
        shelf.ROOM = 1000
        for i in range(9):
            shelf.put(str(i), bytes([i+1])*300)
        self.assertLessEqual(shelf.size, 1000)
        shelf.flush()
        self.assertEqual(shelf.get('0'), b'\1'*300)     # Back from disk.
        shelf.trim(1400)
        self.assertLessEqual(sum(p.stat().st_size for p in self.folder.glob('*.wav')), 1400)


class DownloadTests(unittest.TestCase):
    def test_an_interrupted_download_continues(self):
        data, asked = bytes(range(256))*9000, []
        class Reply:
            def __init__(self, start):
                self.status, self.at, self.stop = 206 if start else 200, start, start+900_000
                self.headers = {'Content-Length': str(len(data)-start)}
            def __enter__(self):
                return self
            def __exit__(self, *_):
                pass
            def read(self, n):
                if self.at >= self.stop:
                    raise ConnectionResetError('lost')
                block = data[self.at:min(self.at+300_000, self.stop)]
                self.at += len(block)
                return block
        def open_url(request, timeout):
            start = int(request.headers.get('Range', 'bytes=0-')[6:-1])
            asked.append(start)
            return Reply(start)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'voices.part'
            with patch('voice.urllib.request.urlopen', open_url), patch('voice.sleep'):
                voice.download('https://example.invalid', target, 10**7, lambda _: None)
            self.assertEqual(target.read_bytes(), data)
        self.assertEqual(asked, [0, 900_000, 1_800_000])


class Delivery(unittest.TestCase):
    TEXT = ('The wolves came down from the hills three nights ago. They were not hunting for food. '
            'My brother went out to find the flock. He took the old road by the river. He has not come home.')

    def test_neighbouring_sentences_differ(self):
        lines = list(direct(self.TEXT))
        self.assertGreater(max(l.level for l in lines)-min(l.level for l in lines), 1.2)
        self.assertGreater(lines[0].pitch-lines[-1].pitch, .5)
        self.assertGreater(len({l.pause for l in lines}), 3)
        self.assertEqual(lines, list(direct(self.TEXT)))

    def test_whisper_stays_below_a_shout(self):
        hush, run = next(direct('Keep your voice down.')), next(direct('Sound the alarm!'))
        self.assertLess(hush.level, run.level-4)
        self.assertLess(hush.tempo, run.tempo)

    def test_quick_opening_breaks_at_a_breath(self):
        text = ('When the last of the winter snows had melted from the high passes, and the river ran loud '
                'again beneath the bridge, we sent three riders north to look for your people.')
        lines = list(direct(text))
        self.assertTrue(lines[0].text.endswith(','))
        self.assertLess(len(lines[0].text), 75)
        self.assertEqual(' '.join(l.text for l in lines), text)

    def test_lone_words_lean_on_the_next(self):
        line = next(direct('Hush! They are listening.'))
        self.assertEqual(line.text, 'Hush! They are listening.')
        self.assertEqual(speakable(line.text), 'Hush, They are listening.')
        self.assertEqual(speakable('The road is clear'), 'The road is clear.')
        self.assertEqual(speakable('The road,'), 'The road,')

    def test_spelling_of_marks_changes_nothing(self):
        curly, plain = '‘Don’t go…’', "'Don't go...'"
        self.assertEqual(speakable(curly), speakable(plain))
        self.assertEqual(speakable(plain), "Don't go...")
        self.assertEqual(speakable("'Tis late."), "'Tis late.")
        a, b = (next(direct(t+' And then we left.')) for t in (curly, plain))
        self.assertEqual(a[1:], b[1:])


WORKER = '''
    import sys, types, time
    sys.path.insert(0, {here!r})
    import acting_worker as w
    class Actor:
        speakers = ['ryan']
        def __init__(self, *_):
            time.sleep(.2)
        def render(self, job, target, send=None, stopped=lambda: False):
            # Loading a library while the parent is silent must not wait for its next word.
            try:
                import numpy, sqlite3
            except ImportError:
                pass
            if job['text'] == 'bad':
                raise ValueError('unusable')
            for _ in range(40):
                if stopped():
                    raise w.Stopped()
                if send:
                    send(bytes(960))
                    time.sleep(.01)
            if target:
                import wave
                with wave.open(str(target), 'wb') as f:
                    f.setparams((1, 2, 24000, 0, 'NONE', ''))
                    f.writeframes(bytes(9600))
            return dict(seconds=1, render=1, first=.1)
    w.Actor = Actor
    w.main()
'''


class WorkerTests(unittest.TestCase):
    """A real child process speaking the real protocol, with a stand-in for the model."""
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        (root/'audio').mkdir()
        script = root/'worker.py'
        script.write_text(textwrap.dedent(WORKER).format(here=str(Path(__file__).resolve().parent)))
        self.spawned = []
        popen = studio.subprocess.Popen
        def spawn(command, **options):
            self.spawned.append(command)
            return popen([sys.executable, '-u', str(script), 'model', '--fast'], **options)
        engine = type('Engine', (), dict(root=root, cache=root/'audio', shelf=Shelf(root/'audio')))()
        for target, value in (('accelerated', lambda _: True), ('studio_python', lambda _: sys.executable)):
            p = patch.object(studio, target, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(studio.subprocess, 'Popen', spawn)
        p.start()
        self.addCleanup(p.stop)
        self.studio = studio.Studio(engine, lambda _: None)
        self.addCleanup(self.studio.unload)

    def job(self, text='Stay close.'):
        return dict(text=text, actor='Ryan', mood='Natural', engine='Live')

    def test_stop_keeps_the_model_loaded(self):
        ready = threading.Event()
        self.studio.start(done=lambda ok: ready.set())
        self.assertFalse(self.studio.ready)
        self.assertTrue(ready.wait(10))
        self.assertTrue(self.studio.ready)
        blocks = []
        with self.assertRaises(InterruptedError):
            self.studio.make(self.job(), lambda: len(blocks) > 3, lambda s: blocks.extend([1]*5))
        self.assertTrue(self.studio.ready)
        streams = []
        self.assertIsNone(self.studio.make(self.job('Run!'), lambda: False, streams.append))
        received = b''.join(iter(streams[0].blocks.get_nowait, None))
        self.assertEqual(len(received), 40*960)     # Nothing left over from the stopped take
        self.assertEqual(len(self.spawned), 1)

    def test_a_bad_line_does_not_end_the_session(self):
        with self.assertRaisesRegex(RuntimeError, 'unusable'):
            self.studio.make(self.job('bad'), lambda: False, lambda _: None)
        self.studio.make(self.job(), lambda: False, lambda _: None)
        self.assertEqual(len(self.spawned), 1)


if __name__ == '__main__':
    unittest.main()
