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
from performance import direct, speakable
from player import BLOCK, RATE, Clip, Player


def tone(seconds, level=8000):
    t = np.arange(round(seconds*RATE))
    return (level*np.sin(2*np.pi*220*t/RATE)).astype('<i2').tobytes()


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

    def test_new_dialogue_lets_the_sentence_finish(self):
        self.player.add(Clip(tone(.5)))
        self.player.add(Clip(tone(.5)))
        self.run_blocks(5)
        self.player.finish_line()
        x = self.run_blocks(40)
        self.assertEqual(round(np.count_nonzero(np.abs(x) > 50)/RATE, 1), .4)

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


class Engine:
    """Instant speech. Each character lasts 20 ms."""
    def __init__(self, folder):
        self.folder, self.made, self.hold = folder, [], threading.Event()
        self.hold.set()

    def make(self, text, *_):
        self.hold.wait(3)
        path = self.folder/f'{len(self.made)}.wav'
        self.made.append(text)
        import wave
        with wave.open(str(path), 'wb') as f:
            f.setparams((1, 2, RATE, 0, 'NONE', ''))
            f.writeframes(b'\1\1'*(BLOCK*len(text)))
        return path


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
        while self.player.busy:
            self.player.next_block()
        spans = [e[1][1] for e in self.events if e[0] == 'line']
        self.assertEqual([text[a:b] for a, b in spans], ['Find Aelwyn.', 'She waits by the old mill.'])
        self.assertEqual(played, [1])

    def test_standard_voice_covers_for_the_gpu(self):
        role = dict(actor='Ryan', role='Any', mode='Follow dialogue', note='', colour='Original')
        loading = Mock(ready=False, cached=lambda _: False)
        self.narrator(loading).say(Request('The road is clear.', role=role))
        self.assertTrue(wait(lambda: self.engine.made == ['The road is clear.']))
        loading.make.assert_not_called()

        def broken(job, cancelled, live):
            raise RuntimeError('GPU memory')
        self.player.stop()
        failing = Mock(ready=True, cached=lambda _: False, make=broken)
        self.narrator(failing).say(Request('Run! Get to the bridge.', role=role))
        self.assertTrue(wait(lambda: len(self.engine.made) > 1))
        self.assertIn(('studio_error', 'GPU memory'), self.events)
        self.assertIn('bridge', ' '.join(self.engine.made[1:]))

    def test_opening_is_ready_before_confirmation(self):
        n = self.narrator()
        n.prepare(Request('The gate is open. Come inside.'))
        self.assertTrue(wait(lambda: self.engine.made == ['The gate is open.']))
        self.assertFalse(self.player.busy)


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


WORKER = '''
    import sys, types, time
    sys.path.insert(0, {here!r})
    import acting_worker as w
    class Actor:
        speakers = ['ryan']
        def __init__(self, *_):
            time.sleep(.2)
        def render(self, job, target, send=None, stopped=lambda: False):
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
        engine = type('Engine', (), dict(root=root, cache=root/'audio'))()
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
