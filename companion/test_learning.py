import tempfile
import unittest
from pathlib import Path
import dataclasses
import quest_index
from vision import detect, Memory, Stable


def box(t,x,y):
    return t,x,y,x+len(t)*8,y+15


def panel(x=215,y=170):
    return [box('Quest Level: 8',x+30,y-56),box('NPC: Mirabel',x,y-30),
            box('We should take the long road home.',x,y),
            box('Keep the lantern lit!',x,y+22),
            box('Next Objective',x+365,y),box('Talk to the gate guard',x+365,y+22),
            box('Rewards',x+365,y+65),box('Accept',x+150,y+360),box('Decline',x+300,y+360),
            box('This is a repeatable quest',x,y+76)]


class Tests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file = Path(d.name)/'learning.json'
        self.mem = Memory(self.file)
        self.size = (1600,900)
        self.scene = detect(panel(),self.size)

    def test_move(self):
        for x,y in [(10,120),(810,165),(415,380)]:
            s = detect(panel(x,y),self.size)
            self.assertEqual(s.text,'We should take the long road home. Keep the lantern lit!')
            self.assertEqual(s.npc,'Mirabel')
            self.assertTrue(self.mem.decide(s))

    def test_misread_name_label(self):
        boxes = [(t.replace('NPC:','NPC.'),*b) for t,*b in panel()]
        scene = detect(boxes,self.size)
        self.assertEqual(scene.npc,'Mirabel')

    def test_chat_login(self):
        for word in ['Password','Email address','Private message','tells you','hello@invalid']:
            self.assertIsNone(detect(panel()+[box(word,2,3)],self.size))

    def test_negative(self):
        for ui in ['Backpack','Item Level 400','Settings','Key Mapping','Quest Log',
                   'Inventory','Armour Value','+10','Durability','Auction House','LOTRO Store']:
            scene = detect([box(ui,320,95),box('We should take the long road.',320,164),
                            box('Accept',320,348),box('Decline',500,348)],self.size)
            self.assertTrue(scene.layout['veto'],ui)
            self.mem.add(scene,'quest')
            self.assertFalse(self.mem.decide(scene))
        self.assertFalse(self.mem.items)

    def test_adjacent_inventory(self):
        s = detect(panel()+[box('Item level 200',1000,181),box('Tiny sword',1000,218)],self.size)
        self.assertEqual(s.text,self.scene.text)

    def test_unknown(self):
        s = detect(panel()[2:4],self.size)
        self.assertFalse(self.mem.decide(s))
        self.mem.add(s,'quest')
        self.assertFalse(self.mem.decide(s))

    def test_training(self):
        s = detect(panel()[1:4],self.size)
        self.assertFalse(self.mem.decide(s))
        self.mem.add(s,'quest')
        self.assertTrue(Memory(self.file).decide(s))
        self.mem.add(s,'ignore')
        self.assertFalse(Memory(self.file).decide(s))

    def test_reference_teaches(self):
        s = detect(panel()[:1]+panel()[2:4],self.size)
        self.assertFalse(self.mem.decide(s))
        for x in [202,222,235]:
            sample = detect(panel(x)[:1]+panel(x)[2:4],self.size)
            self.mem.add(dataclasses.replace(sample,category='quest',source='reference'))
        self.assertTrue(self.mem.decide(s))
        self.assertFalse(self.mem.decide(detect(panel(600)[:1]+panel(600)[2:4],self.size)))

    def test_privacy_and_dedup(self):
        for _ in range(5):
            self.mem.add(self.scene)
        self.assertEqual(len(self.mem.items),1)
        data = self.file.read_text()
        for s in ['Mirabel','lantern','should','Level','Rewards','Accept']:
            self.assertNotIn(s,data)

    def test_stability(self):
        tracker = Stable()
        self.assertFalse(tracker.update(self.scene)[0])
        self.assertEqual(tracker.update(self.scene),(True,True))
        tracker.spoken = self.scene
        self.assertFalse(tracker.update(self.scene)[1])
        for _ in range(2):
            tracker.update(None)
        self.assertTrue(tracker.update(self.scene)[1])

    def test_lookup(self):
        line = 'Come with us and make haste to the river before the sun goes down behind the western hills.'
        quest_index.index(self.file,[(line,'Fastfoot')])
        self.assertEqual(quest_index.match(self.file,line.replace('haste','hastc')),(line,'Fastfoot'))
        part = line[:line.index('behind')].strip()
        self.assertEqual(quest_index.match(self.file,part),(part,'Fastfoot'))

    def test_no_ambiguous_match(self):
        line = 'Come with us and make haste to the river before the sun goes down behind the hills.'
        quest_index.index(self.file,[(line,'Fastfoot'),(line,'Hare')])
        self.assertEqual(quest_index.match(self.file,line),(line,''))

    def test_placeholders(self):
        raw = 'Good morning {PLAYER} and welcome back to our little village by the old stone bridge!'
        quest_index.index(self.file,[(raw,'Hare')])
        line = raw.replace('{PLAYER}','Traveler')
        self.assertEqual(quest_index.match(self.file,line),(line,'Hare'))

    def test_download_integrity(self):
        self.file.write_bytes(b'wrong')
        with self.assertRaises(ValueError):
            quest_index.install(self.file,lambda *_:None,[self.file])
        self.assertEqual(self.file.read_bytes(),b'wrong')
