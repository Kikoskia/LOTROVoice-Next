"""Synthetic shapes and original dialogue only. No player data required."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import controls
import quest_panel
import vision
from test_learning import box
try:
    import numpy
    from PIL import Image, ImageDraw
except ImportError:
    Image = None


class Panels(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.memory = vision.Memory(Path(folder.name)/'layouts.json')
        self.panel = quest_panel.Panel((100,100,620,525),(520,540,595,562),1)
        self.size = 1400,850

    def extract(self,*rows):
        boxes = [box(row,20,20+25*i) for i,row in enumerate(rows)]
        return quest_panel.extract(boxes,self.size,self.panel,(1040,850))[0]

    def test_small_reminder(self):
        for line in ['Come!', 'Hurry home.', 'Look to the hills!']:
            s = self.extract(line)
            self.assertTrue(self.memory.decide(s))
            self.assertEqual(s.text,line)
            self.assertTrue(self.memory.add(s))
            self.assertNotIn(line,self.memory.path.read_text())

    def test_control_fallback(self):
        lines = [box('Crafting: A Letter',400,80),box("'Bring me paper for a",150,160),
                 box("reward for your kindness!'",150,180),box('OK',490,510)]
        s = vision.detect(lines,self.size)
        self.assertTrue(self.memory.decide(s))
        self.assertIn('reward for your kindness',s.text)
        self.assertNotIn('Crafting',s.text)
        self.assertFalse(self.memory.decide(vision.detect(lines[1:],self.size)))
        self.assertIsNone(vision.detect(lines+[box('Contact Support',340,250)],self.size))

    def test_completion_and_continue(self):
        for button in ['Finish','Complete Quest','Continue','Bestow']:
            s = vision.detect([box('Quest Level: 12',290,130),
                               box('Please lead the way.',220,190),box(button,450,390)],self.size)
            self.assertTrue(self.memory.decide(s))
            self.assertEqual(s.text,'Please lead the way.')

    def test_board_and_wrapped_text(self):
        s = self.extract('Wanted: Lanterns','Take your equipment to the hill-',
                         'top shelter.','This is a repeatable quest','Ignore this line.')
        self.assertEqual(s.text,'Wanted: Lanterns Take your equipment to the hill-top shelter.')

    def test_no_unsafe_corrections(self):
        for bad in ('Account name','Inventory','Equipment','Key Mapping','Report a Bug',
                    'User: Have you heard?', '[World] Someone', 'whispers', 'private message'):
            self.assertIsNone(self.extract('Good evening to you.',bad),bad)

    def test_new_layout_confirm(self):
        q = [box("'We should meet in the",200,100),box("shelter before dawn.'",200,124)]
        scene = vision.detect(q,self.size)
        self.assertFalse(self.memory.decide(scene))
        self.assertTrue(self.memory.add(scene,'quest'))
        self.assertTrue(vision.Memory(self.memory.path).decide(scene))
        self.memory.add(scene,'ignore')
        self.assertFalse(self.memory.decide(scene))
        self.assertIsNone(vision.detect(q+[box('Email address',5,5)],self.size))

    def test_index_without_objectives(self):
        lookup = Mock(return_value=('The road is safe.','Finch'))
        s,_ = quest_panel.extract([box('The road is safe.',25,25)],self.size,
                                   self.panel,(1040,850),True,'',lookup)
        self.assertEqual(s.npc,'Finch')
        lookup.assert_called_once()

    @unittest.skipUnless(Image,'Run with the app dependencies for pixel checks')
    def test_frame_relocation_and_overlay(self):
        for dx in (0,121):
            pic = Image.new('RGBA',(1380,940),'#605540')
            draw = ImageDraw.Draw(pic)
            def rect(x,y,r,b,color):
                draw.rectangle((dx+x,y,dx+r,b),fill=color)
            rect(60,80,1060,805,'#aaaaaa')
            rect(63,83,1057,802,'#091525')
            rect(180,70,910,82,'#171795')
            rect(76,124,1040,126,'#343434')
            for x in (716,728):
                rect(x,126,x+1,762,'#343434')
            self.assertIsNone(quest_panel.locate(pic))
            rect(516,774,604,786,'#1717aa')
            panel = quest_panel.locate(pic)
            self.assertIsNotNone(panel)
            self.assertLess(panel.body[2],dx+716)
            self.assertFalse(panel.covered)
            rect(300,402,810,420,'#1717aa')
            self.assertTrue(quest_panel.locate(pic).covered)

    @unittest.skipUnless(Image,'Run with the app dependencies for pixel checks')
    def test_color_rows(self):
        img = Image.new('RGBA',(800,700),'#121620')
        draw = ImageDraw.Draw(img)
        for y,color in enumerate(('white','yellow','cyan','lime')):
            draw.rectangle((125,120+30*y,420,134+30*y),fill=color)
        page = quest_panel.prepare(img,self.panel)
        self.assertLess(page.getpixel((100,48))[0],40)
        for y in (108,168,228):
            self.assertEqual(page.getpixel((100,y))[0],255)


class Input(unittest.TestCase):
    def test_defaults(self):
        self.assertTrue(controls.valid(controls.DEFAULT))
        self.assertNotIn('Ctrl+Shift+F7',controls.DEFAULT)
        self.assertTrue(controls.valid(['Off']*8))
        for keys in (None,[],['Ctrl+Shift+D']*8,['no']*8):
            self.assertFalse(controls.valid(keys))

    def test_rebind(self):
        user = Mock()
        user.RegisterHotKey.side_effect = [True,False]
        keys = ['Off']*6+['Ctrl+Alt+X','Ctrl+Shift+F10']
        bound,failed = controls.register(user,keys,{119:None})
        self.assertEqual(failed,['Ctrl+Shift+F10'])
        self.assertEqual(bound,{120:(3,ord('X'))})
        user.UnregisterHotKey.assert_called_once_with(None,119)

    def test_mouse_scale_clamp_and_reverse(self):
        self.assertEqual(controls.rectangle((800,500),(-1,100),(800,600),(1600,1200)),[0,1/6,1,5/6])
        self.assertIsNone(controls.rectangle((0,0),(5,5),(900,600),(900,600)))
