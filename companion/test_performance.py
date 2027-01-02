"""How a text is cut into passages, and what is felt in them. No sound is made here."""
import random
import re
import unittest

import feelings
from feelings import Feeling, Temper, arc, groups, temper
from performance import MODES, perform, speakable

TEXTS = [
    'Mr. Reed paid 2.5 coins. "Run!" Where now? So... we wait.',
    "'Well met, traveller!' he said, and laughed. 'The road is long... perhaps too long - for one.'",
    '“You again?” She frowns. “Then it must be important.” “It is.”',
    "'Tis late, and the dwarves' hall is cold: bring wood, oil and rope; then sleep",
    'RUN FOR YOUR LIVES! THE GATE IS DOWN!',
    'Éowyn rode out at dawn—alone. Dr. Hale (of Bree) had warned her. “Don’t go,” he’d said. “Please…”',
    'My brother went north nine days ago. He has not come home. I have asked at every farm between here and the river. Nobody '
    'remembers his face. Find him for me! Take the old road by the mill. Do not stop for anyone who calls your name.',
    'Yes. No. Yes! Hm. 1. 2. 3. Go.',
]
WORRIED = 'They are coming! Run, run for your life, the gate is down and we are trapped!'
CALM = 'The mill stands by the river. Its wheel turns all day, and the flour goes to the bakers in the village.'


def words(text):
    return re.findall(r'\w+', text.casefold())


class Passages(unittest.TestCase):
    def check(self, text):
        lines, _ = perform(text)
        self.assertEqual(words(' '.join(line.text for line in lines)), words(text))
        self.assertEqual(words(' '.join(speakable(line.text) for line in lines)), words(text))
        for line in lines:
            self.assertLessEqual(len(line.text), feelings.LONGEST)
            self.assertTrue(.72 <= line.tempo <= 1.35 and -7 <= line.level <= 3 and -1 <= line.energy <= 1, line)
            self.assertTrue(100 < line.rest < 1200 and 100 < line.pause < 1800, line)
        return lines

    def test_no_word_is_lost(self):
        for text in TEXTS:
            with self.subTest(text=text):
                self.assertEqual(' '.join(line.text for line in self.check(text)), text)
        luck = random.Random(7)
        bits = 'the river Mill I it gate lanterns 12 wait'.split()
        marks = (' ', ' ', ' ', ' ', ', ', '. ', '! ', '? ', '... ', '…', "' ", ' "', ' - ', '—', '; ', '.\n', ".' '", ' (')
        for _ in range(200):
            self.check(''.join(luck.choice(bits)+luck.choice(marks) for _ in range(luck.randint(1, 250))))

    def test_what_belongs_together_stays_together(self):
        lines = self.check(TEXTS[6])
        self.assertLess(len(lines[0].text), 130)        # Somebody waits for the first.
        for line in lines:
            self.assertGreater(len(line.text), 30)      # No lonely scrap,
            self.assertIn(line.text[-1], '.!')          # and no half sentence.
        self.assertEqual(len(perform('Hush! They are listening.')[0]), 1)
        *kinds, last = [kind for _, kind in groups('One is here. '*40)]
        self.assertEqual((set(kinds), last), ({'sentence'}, 'end'))

    def test_a_blank_line_ends_a_paragraph(self):
        for gap in ('\n\n', '\n \n\n'):
            self.assertEqual(groups(CALM+gap+CALM), [(CALM, 'paragraph'), (CALM, 'end')])
        self.assertNotIn('paragraph', [kind for _, kind in groups(CALM+'\n'+CALM)])        # Only a line that was full.
        (first, _), (other, *_) = perform(CALM+'\n\n'+CALM)[0], perform(CALM+' '+CALM)[0]
        self.assertGreater(first.pause, other.pause*1.5)

    def test_an_endless_sentence_is_cut_where_a_speaker_would_breathe(self):
        sentence = 'They say that '+'the river rose in the night and took the lower bridge with it, '*48+'and nobody was hurt.'
        self.assertGreater(len(sentence), 3000)
        lines = self.check(sentence)
        self.assertTrue(all(line.text.endswith(('it,', 'hurt.')) for line in lines), lines)
        self.check('word '*600)
        self.check('SHOUTING '*300)

    def test_odd_input(self):
        for text in ('', '   ', '\n\n', '...', '…', '—', "'", '\U0001f600\U0001f600', '\U0001f600 ...!?'):
            self.assertEqual(perform(text), ([], None), text)
            self.assertEqual(perform(text, before=Feeling(.5))[1], Feeling(.5))     # It does not change how somebody feels.
        self.assertEqual([line.text for line in perform('Come in \U0001f600 now')[0]], ['Come in \U0001f600 now'])
        self.assertEqual(len(perform('x'*3000)[0]), 1)      # Nowhere to cut, but nothing is lost.
        self.check('1')


