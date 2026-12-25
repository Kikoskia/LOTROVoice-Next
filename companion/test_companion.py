import tempfile
import unittest
from pathlib import Path
from threading import Event
from dialogue import cast, clean, pronounce, segments, StableText, Pipeline, FEMALE
from voice import Engine


class TestCompanion(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(cast('  Maître ', {}),cast('MAÎTRE', {}))
        self.assertEqual(cast('Maître', {'assignments':{'maître':0}}),0)
        self.assertIn(cast('Guard', {'group':'British','style':'Female'}),FEMALE)
        self.assertEqual(cast('',{'narrator':12}),12)

    def test_correction(self):
        self.assertEqual(pronounce('An Elven guard saw Elvish elves.', {'Elven':'El-vin','Elven guard':'sentry','elf':'elf'}), 'An sentry saw Elvish elves.')
        self.assertEqual(pronounce('A. Aardvark.',{'a':'eh'}),'eh. Aardvark.')

    def test_boundaries(self):
        self.assertEqual(clean('Level: 12\nI have two objectives in mind.\nRewards\nGold'),'I have two objectives in mind.')
        self.assertEqual(clean('Visit the camp.\nIs it safe?'),'Visit the camp. Is it safe?')

    def test_segments(self):
        line = ('One short sentence. A longer sentence, with some commas. '*20).strip()
        parts = list(segments(line))
        self.assertEqual(' '.join(parts), line)
        self.assertTrue(all(0<len(p)<=290 for p in parts))
        self.assertLessEqual(len(parts[0]),145)

    def test_stability(self):
        stable = StableText()
        line = 'Please follow the path.'
        self.assertFalse(stable.offer(line,'A'))
        self.assertTrue(stable.offer(line,'A'))
        self.assertFalse(stable.offer(line,'A'))
        self.assertFalse(stable.offer(line,'B'))
        self.assertTrue(stable.offer(line,'B'))

    def test_cancel_during_synthesis(self):
        ready, release, played = Event(), Event(), Event()
        history = []
        class MockEngine:
            def make(self, text, sid, speed):
                ready.set()
                release.wait(2)
                return text
        def play(path,*args):
            history.append(path)
            played.set()
        p = Pipeline(MockEngine(),play,print)
        p.submit('First',1,1)
        self.assertTrue(ready.wait(2))
        p.stop()
        p.submit('Second',1,1)
        release.set()
        self.assertTrue(played.wait(2))
        self.assertEqual(history,['Second'])

    def test_cache_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine = Engine(Path(tmp))
            for i in range(3):
                (engine.cache / f'{i}.wav').write_bytes(b'0'*500)
            engine.trim(700)
            self.assertEqual(len(list(engine.cache.glob('*.wav'))),1)


if __name__=='__main__':
    unittest.main()
