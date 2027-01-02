import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import dataclasses
from ensemble import GROUPS
from peoples import FOLK, LAND, LANDS, people
import quest_index
from vision import Heard, Memory, detect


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

    def test_nothing_is_said_twice(self):
        heard = Heard()
        text = self.scene.text
        self.assertIsNone(heard.find(text,0))
        self.assertEqual(heard.fresh(text,'Mirabel',0),text)
        for now in range(10,200,20):        # Seen now and then, it stays known.
            self.assertTrue(heard.find(text.replace('lantern','lantem'),now))
        self.assertTrue(heard.find('Keep the lantern lit and',200) is None)
        self.assertTrue(heard.find(text[:33],200))      # Part of it, after scrolling back.
        self.assertIsNone(heard.find(text,200+heard.KEEP))

    def test_lookup(self):
        line = 'Come with us and make haste to the river before the sun goes down behind the western hills.'
        library = self.library([(1,[(line,'Fastfoot')],[],[])])
        self.assertEqual(library.match(line.replace('haste','hastc'))[:4],(line,'Fastfoot',1,True))
        self.assertEqual(library.match(line.replace(' the river',' the River,')).npc,'Fastfoot')
        part = line[:line.index('behind')].strip()
        self.assertEqual(library.match(part)[:3],(part,'Fastfoot',1))

    def test_accents_are_restored(self):
        line = "Many Ghâsh-hai Orcs prowl the halls of Ânghumu-ru. These fire-loving enemy forces should be defeated."
        library = self.library([(1,[(line,'')],[],[])],[(' '.join(quest_index.words('Éowyn')),'Female')])
        self.assertEqual(library.match('Many Ghash-hai Orcs prowl the halls of Anghumu-ru. These fire-loving enemy forces should be defeated')[:3],
                         (line,'',1))
        self.assertEqual(library.gender('Eowyn'),'Female')

    def test_no_ambiguous_match(self):
        line = 'Come with us and make haste to the river before the sun goes down behind the hills.'
        library = self.library([(1,[(line,'Fastfoot'),(line,'Hare')],[],[])])
        self.assertEqual(library.match(line)[:2],(line,''))
        self.assertEqual(library.match(line.replace('haste','hastc')).npc,'')

    def test_placeholders(self):
        raw = 'Good morning, ${PLAYER}, and welcome back to our little village by the old stone bridge!'
        more = 'You have done well, ${PLAYER}, and the whole village will remember what happened here today.'
        last = 'Farewell, ${PLAYER}! Come again when the apples are ripe.'
        library = self.library([(1,[(raw,'Hare'),(more,'Hare'),(last,'Hare')],[],[])])
        for line in (raw,more):
            line = line.replace('${PLAYER}','Brandorin')
            self.assertEqual(library.match(line)[:2],(line,'Hare'))
        self.assertEqual(library.fill(last),last.replace('${PLAYER}','Brandorin'))      # Two readings agree on the name.

    def test_where_people_are_met(self):
        say = 'This is the opening of a quest about {} and it is long enough.'.format
        library = self.library([
            (1,[(say('a mill'),'Ada'),(say('its wheel'),'Ada')],[],[],20,{7}),
            (2,[(say('a bridge'),'Ada'),(say('a boat'),'Bram')],[],[],22,{7,8}),
            (3,[(say('a tower'),'Cora')],[],[],21,{9}),
            (4,[(say('a cave'),'')],[],[],60,{7})])
        self.assertEqual(library.haunts('Ada'),{7:2,8:1})
        self.assertEqual(library.haunts('Nobody'),{})
        with patch.object(library,'ask',wraps=library.ask) as ask:
            library.look_up(['Ada','Bram','Cora','Dora',*(f'Visitor {n}' for n in range(400))])
            self.assertEqual(ask.call_count,1)          # However many they are.
            for name,places in (('Bram',{7:1,8:1}),('Cora',{9:1}),('Dora',{}),('Ada',{7:2,8:1})):
                self.assertEqual(library.haunts(name),places)
            self.assertEqual(ask.call_count,1)
            library.look_up([f'Another {n}' for n in range(1200)])
            self.assertLess(ask.call_count,6)           # There is a limit to one question.

    def test_peoples(self):
        shire,bree,rivendell,thorin,rohan = 268437678,268437653,268437713,268437722,268447051
        for name,places,folk in (
                ('Rosie Cotton',{bree:5},'Hobbit'),('Rollo Boffin',{},'Hobbit'),('Mirabel Reed',{shire:3},'Hobbit'),
                ('Calenglad',{bree:4},'Ranger'),('Saeradan',{bree:2,1:9},'Ranger'),('Tom Reed',{bree:2},'Human'),
                ('Lindir',{rivendell:2},'Elf'),('Gathrin Ironfoot',{thorin:3,rivendell:1},'Dwarf'),('Gathrin',{thorin:1,rivendell:3},'Elf'),
                ('Léodra',{rohan:1},'Rider'),('Calenglad',{123:4},'Any'),('Tom Reed',{},'Any'),('',{},'Any')):
            self.assertEqual(people(name,places),folk,(name,places))
        self.assertEqual(people('Cálenglad',{bree:1}),'Ranger')
        for pair in FOLK.values():
            self.assertTrue(set(pair)<=set(GROUPS))
        self.assertEqual(set(FOLK),set(LANDS))
        self.assertEqual(sum(map(len,LANDS.values())),len(LAND))        # No map belongs to two lands.

    def test_an_older_library_serves_until_the_new_one_is_there(self):
        import sqlite3
        folder = self.file.parent
        line = 'This is the opening of a quest about a mill and it is long enough.'
        quest_index.build(folder/quest_index.OLDER,[(1,[(line,'A')],[],[])])
        db = sqlite3.connect(folder/quest_index.OLDER); db.execute('PRAGMA user_version=2'); db.close()
        library = quest_index.Library(folder)
        self.addCleanup(library.close)
        self.assertTrue(library.ready and not library.complete)
        self.assertEqual(library.match(line).npc,'A')
        self.assertEqual(library.haunts('A'),{})        # It does not say where.
        def install(where,*_):
            quest_index.build(where/quest_index.NAME,[(1,[(line,'B')],[],[],5,{1})])
        with patch.object(quest_index,'install',install):
            library.install()
        self.assertTrue(library.complete)
        self.assertEqual(library.match(line).npc,'B')
        self.assertEqual(library.haunts('B'),{1:1})
        self.assertFalse((folder/quest_index.OLDER).exists())

    def test_download_integrity(self):
        self.file.write_bytes(b'wrong')
        with self.assertRaises(ValueError):
            quest_index.install(self.file.parent,lambda *_:None,[self.file]*3)
        self.assertEqual([p.name for p in self.file.parent.iterdir()],[self.file.name])

    def test_a_damaged_library_is_simply_absent(self):
        (self.file.parent/quest_index.NAME).write_bytes(b'not a database'*100)
        library = quest_index.Library(self.file.parent)
        self.assertFalse(library.ready)
        self.assertEqual(library.match('a b c d e f g h i j k l m n o p q r s t u v w').npc,'')
        self.assertIsNone(library.gender('Hare'))

    def library(self, records, folk=()):
        quest_index.build(self.file.parent/quest_index.NAME,records,folk)
        library = quest_index.Library(self.file.parent)
        self.addCleanup(library.close)
        return library