class Speakable(unittest.TestCase):
    def test_spelling_of_marks_changes_nothing(self):
        curly, plain = '‘Don’t go…’', "'Don't go...'"
        self.assertEqual(speakable(curly), speakable(plain))
        self.assertEqual(speakable(plain), "Don't go...")
        self.assertEqual(speakable("'Tis late."), "'Tis late.")
        self.assertEqual(speakable('The road is clear'), 'The road is clear.')
        self.assertEqual(speakable('The road,'), 'The road,')
        self.assertEqual(speakable(''), '')
        a, b = (perform(t+' And then we left.')[0][0] for t in (curly, plain))
        self.assertEqual(a[1:], b[1:])

    def test_shouting_is_not_spelled_out(self):
        self.assertEqual(speakable('RUN FOR YOUR LIVES! THE GATE IS DOWN!'), 'Run for your lives! The gate is down!')
        said = speakable("He cried: I SAID NO, AND I'M SURE. Then he left.")
        self.assertEqual(said.casefold(), "he cried: i said no, and i'm sure. then he left.")
        self.assertNotRegex(said, '[A-Z]{2}')
        self.assertIn("and I'm sure", said)
        for kept in ('Bring it to Tom Reed.', 'Volume III, Chapter XII.', 'I am here. A bird sings.', 'Volume II. Book III.'):
            self.assertEqual(speakable(kept), kept)

    def test_stage_directions_are_not_read(self):
        self.assertEqual(speakable('*cough* The dust is *coughs* terrible.'), 'The dust is terrible.')
        self.assertEqual(speakable('*Sighs*'), 'Sighs.')        # There is nothing else to say.
        self.assertEqual(speakable('This is *very* important.'), 'This is very important.')

    def test_shorthand_is_spoken_in_full(self):
        self.assertEqual(speakable('In T.A. 3018 we found 3/10 boars & a fox.'), 'In the year 3018 we found 3 of 10 boars and a fox.')


