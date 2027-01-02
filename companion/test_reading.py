"""Faults in finding and reading quests that were found by breaking the app on purpose before 0.9.6."""
from pathlib import Path
import time
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

import quest_index as qi
import quest_panel as q
import stage
import test_watcher as tw
import vision as v

LIB = qi.Library(Path(__file__).resolve().parent/'check')       # The real one. Without it some tests are left out.
def bar(title, width=910, height=300):
    """The title bar of the real game: it ends in a silver edge."""
    im=Image.new('RGB',(width,height),'#05080f'); d=ImageDraw.Draw(im)
    h=round(.047*width)
    for y in range(h): d.line((0,y,width,y),fill=(20*(h-y)//h,17*(h-y)//h,154-130*y//h))
    d.rectangle((0,h,width,h+2),fill='#8b8b8c'); d.text((width//2,round(.6*h)),title.upper(),font=stage.face(round(.024*width)),fill='#c9c6b4',anchor='mm'); return stage.pixels(im)
PANEL=lambda w=910,top=0: q.Panel((0,0,1,1),(0,0,1,1),1,cap=(0,top,w,top+1))
def paragraphs(text,size=20,w=700,h=800):
    im=Image.new('RGB',(w,h),'#05080f'); d=ImageDraw.Draw(im); y=40
    for l in text: 
        if l: d.text((24,y),l,font=stage.face(size),fill='#c8c8c8')
        y+=round(size*1.7)
    return stage.pixels(im)
class Pure(unittest.TestCase):
    def test_titles_differ(self):
        a,b=(q.heading(bar(t),PANEL()) for t in ('Bear Hunt','Letters to the Miller'))
        self.assertTrue(q.alike(a,a)); self.assertFalse(q.alike(a,b))
    def test_title_found_a_pixel_lower(self):
        for w in range(600,1300,10):
            b=bar('Gathering at the Gate',w); self.assertTrue(q.alike(q.heading(b,PANEL(w)),q.heading(b,PANEL(w,1))),w)
    def test_paragraphs_do_not_shrink_the_page(self):
        a=q.prepare(paragraphs(['Well met, my friend, and welcome.','Will you lend a hand today?','','The gate must be closed before night.']))
        b=q.prepare(paragraphs(['Well met, my friend, and welcome.','Will you lend a hand today?','The gate must be closed before night.']))
        self.assertAlmostEqual(a.letters,b.letters,delta=2); self.assertAlmostEqual(a.scale,b.scale,delta=.1)
    def test_two_large_lines(self):
        self.assertLess(q.prepare(paragraphs(['The gate must be','closed tonight, friend'],64)).scale,1)
    def test_first_word_misread_after_scrolling(self):
        line=' '.join(f'{w}' for w in tw.LONG.split()); seen='w4ter. '+line.split('of the water. ')[1]
        self.assertEqual(qi.repaired(seen,line).split()[1:],line.split('of the water. ')[1].split())
    @unittest.skipUnless(LIB.ready, 'Needs the quest library')
    def test_first_words_misread_of_a_quest_with_twins(self):
        s="commands the respeet of many town guards in the Bree-land. Captain Kenton might teach you something about the nature of 1eadership, if you wete to speak with her. 'The Wcst-gate of Bree-town was her station when last I heard tell of"
        self.assertFalse(LIB.match(s).mixed)
    @unittest.skipUnless(LIB.ready, 'Needs the quest library')
    def test_tooltip_over_a_quest_with_twins(self):
        line=LIB.ask('SELECT line FROM lines WHERE id=39116')[0][0]; h=LIB.match(line+' Zebra Goggles Binds oh Acquire'); self.assertTrue(h.mixed or 'Goggles' not in h.text,h.text[-60:])
    @unittest.skipUnless(LIB.ready, 'Needs the quest library')
    def test_one_word_of_a_tooltip(self):
        line=LIB.ask('SELECT line FROM lines WHERE id=19403')[0][0]; self.assertNotIn('Purple',LIB.match(line+' Purple').text)
    def test_short_words_misread(self):
        self.assertTrue(v.echoes('I will teach you more when you are ready fo learn.','l will teach you more when you are ready to learn.'))
    @unittest.skipUnless(LIB.ready, 'Needs the quest library')
    def test_hyphens(self):
        out=v.mend([('well-known',10,0,90,20)],[('well-',10,0,40,20),('known',50,0,90,20)],1.,LIB.knows); self.assertEqual(out[0][0],'well-known')
    def test_quest_window_on_a_wide_screen(self):
        im=stage.scenery((5120,1440)); stage.quest(im,tw.LONG,at=(900,200),zoom=.79,size=17); self.assertTrue(q.locate(stage.pixels(im)))
class Live(tw.Base):
    def test_reopened_with_more_in_view(self):
        self.view.quest(tw.LONG,size=34,rows=5); self.expect(1); self.view.clear(); time.sleep(2); self.view.quest(tw.LONG,size=20); self.expect(2); self.assertEqual(self.said[1],tw.LONG)
    def test_a_bag_over_the_title_for_long(self):
        self.view.quest(tw.FIRST); self.expect(1)
        with patch.object(v.Heard,'KEEP',1.): self.view.quest(tw.FIRST,cover=(40,40,1000,330)); time.sleep(2); self.view.quest(tw.FIRST); time.sleep(.5); self.expect(1)
    def test_opened_again_at_another_place(self):
        self.view.quest(tw.FIRST,zoom=.9,at=(60,70)); self.expect(1); self.view.clear(); time.sleep(2); self.view.quest(tw.FIRST,at=(60,70)); self.expect(2)
    def test_title_first_then_the_window(self):
        self.view.quest(tw.FIRST); self.expect(1); self.view.clear(); time.sleep(2)
        im=stage.scenery(self.view.size); stage.quest(im,tw.FIRST); whole=stage.pixels(im); part=self.view.pixels.copy(); part[60:100]=whole[60:100]; self.view.pixels=part; time.sleep(.2); self.view.quest(tw.FIRST); self.expect(2)
    def test_noise_behind_does_not_read_without_a_rest(self):
        self.view.quest(tw.LONG); self.expect(1); base=self.view.pixels.copy(); R=np.random.default_rng(1); reads=self.view.reads; end=time.monotonic()+2
        while time.monotonic()<end:
            p=base.copy(); y,x=R.integers(600,760),R.integers(130,600); p[y:y+5,x:x+60]=190; self.view.pixels=p; time.sleep(.02)
        self.assertLess(self.view.reads-reads,15)
    @unittest.skipUnless(LIB.ready, 'Needs the quest library')
    def test_twin_tasks_of_a_board(self):
        H='Wanted: Shattered Hatchets from the %s Gondor region. Collect them to earn a reward suitable for a collector in %s Gondor.'
        self.watcher.library=LIB; self.view.quest(H%('Eastern','Eastern'),title='Hatchets of the East'); self.expect(1); self.view.clear(); time.sleep(.9); self.view.quest(H%('Western','Western'),title='Spears and Axes'); self.expect(2)


class Chat(unittest.TestCase):
    def test_chat_is_told_by_its_shape(self):
        for line in ("[Kinship] Bob: 'my street is", "ship] Bob: 'my street", "Anna whispers to you, 'call me'", "Anna tells you, 'hi'",
                     "You tell Bob, 'hi'", 'You whisper to Anna: hi', "Bob says, 'sell wood'", "To Bob: 'meet me'", 'see http://x.y'):
            self.assertTrue(q.unsafe(line), line)
        for line in ('I have heard whispers of a shadow in the east.', 'You have told me the password, so you can go on in.',
                     'NOTE: The files you need are in the vault.', 'No matter what anyone else tells you the trees do move.',
                     'As the verse says, the jewel of the moon was hidden.', 'Your equipment is in a poor state. Go to the smith.'):
            self.assertFalse(q.unsafe(line), line)

    def test_a_row_that_begins_with_a_level(self):
        from dialogue import clean
        self.assertEqual(clean('You will need to reach\nlevel 50 before you go.'), 'You will need to reach level 50 before you go.')
        self.assertEqual(clean('Level: 50\nLevel 12\nGo now.'), 'Go now.')


class Damage(unittest.TestCase):
    def test_a_damaged_library_is_fetched_again(self):
        import sqlite3
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/qi.NAME
            qi.build(path, [(n, [(f'Quest number {n} tells of a long road and a cold river, my friend.', 'Bob')], [], []) for n in range(2000)])
            data = bytearray(path.read_bytes())
            data[8192:] = bytes(len(data)-8192)         # As after a power cut.
            path.write_bytes(data)
            try:
                library = qi.Library(Path(folder))
            except sqlite3.Error:
                self.fail('A damaged library must not stop the app')
            for n in range(40):
                library.match(f'Quest number {n} tells of a long road and a cold river, my friend.')
            self.assertFalse(library.ready and library.complete)


class Presses(tw.Base):
    def test_a_press_during_a_failure_is_not_lost(self):
        self.view.quest(tw.FIRST)
        self.expect(1)
        import screen
        real, fails = self.watcher.look, [1]

        def look(window, kind):
            if kind and fails:
                fails.pop()
                raise OSError('The screen could not be read.')
            return real(window, kind)
        with patch.object(self.watcher, 'look', look), patch.object(screen, 'game', lambda: self.view.window):
            self.watcher.ask('read')
            self.expect(2)


if __name__ == '__main__':
    unittest.main()
