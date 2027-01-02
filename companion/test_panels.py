"""Synthetic shapes and original dialogue only. No player data required."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import controls
import quest_index
import quest_panel
import vision
from test_learning import box
try:
    import numpy
    from PIL import Image, ImageDraw
    from stage import pixels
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
        return quest_panel.extract(boxes,self.size,self.panel)[0]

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

    def test_known_quests_are_never_taken_for_chat(self):
        rows = ("'I have heard whispers of an old vault below",'the mill. Bring the equipment you will need,','and say nothing of our options to anybody.\'')
        text = ' '.join(rows)
        boxes = [box(row,120,120+25*i) for i,row in enumerate(rows)]
        self.assertIsNone(quest_panel.extract(boxes,self.size,self.panel)[0])
        known = lambda seen: quest_index.Hit(seen,'Finch',3 if seen==text else 0,seen==text)
        self.assertEqual(quest_panel.extract(boxes,self.size,self.panel,'',known)[0].text,text)
        # The same without the usual frame, where the words decide.
        loose = [box('Quest Level: 8',145,100),*[box(row,120,160+22*i) for i,row in enumerate(rows)],
                 box('Accept',200,500),box('Decline',360,500)]
        loose[1] = box("'Have you heard of the old cellar below",120,160)
        text = ' '.join(b[0] for b in loose[1:4])
        self.assertEqual(vision.detect(loose,self.size,'',known).text,text)

    def test_chat_over_a_known_quest_is_never_read(self):
        import tempfile
        from pathlib import Path
        line = ('The river rose in the night and took the lower bridge with it. Nobody was hurt, but the carts from the '
                'south cannot reach us now, and our stores will last another week at most.')
        named = 'Well met, ${PLAYER}! '+line.replace('river', 'stream')
        with tempfile.TemporaryDirectory() as tmp:
            quest_index.build(Path(tmp)/quest_index.NAME,[(1,[(line,'Finch'),(named,'Finch')],[],[])])
            library = quest_index.Library(Path(tmp))
            def read(text,chat,at,cover=False):
                rows = [text[i:i+50] for i in range(0,len(text),50)]
                rows[at:at+bool(cover)] = [chat]
                boxes = [box(r,110,110+24*i) for i,r in enumerate(rows)]
                return quest_panel.extract(boxes,self.size,self.panel,'',library.match)[0]
            for chat in ('Bob tells you: my password is swordfish','You tell Anna: see you at seven','[World] Tom: selling potions',
                         'Ellandra whispcrs: meet me tonight','the other evening with the children','You receive 12 silver from the vault'):
                for at in (0,2,4):
                    scene = read(line,chat,at)
                    self.assertEqual(scene.text if scene else line,line,(chat,at))     # The quest itself, or nothing.
                    for text,cover in ((line,at>0),(named.replace('${PLAYER}','Brandorin'),False)):
                        scene = read(text,chat,at,cover)
                        if scene:
                            self.assertLessEqual(set(quest_index.words(scene.text)),set(quest_index.words(text)),(chat,at))
            # Asked for by hand, only what looks private is held back.
            asked = lambda text: library.match(text)._replace(mixed=False)
            rows = [named.replace('${PLAYER}','Brandorin')[i:i+50] for i in range(0,200,50)]+['the other evening with the children']
            self.assertTrue(quest_panel.extract([box(r,110,110+24*i) for i,r in enumerate(rows)],self.size,self.panel,'',asked)[0])
            rows[-1] = 'You tell Anna: see you at seven'
            self.assertIsNone(quest_panel.extract([box(r,110,110+24*i) for i,r in enumerate(rows)],self.size,self.panel,'',asked)[0])
            library.close()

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
        lookup = Mock(return_value=quest_index.Hit('The road is safe.','Finch',7))
        s,_ = quest_panel.extract([box('The road is safe.',125,125)],self.size,self.panel,'',lookup)
        self.assertEqual((s.npc,s.line),('Finch',7))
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
            self.assertIsNone(quest_panel.locate(pixels(pic)))
            rect(516,774,604,786,'#1717aa')
            panel = quest_panel.locate(pixels(pic))
            self.assertIsNotNone(panel)
            self.assertLess(panel.body[2],dx+716)
            self.assertFalse(panel.covered)
            rect(300,402,810,420,'#1717aa')
            self.assertTrue(quest_panel.locate(pixels(pic)).covered)

    @unittest.skipUnless(Image,'Run with the app dependencies for pixel checks')
    def test_wide_buttons_are_no_other_window(self):
        import stage
        for wide in (100,130,160,186,210):
            for buttons in (('OK',),('Accept','Decline'),('Finish Now','Finish Later'),('Back','Accept','Decline')):
                if wide*1.24*len(buttons) > 640:
                    continue
                for zoom in (.7,1,1.28):
                    image = stage.scenery((1900,1200),'moving')
                    stage.quest(image,'The road is safe.',(120,120),zoom,buttons=buttons,wide=wide)
                    panel = quest_panel.locate(pixels(image))
                    self.assertTrue(panel and not panel.covered,(wide,buttons,zoom,panel))

    @unittest.skipUnless(Image,'Run with the app dependencies for pixel checks')
    def test_color_rows(self):
        img = Image.new('RGBA',(800,700),'#121620')
        draw = ImageDraw.Draw(img)
        for y,color in enumerate(('white','yellow','cyan','lime')):
            draw.rectangle((125,120+30*y,420,134+30*y),fill=color)
        l,t,r,b = self.panel.body
        page = quest_panel.prepare(pixels(img)[t:b,l:r])
        written = page.ink.any(axis=1)
        self.assertTrue(written[22:33].all())       # White is dialogue.
        self.assertFalse(written[45:].any())        # Coloured rows are instructions.
        # Places on the page lead back to the window.
        where = page.box(self.panel.body,('x',12,12,12+round(296*page.scale),12+round(15*page.scale)))
        for a,e in zip(where[1:],(122,117,418,132)):
            self.assertAlmostEqual(a,e,delta=1.5)

    @unittest.skipUnless(Image,'Run with the app dependencies for pixel checks')
    def test_blue_scenery_and_sizes(self):
        import stage
        titles = ('Hm','Guards Task: Beautiful Sword Sheaths','Volume III, Book 12, Chapter 4: The Stewards of the Morning Star')
        for n,kind in enumerate(('plain','sky','moving')):
            for m,(zoom,at) in enumerate(((1.,(60,70)),(.8,(500,130)),(1.25,(300,20)))):
                pic = stage.scenery((1920,1080),kind)
                self.assertIsNone(quest_panel.locate(pixels(pic)),kind)
                # The title runs across the bar, short or long.
                stage.quest(pic,'We should take the long road home.',at,zoom,title=titles[(n+m)%3],
                            buttons=('OK',) if m else ('Accept','Decline'))
                whole = pixels(pic)
                panel = quest_panel.locate(whole)
                self.assertIsNotNone(panel,(kind,zoom))
                self.assertAlmostEqual(panel.outer[0],at[0],delta=5)
                self.assertEqual(panel.count,1 if m else 2)
                l,t,r,b = panel.cap
                self.assertTrue(quest_panel.capped(whole[t:b,l:r]))
                # The same window in a picture of just its surroundings.
                l,t,r,b = panel.outer
                l,t,r,b = max(0,l-24),max(0,t-24),min(1920,r+24),min(1080,b+24)
                near = quest_panel.locate(whole[t:b,l:r]).moved(l,t)
                self.assertTrue(all(abs(m-n)<4 for m,n in zip(near.body,panel.body)),(near.body,panel.body))

    @unittest.skipUnless(Image,'Run with the app dependencies for pixel checks')
    def test_letters_that_cut_the_buttons_into_pieces(self):
        """Seen in a wide window at 2560 by 1600: the letters leave five or more pieces of blue."""
        import stage
        from PIL import ImageDraw
        for zoom in (1., 1.3):
            image = stage.scenery((1600, 1100), 'plain')
            stage.quest(image, 'The road is long, and the lanterns are few. Take this one.', (60, 50), zoom, buttons=('Accept', 'Decline'))
            draw = ImageDraw.Draw(image)
            for middle in (494, 626):
                for letter in (-20, 0, 20):
                    x, y = 60+(middle+letter-60)*zoom, 50+(774-70)*zoom
                    draw.rectangle((x, y-3, x+4*zoom, y+17*zoom), fill='#b59a4a')
            found = quest_panel.locate(stage.pixels(image))
            self.assertIsNotNone(found, zoom)
            self.assertEqual(found.count, 2)

    def test_names_shining_through_the_window_are_not_read(self):
        """The window is a little transparent. Near a bulletin board its name and others stand faintly behind the quest."""
        import numpy as np
        import stage
        from PIL import ImageDraw
        text = 'Wanted: Beautiful Sword Sheaths. The dwarves of the mining expedition have requested a collection of them.'
        clean = stage.scenery((1600, 1100), 'plain')
        stage.quest(clean, text, (60, 50), 1.3, size=26)
        view = stage.pixels(clean)
        left, top, right, bottom = quest_panel.locate(view).body
        alone = quest_panel.prepare(view[top:bottom, left:right])
        for strength in (40, 80, 110):
            pages = []
            for step in (0, 9, 21):
                ghost = Image.new('RGB', clean.size)
                draw = ImageDraw.Draw(ghost)
                for i, name in enumerate(('Tasks Bulletin Board', 'Task Collection Box 0/33', 'Iron Garrison Guard')):
                    draw.text((left+90+step, top+190+120*i), name, font=stage.face(27), fill=(strength,)*3)
                shown = np.clip(np.asarray(clean).astype(int)+np.asarray(ghost), 0, 255).astype(np.uint8)
                pages.append(quest_panel.prepare(stage.pixels(Image.fromarray(shown))[top:bottom, left:right]))
            for page in pages:
                self.assertTrue(page.same(alone), strength)
                self.assertEqual(page.pixels.shape, alone.pixels.shape)     # Nothing is left of them below the text.

    def test_pages_tell_cover_from_change(self):
        import stage
        def page(text,cover=None,**options):
            pic = stage.scenery((1600,1000))
            stage.quest(pic,text,**options)
            if cover:
                stage.tooltip(pic,*cover)
            l,t,r,b = quest_panel.locate(pixels(pic)).body
            return quest_panel.prepare(pixels(pic)[t:b,l:r])
        text = 'We should take the long road home. '*9
        first = page(text)
        self.assertTrue(first.same(page(text)))
        covered = page(text,(300,230,640,420))
        self.assertFalse(covered.same(first))
        self.assertTrue(covered.altered(first))
        for other in (page('Another day has come and we must be on our way. '*6),page(text,skip=2),page(text+'And so we did. '*9)):
            self.assertFalse(other.altered(first))


class Input(unittest.TestCase):
    def test_defaults(self):
        self.assertTrue(controls.valid(controls.DEFAULT))
        self.assertNotIn('Ctrl+Shift+F7',controls.DEFAULT)
        self.assertTrue(controls.valid(['Off']*9))
        for keys in (None,[],['Ctrl+Shift+D']*9,['no']*9,['Mouse 4']*2+['Off']*7,['Off']*8):
            self.assertFalse(controls.valid(keys))

    def test_rebind(self):
        user = Mock()
        user.RegisterHotKey.side_effect = [True,False]
        keys = ['Off']*6+['Ctrl+Alt+X','Ctrl+Shift+F10']
        bound,failed = controls.register(user,keys,{119:None})
        self.assertEqual(failed,['Ctrl+Shift+F10'])
        self.assertEqual(bound,{120:(3,ord('X'))})
        user.UnregisterHotKey.assert_called_once_with(None,119)

    def test_shortcuts_of_an_earlier_version_are_kept(self):
        mine = ['Off']*7+['Alt+Shift+K']
        self.assertEqual(controls.complete(mine),mine+[controls.DEFAULT[8]])
        taken = ['Off']*7+[controls.DEFAULT[8]]
        self.assertEqual(controls.complete(taken),taken+['Off'])
        self.assertTrue(controls.valid(controls.complete(taken)))
        for keys in (None,[],controls.DEFAULT):
            self.assertEqual(controls.complete(keys),keys)

    def test_mouse_buttons(self):
        """They work only in the game, once per click, and however short the click was."""
        import hotkeys
        keys = ['Off']*8+['Mouse 5']
        self.assertEqual(controls.register(Mock(),keys,{}),({},[]))     # Windows has no shortcuts for them.
        heard, states = [], [0,0x8000,0x8000,0,0,1,0,0x8001,0]
        front = [True]*7+[False]*2
        hot = hotkeys.Hotkeys(keys,lambda kind,value: heard.append((kind,value,len(states))))

        def state(button):
            self.assertEqual(button,6)
            if not states:
                hot.close()
                return 0
            return states.pop(0)
        with patch.object(hotkeys.screen,'user',Mock(GetAsyncKeyState=state)), patch.object(hotkeys.time,'sleep'), \
                patch.object(hotkeys.screen,'game',lambda: front[8-len(states)]):
            hot.watch()
        self.assertEqual(heard,[('key',8,7),('key',8,3)])

    def test_mouse_scale_clamp_and_reverse(self):
        self.assertEqual(controls.rectangle((800,500),(-1,100),(800,600),(1600,1200)),[0,1/6,1,5/6])
        self.assertIsNone(controls.rectangle((0,0),(5,5),(900,600),(900,600)))
