"""The promises of the audio path: no clicks, no chopped lines, no needless waiting."""
import io
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

try:
    import numpy as np
except ImportError:
    np = None
from live_audio import Stream
import names
from narration import Narrator, Request
from performance import perform, speakable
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

    def test_speech_that_waits_its_turn_is_in_hand(self):
        stream = Stream()
        self.player.add(Clip(tone(.5)))
        self.player.add(Clip(stream))
        stream.put(tone(3))
        self.assertAlmostEqual(self.player.ahead, 3.5)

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
    pace = 4.
    key = staticmethod(voice.Engine.key)

    def __init__(self, folder):
        self.folder, self.shelf = folder, Shelf(folder)
        self.made, self.voices, self.streamed, self.asked, self.openings = [], [], [], [], []
        self.ready_lines = set()
        self.bad, self.tried = set(), []    # What it cannot speak, and every attempt.
        self.hold, self.more = threading.Event(), threading.Event()     # It may begin, and go on after the first 80 ms.
        self.hold.set(), self.more.set()

    def ready(self):
        return True

    def warm(self, sid=0):
        pass

    def shelved(self, text, *_):
        return b'\1\1'*(BLOCK*len(text)) if text in self.ready_lines else None

    def prepare(self, *what, cancelled=lambda: False):
        while not self.hold.is_set() and not cancelled():
            time.sleep(.005)
        if not cancelled():
            self.openings.append(what)

    def make(self, text, sid):
        self.hold.wait(3)
        self.tried.append(text)
        if text in self.bad:
            raise ValueError('Speech too short.')
        self.made.append(text)
        self.voices.append(sid)
        return b'\1\1'*(BLOCK*len(text))

    def speech(self, *what, hurry=lambda: False, cancelled=lambda: False):
        self.asked.append(what)
        return self.make(*what[:2])

    def live(self, *what, cancelled=lambda: False):
        self.asked.append(what)
        pcm = self.make(*what[:2])
        self.streamed.append(what[0])
        for at in range(0, len(pcm), 8*BLOCK):
            if at:
                self.more.wait(3)
            if cancelled():
                return
            yield pcm[at:at+8*BLOCK]


# Three paragraphs, each of which is one passage.
OPENING = 'The gate is open and the lamps are lit, so come in and warm your hands by the fire.'
MIDDLE = 'My brother went north with the last of the riders, nine days ago, and nobody between here and the river remembers his face.'
END = 'Find him for me before they come down from the hills, and do not stop for anyone who calls your name on the old road!'
LONG = '\n\n'.join((OPENING, MIDDLE, END))


class NarratorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.events = []
        self.engine = Engine(Path(temp.name))
        self.player = Player(None)

    def narrator(self):
        n = Narrator(self.engine, self.player, lambda *e: self.events.append(e))
        self.addCleanup(n.close)
        self.addCleanup(self.engine.more.set)
        self.addCleanup(self.engine.hold.set)
        return n

    def clips(self):
        return list(self.player.clips)

    def spans(self, text):
        return [text[slice(*e[1][1])] for e in self.events if e[0] == 'line']

    def quiet(self, n):
        self.assertTrue(wait(lambda: not (n.jobs or n.working)))

    def test_the_text_used_here_has_three_passages(self):
        self.assertEqual([l.text for l in perform(LONG)[0]], [OPENING, MIDDLE, END])

    @unittest.skipUnless(np, 'Run with the app dependencies')
    def test_the_first_passage_is_heard_while_it_is_made(self):
        n = self.narrator()
        self.engine.more.clear()
        n.say(Request(LONG))
        self.assertTrue(wait(self.clips))
        clip, = self.clips()
        clip.fill()
        self.assertEqual(len(clip.data), 8*BLOCK)       # Only its first 80 ms exist.
        self.assertFalse(clip.complete)
        self.engine.more.set()
        self.assertTrue(wait(lambda: len(self.clips()) == 3))
        clip.fill()
        self.assertTrue(clip.complete)
        self.assertEqual(len(clip.data), 2*BLOCK*len(OPENING))
        self.assertEqual(self.engine.streamed, [OPENING])       # Nobody waits for the others, so there is a choice of takes.
        self.assertEqual(self.engine.made, [OPENING, MIDDLE, END])

    def test_every_passage_knows_the_one_before(self):
        n = self.narrator()
        n.say(Request(LONG, sid=4, pitch=9.))
        self.quiet(n)
        first, second, third = self.engine.asked
        self.assertEqual((first[1], first[6], first[-1]), (4, 4., ''))
        self.assertEqual(second[-1], self.engine.key(*first))
        self.assertEqual(third[-1], self.engine.key(*second))

    def test_new_dialogue_replaces_what_was_not_yet_spoken(self):
        n = self.narrator()
        n.say(Request(LONG))
        self.assertTrue(wait(lambda: len(self.clips()) == 3))
        self.player.current = self.player.clips.popleft()
        n.say(Request('Turn back now.'))
        self.assertTrue(wait(lambda: self.engine.made[-1] == 'Turn back now.' and len(self.clips()) == 1))
        self.assertIsNotNone(self.player.current)      # Still finishing its words.
        self.assertEqual(self.player.cut, 0)

    def test_now_does_not_wait_for_the_end_of_a_word(self):
        n = self.narrator()
        n.say(Request(LONG))
        self.assertTrue(wait(lambda: len(self.clips()) == 3))
        self.player.current = self.player.clips.popleft()
        n.say(Request('Turn back now.'), 'now')
        self.assertTrue(self.player.cut)
        self.assertTrue(wait(lambda: [c.token.text for c in self.clips()] == ['Turn back now.']))

    @unittest.skipUnless(np, 'Run with the app dependencies')
    def test_finished_speech_follows_an_interrupted_sentence_at_once(self):
        n = self.narrator()
        self.player.current = Clip(tone(9))
        self.engine.hold.clear()                       # The engine is still making more of the old text.
        n.say(Request('An old line that takes long.'), 'queue')
        self.assertTrue(wait(lambda: n.working))
        self.engine.ready_lines = {'The gate is open.'}
        n.say(Request('The gate is open.'))
        self.assertEqual(len(self.clips()), 1)
        self.assertLess(self.player.ahead, 1.2)

    def test_queue_and_stop(self):
        n = self.narrator()
        n.say(Request('The first road is long.'))
        n.say(Request('The second road is longer.'), 'queue')
        n.say(Request('The third road is the longest of them.'), 'queue')
        self.assertTrue(wait(lambda: len(self.clips()) == 3))
        self.assertEqual(self.engine.made, ['The first road is long.', 'The second road is longer.', 'The third road is the longest of them.'])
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
    def test_nothing_is_heard_after_stop(self):
        for policy in ('now', 'switch', 'queue'):
            with self.subTest(policy=policy):
                self.player, self.events[:] = Player(None), []
                n = self.narrator()
                self.engine.more.clear()
                n.say(Request(LONG), policy)
                self.assertTrue(wait(self.clips))       # A stream that has only begun.
                self.player.clips[0].source.put(tone(1))
                x = [self.player.next_block()[0] for _ in range(4)]
                self.assertTrue(np.any(x))
                n.stop()
                for _ in range(8):      # The fade.
                    self.player.next_block()
                self.events.clear()
                self.engine.more.set()
                self.quiet(n)
                self.assertFalse(np.any([self.player.next_block()[0] for _ in range(50)]))
                self.assertFalse(self.player.busy)
                self.assertNotIn('line', [e[0] for e in self.events])
                n.close()

    def test_a_stop_in_the_very_last_moment_counts(self):
        """The passage is finished, but it was not handed to the player yet."""
        make = self.engine.make
        for lead in (0, 3):                 # Made live, and made ahead of time.
            with self.subTest(lead=lead):
                self.player, self.engine.made[:] = Player(None), []
                n = self.narrator()
                self.player.add(Clip(bytes(48000*lead)))
                def late(*what):
                    pcm = make(*what)
                    n.stop()
                    return pcm
                with patch.object(self.engine, 'make', late):
                    n.say(Request('The gate is open.'), 'queue')
                    self.assertTrue(wait(lambda: self.engine.made and not n.working))
                self.assertFalse(self.clips())
                n.close()

    @unittest.skipUnless(np, 'Run with the app dependencies')
    def test_highlight_follows_the_text_and_keeps_its_spelling(self):
        n = self.narrator()
        n.rules = {'Aelwyn': 'Ayl win'}
        text = LONG.replace('by the fire', 'by  the fire, Aelwyn')      # And a gap that was misread.
        played = []
        n.say(Request(text, on_play=lambda: played.append(1)))
        self.assertTrue(wait(lambda: len(self.clips()) == 3))
        self.assertIn('Ayl win', self.engine.made[0])
        play(self.player)
        first, second, third = self.spans(text)
        self.assertTrue(text.startswith(first) and 'Aelwyn' in first)
        self.assertEqual((second, third), (MIDDLE, END))
        self.assertEqual(played, [1])

    def test_names_sound_right_and_the_own_spelling_comes_first(self):
        n = self.narrator()
        with patch.object(names, 'book', lambda: {'mirdain': 'meerdine'}):
            n.say(Request('Mirdain’s gate is open.'))
            self.quiet(n)
            n.rules = {'Mirdain': 'Mur dane'}
            n.say(Request('Mirdain’s gate is open.'))
            self.quiet(n)
        self.assertEqual(self.engine.made, ["Meerdine's gate is open.", "Mur dane's gate is open."])

    @unittest.skipUnless(np, 'Run with the app dependencies')
    def test_a_passage_that_cannot_be_spoken_costs_only_itself(self):
        pieces = [OPENING, MIDDLE, END]
        for handed in (False, True):
            for bad in (pieces[:1], pieces[1:2], pieces[2:], pieces[:2], [OPENING, END]):
                with self.subTest(bad=bad, handed=handed):
                    self.player, self.events[:] = Player(None), []
                    self.engine.bad = {speakable(t) for t in bad}
                    self.engine.ready_lines = {speakable(t) for t in pieces if t not in bad} if handed else set()
                    self.engine.made.clear()
                    n = self.narrator()
                    n.say(Request(LONG))
                    self.quiet(n)
                    play(self.player)
                    self.assertEqual(self.spans(LONG), [t for t in pieces if t not in bad])
                    self.assertNotIn('error', [e[0] for e in self.events])

    def test_a_voice_that_says_nothing_at_all_is_reported_once(self):
        for times, closed in ((1, False), (4, False), (4, True)):       # A short text, a dumb voice, a model that will not open.
            with self.subTest(times=times, closed=closed):
                text = '\n\n'.join([MIDDLE]*times)
                self.events.clear(), self.engine.tried.clear()
                self.engine.bad = {speakable(l.text) for l in perform(text)[0]}
                with patch.object(self.engine, 'ready', lambda: not closed):
                    n = self.narrator()
                    n.say(Request(text))
                    self.assertTrue(wait(lambda: 'rendered' in [e[0] for e in self.events]))
                self.assertEqual([e for e in self.events if e[0] == 'error'], [('error', 'Speech too short.')])
                self.assertLessEqual(len(self.engine.tried), 1 if closed else 3)
        # It is not stuck after that.
        self.engine.bad = set()
        n.say(Request('The gate is open.'))
        self.assertTrue(wait(self.clips))

    def test_a_fault_of_a_line_that_was_stopped_is_nobodys_business(self):
        n = self.narrator()
        self.engine.bad = {'The gate is open.'}
        self.engine.hold.clear()
        n.say(Request('The gate is open.'))
        self.assertTrue(wait(lambda: n.working))
        n.stop()
        self.engine.hold.set()
        self.quiet(n)
        self.assertNotIn('error', [e[0] for e in self.events])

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

    @unittest.skipUnless(np, 'Run with the app dependencies')
    def test_finished_speech_does_not_wait_for_a_busy_engine(self):
        n = self.narrator()
        self.engine.hold.clear()
        n.say(Request('An old line that takes long.'))
        self.assertTrue(wait(lambda: n.working))
        self.engine.ready_lines = {OPENING}
        n.say(Request(LONG))
        self.assertEqual(len(self.clips()), 1)          # At once, in the very same moment.
        self.engine.hold.set()
        self.assertTrue(wait(lambda: len(self.clips()) == 3))
        self.assertEqual(self.engine.made[-2:], [MIDDLE, END])
        play(self.player)
        self.assertEqual(self.spans(LONG), [OPENING, MIDDLE, END])

    def test_no_more_is_made_ahead_than_needed(self):
        """A new quest must not wait for the end of an old one."""
        n = self.narrator()
        n.say(Request('\n\n'.join([LONG]*9)))
        self.assertTrue(wait(lambda: self.player.ahead > 9))
        time.sleep(.2)
        self.assertLess(self.player.ahead, 9+.02*len(MIDDLE))
        self.assertLess(len(self.engine.made), 9)
        n.say(Request('Turn back now.'))
        self.assertTrue(wait(lambda: self.engine.made[-1] == 'Turn back now.'))

    def test_the_opening_is_at_hand_before_it_is_wanted(self):
        n = self.narrator()
        request = Request(LONG, sid=3)
        n.prepare(request)
        self.assertTrue(wait(lambda: self.engine.openings))
        self.assertFalse(self.player.busy or self.engine.made or self.events)      # Nobody hears or sees anything of it.
        n.say(request)
        self.assertTrue(wait(lambda: self.engine.asked))
        self.assertEqual(self.engine.asked[0], self.engine.openings[0])     # The very same is then asked for.
        # Also while there is plenty to hear.
        self.quiet(n)
        self.player.add(Clip(bytes(48000*12)))
        n.say(Request('The gate is open.'), 'queue')
        self.assertTrue(wait(lambda: n.working))
        n.prepare(Request('Come inside.'))
        self.assertTrue(wait(lambda: self.engine.openings[-1][0] == 'Come inside.'))
        self.assertNotIn('The gate is open.', self.engine.made)

    def test_a_wrong_guess_never_holds_up_a_real_line(self):
        n = self.narrator()
        self.engine.hold.clear()
        n.prepare(Request('Something that nobody will want.'))
        self.assertTrue(wait(lambda: n.soon is None))
        n.say(Request('The gate is open.'))
        self.assertTrue(wait(lambda: n.working))        # It gave way at once, and not only when it was done.
        self.engine.hold.set()
        self.assertTrue(wait(self.clips))
        self.assertFalse(self.engine.openings)

    def test_a_fault_while_preparing_is_silent(self):
        n = self.narrator()
        with patch.object(self.engine, 'prepare', Mock(side_effect=ValueError('No usable speech'))) as prepare:
            n.prepare(Request('Hmph, 1.'))
            self.assertTrue(wait(lambda: prepare.called))
        n.say(Request('The gate is open.'))
        self.assertTrue(wait(self.clips))
        self.assertNotIn('error', [e[0] for e in self.events])

    def test_nothing_is_prepared_for_a_line_that_was_said_already(self):
        """The guess and the line itself often come within a few milliseconds."""
        n, request, busy = self.narrator(), Request('The gate is open.'), threading.Event()
        n.call(lambda: busy.wait(3))
        n.prepare(request)
        n.say(request)
        busy.set()
        self.assertTrue(wait(self.clips))
        n.stop()
        self.quiet(n)
        time.sleep(.1)
        self.assertFalse(self.engine.openings)

    def test_a_guess_without_any_word_is_nothing_to_complain_about(self):
        n = self.narrator()
        for text in ('', '...'):
            n.prepare(Request(text))
            self.assertTrue(wait(lambda: n.soon is None))
        n.say(Request('The gate is open.'))
        self.assertTrue(wait(self.clips))
        self.assertEqual([e for e in self.events if e[0] == 'error'], [])

    def test_opening_the_model_comes_before_everything_that_waits(self):
        n, order = self.narrator(), []
        self.engine.hold.clear()
        n.say(Request('The first road is long.'))
        self.assertTrue(wait(lambda: n.working))
        n.say(Request('The second road is longer.'), 'queue')
        n.call(lambda: order.extend(self.engine.made))
        self.engine.hold.set()
        self.assertTrue(wait(lambda: len(self.engine.made) == 2))
        self.assertEqual(order, ['The first road is long.'])
        n.call(lambda: 1/0)         # Its failure is told, and the thread lives on.
        self.assertTrue(wait(lambda: ('error', 'division by zero') in self.events))
        n.say(Request('The gate is open.'), 'queue')
        self.assertTrue(wait(lambda: len(self.engine.made) == 3))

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


if __name__ == '__main__':
    unittest.main()
