import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import names
from dialogue import clean, pronounce, segments, speaker_name
from ensemble import FEMALE, cast
from voice import Engine


class TestCompanion(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(cast('  Maître ', {}),cast('MAÎTRE', {}))
        self.assertEqual(cast('Maître', {'assignments':{'maître':0}}),0)
        self.assertIn(cast('Guard', {'group':'British','style':'Female'}),FEMALE)
        self.assertEqual(cast('',{'narrator':12}),12)

    def test_names(self):
        self.assertEqual(speaker_name(" Glóin: "), "Glóin")
        self.assertEqual(speaker_name("  Bill   Ferny  "), "Bill Ferny")
        for value in ('Accept','Decline','Rewards','What?','Level 12','A\nB','...',''):
            self.assertEqual(speaker_name(value),'')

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
            self.assertEqual(engine.cache, Path(tmp)/'speech')
            for i in range(3):
                (engine.cache / f'{i}.wav').write_bytes(b'0'*500)
            (engine.cache/'left.part').write_bytes(b'0')
            os.utime(engine.cache/'left.part',(1,1))
            engine.shelf.trim(700)
            self.assertFalse(list(engine.cache.glob('*.part')))
            self.assertEqual(len(list(engine.cache.glob('*.wav'))),1)


class NamesOfMiddleEarth(unittest.TestCase):
    def setUp(self):
        names.book.cache_clear()
        self.addCleanup(names.book.cache_clear)

    def test_they_are_spoken_as_they_sound(self):
        book = {'mirdain': 'meerdine', 'celu': 'kelloo', "d'ar": 'dar'}
        with patch.object(names, 'book', lambda: book):
            for written, said in (('Go to Mirdain.', 'Go to Meerdine.'), ('the mirdain road', 'the meerdine road'),
                                  ("Mirdain's gate", "Meerdine's gate"), ('Mirdain’s gate', "Meerdine's gate"), ('MIRDAIN!', 'Meerdine!'),
                                  ('D’ar and D\'ar', 'Dar and Dar'), ('Mirdainish celux', 'Mirdainish celux'), ('', '')):
                self.assertEqual(names.spoken(written), said)

    def test_the_list_is_well_formed(self):
        lines = Path(names.__file__).with_name('names.txt').read_text('utf-8').splitlines()
        rows = [line.split('\t') for line in lines]
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(len(row), 2, row)
            written, said = row
            self.assertTrue(said.strip() == said != '', row)
            self.assertTrue(names.WORD.fullmatch(written) and written == written.casefold().replace('’', "'"), row)     # Or it is never found.
            self.assertNotEqual(written, said)
        self.assertEqual(len({written for written, _ in rows}), len(rows))
        self.assertEqual(len(names.book()), len(rows))

    def test_speech_works_without_the_list(self):
        with patch.object(Path, 'read_text', side_effect=FileNotFoundError):
            self.assertEqual(names.spoken('Go to Mirdain’s gate.'), 'Go to Mirdain’s gate.')


if __name__=='__main__':
    unittest.main()