class Feelings(unittest.TestCase):
    def test_what_is_heard_in_the_words(self):
        first = lambda text: perform(text)[0][0]
        calm, run, hush, grief = (first(t) for t in (CALM, WORRIED, 'Hush! Keep your voice down, they can hear us.',
                                                     'My son is dead. Alas, he will never come home again, and all hope is gone.'))
        self.assertGreater(run.energy, calm.energy+.4)
        self.assertGreater(calm.energy, grief.energy+.2)
        self.assertLess(hush.level, run.level-4)
        self.assertLess(hush.tempo, run.tempo)
        self.assertLess(run.pause, calm.pause)
        self.assertGreater(grief.pause, calm.pause)
        self.assertEqual(perform(CALM), perform(CALM))

    def test_a_feeling_carries_over_and_fades(self):
        felt = [f.tension for f in arc([WORRIED]+[CALM]*6, Temper())]
        self.assertGreater(felt[0], .35)
        self.assertGreater(felt[1], .1)         # Not over from one breath to the next.
        self.assertEqual(felt, sorted(felt, reverse=True))
        self.assertLess(felt[-1], .1)
        # The same from one page to the next.
        _, mood = perform(WORRIED)
        fresh, after = (perform(CALM, before=before)[0][0] for before in (None, mood))
        self.assertGreater(after.energy, fresh.energy+.1)
        for _ in range(8):
            _, mood = perform(CALM, before=mood)
        self.assertAlmostEqual(mood.energy, perform(CALM)[1].energy, delta=.03)

    def test_a_mood_does_not_jump(self):
        felt = arc([CALM, 'How dare you! You will pay for this, traitor!', CALM, 'My son is dead. Alas, all hope is lost.'], Temper())
        for a, b in zip(felt, felt[1:]):
            self.assertLessEqual(max(abs(x-y) for x, y in zip(a, b)), feelings.STEP+.01)

    def test_strength_zero_is_calm(self):
        lines = [line for text in (CALM, WORRIED, TEXTS[6]) for line in perform(text, strength=0)[0]]
        self.assertEqual(len({line[1:5] for line in lines}), 1)
        self.assertAlmostEqual(lines[0].energy, 0, delta=.05)
        for mode in MODES:
            self.assertEqual(perform(WORRIED, mode=mode, strength=0)[0][0][1:5], lines[0][1:5], mode)
        self.assertGreater(perform(WORRIED, strength=1)[0][0].energy, perform(WORRIED, strength=.4)[0][0].energy)

    def test_a_picked_mood_works(self):
        said = {mode: perform(CALM, mode=mode)[0][0] for mode in MODES}
        self.assertGreater(said['Urgent'].energy, said['Natural'].energy+.4)
        self.assertLess(said['Sorrowful'].energy, said['Natural'].energy-.3)
        self.assertLess(said['Hushed'].level, said['Natural'].level-3)
        self.assertEqual(perform(CALM, mode='Of a later version'), perform(CALM))
        # It is stronger than what was felt before, and than the words.
        angry = Feeling(.9, -.9, .9, 0)
        self.assertEqual(perform(CALM, mode='Sorrowful', before=angry), perform(CALM, mode='Sorrowful'))
        self.assertLess(perform(WORRIED, mode='Sorrowful')[0][0].energy, perform(CALM)[0][0].energy)

    def test_pace(self):
        slow, usual, quick = (perform(CALM, speed=speed)[0][0] for speed in (.8, 1., 1.25))
        self.assertTrue(slow.tempo < usual.tempo < quick.tempo)
        self.assertTrue(slow.pause > usual.pause > quick.pause)


class Tempers(unittest.TestCase):
    def test_everybody_keeps_a_temper_of_their_own(self):
        self.assertEqual(temper('Tom Reed', 'Human'), temper('  tom   REED ', 'Human'))
        self.assertEqual(len({temper(f'Visitor {n}', 'Human') for n in range(50)}), 50)
        self.assertEqual(temper('', 'Dwarf'), temper('', 'Elf'))        # Nobody in particular is the narrator.

    def test_peoples_differ_and_stay_within_reason(self):
        mean = lambda people, field: sum(getattr(temper(f'Visitor {n}', people), field) for n in range(60))/60
        self.assertGreater(mean('Hobbit', 'speed'), mean('Elf', 'speed')+.03)
        self.assertGreater(mean('Ent', 'rest'), mean('Dwarf', 'rest')+.15)
        self.assertGreater(mean('Hobbit', 'show'), mean('Ranger', 'show')+.2)
        for people in ('Any', 'Human', *feelings.PEOPLES):
            for register in ('Balanced', *feelings.REGISTERS):
                for name in ('Captain', 'Old wounded captain', 'Tom Reed', 'Little apprentice'):
                    t = temper(name, people, register)
                    self.assertTrue(.5 <= t.show <= 1.5 and .9 <= t.speed <= 1.1 and .8 <= t.rest <= 1.3, t)
                    self.assertTrue(all(abs(x) <= .5 for x in t.base), t)


if __name__ == '__main__':
    unittest.main()
