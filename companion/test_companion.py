import os
import tempfile
import unittest
from pathlib import Path
from dialogue import clean, pronounce, segments
from ensemble import FEMALE, cast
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

    def test_misread_letters(self):
        self.assertEqual(clean("'l have heard it, and l'll go. | know."),"'I have heard it, and I'll go. I know.")
        self.assertEqual(clean("L'Arc and a tall wall fell. All is well."),"L'Arc and a tall wall fell. All is well.")

    def test_segments(self):
        line = ('One short sentence. A longer sentence, with some commas. '*20).strip()
        parts = list(segments(line))
        self.assertEqual(' '.join(parts), line)
        self.assertTrue(all(0<len(p)<=290 for p in parts))
        self.assertLessEqual(len(parts[0]),145)

    def test_cache_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine = Engine(Path(tmp))
            for i in range(3):
                (engine.cache / f'{i}.wav').write_bytes(b'0'*500)
            (engine.cache/'left.part').write_bytes(b'0')
            os.utime(engine.cache/'left.part',(1,1))
            engine.shelf.trim(700)
            self.assertFalse(list(engine.cache.glob('*.part')))
            self.assertEqual(len(list(engine.cache.glob('*.wav'))),1)


if __name__=='__main__':
    unittest.main()
