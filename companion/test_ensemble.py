import json
import unittest
from dialogue import speaker_name
from collections import Counter
from ensemble import (cast, suggest, remember, forget, key_for, propose, PAIRS,
                      NAMES, FEMALE, GUIDE, REGISTERS, POOLS, CASTING, HOUSE, valid)
from performance import direct, infer, phrases, DELIVERY
from scenes import SCENES, COMMON
from gallery import metadata


class CastTests(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(NAMES[26], 'George')
        self.assertEqual(len(set(NAMES)),211)
        self.assertEqual(len(set(PAIRS)),211)
        self.assertEqual(len(FEMALE),120)
        self.assertFalse(valid(True))

    def test_full_village(self):
        prefs = {}
        ids = [remember('Visitor '+str(i),prefs)[0] for i in range(422)]
        self.assertEqual(len(set(ids[:211])),211)
        self.assertEqual(set(Counter(ids).values()),{2})
        self.assertEqual(ids[210],26)
        self.assertNotIn(ids[211],ids[205:211])

    def test_style(self):
        for gender, n in [('Male',91),('Female',120)]:
            prefs = dict(style=gender)
            used = {remember('Name '+str(i),prefs)[0] for i in range(n)}
            self.assertEqual(len(used),n)
            self.assertTrue(all((x in FEMALE)==(gender=='Female') for x in used))

    def test_screened_pool(self):
        prefs = dict(style='Male',group='British')
        ids = [remember('Visitor '+str(i),prefs)[0] for i in range(11)]
        self.assertTrue(all(min(PAIRS[s])>=24 for s in ids))
        self.assertEqual(len(set(ids)),10)

    def test_alias_and_save_reload(self):
        p = {}
        original = remember('Strider',p)
        p = json.loads(json.dumps(p))
        p.update(group='Dwarf',style='Female')
        self.assertEqual(remember('Aragorn',p),original)
        self.assertEqual(len(p['assignments']),1)
        self.assertEqual(key_for('King Elessar',p),'aragorn')
        self.assertEqual(suggest('Elrond',{}),('Elf','Male','Grave'))
        self.assertEqual(suggest('Elrond',{'lore':False}),('Any','Any','Balanced'))

    def test_persist_direction(self):
        p = {}
        remember('  Bell   Keeper ',p,210,('Human','Male','Grave'),'Hushed',True)
        self.assertEqual(remember('Bell Keeper',p),(210,'Grave','Hushed'))
        forget('BELL KEEPER',p)
        self.assertFalse(p['cast_notes'])
        self.assertFalse(p['assignments'])

    def test_upgrades(self):
        p = {'assignments':{'strider':0,'aragorn':11,'master':19}}
        self.assertEqual(remember('Strider',p)[0],0)
        self.assertEqual(remember('Aragorn',p)[0],11)
        self.assertEqual(remember('Master',p)[0],19)
        self.assertEqual(cast('',{'narrator':210}),210)
        self.assertEqual(remember('',p)[0],26)
        self.assertEqual(len(p['assignments']),3)

    def test_suggestions(self):
        self.assertEqual(suggest('Elven scholar',{}),('Elf','Any','Gentle'))
        self.assertEqual(suggest('Lady of the vale',{}),('Any','Female','Commanding'))
        self.assertEqual(suggest('Uruk captain',{}),('Orc','Any','Commanding'))
        self.assertEqual(suggest('Innkeeper',{}),('Any','Any','Bright'))
        self.assertEqual(suggest('Shelford',{})[0],'Any')
        self.assertTrue(all(g in POOLS and register in REGISTERS for g,_,register in GUIDE.values()))
        a = propose('Tess',{})
        self.assertNotEqual(a,propose('Tess',{},avoid=a))

    def test_automatic_pool_never_reloads_the_model(self):
        from voice import choose_blends
        prefs = {}
        ids = {remember('Visitor '+str(i),prefs,pool=CASTING)[0] for i in range(120)}
        self.assertEqual(ids,set(CASTING))
        self.assertTrue({i for i in ids if i>=28} <= set(choose_blends([],25)))
        self.assertEqual(choose_blends([200,HOUSE[3],200],25)[:3],[200,HOUSE[3],HOUSE[0]])

    def test_people_keep_their_build(self):
        prefs = {'assignments':{'old friend':3},'cast_notes':{'old friend':{'name':'Old friend'}}}
        remember('Gimli',prefs,pool=CASTING)
        remember('Frodo',prefs,pool=CASTING)
        notes = prefs['cast_notes']
        self.assertLess(notes['gimli']['pitch'],-.6)
        self.assertGreater(notes['frodo baggins' if 'frodo baggins' in notes else 'frodo']['pitch'],.1)
        remember('Old friend',prefs,7,manual=True)
        self.assertEqual(notes['old friend']['pitch'],0)

    def test_no_repeat_when_lore_changes(self):
        p = {}
        a = remember('Gimli',p)[0]
        b = remember('Dwalin',p)[0]
        self.assertNotEqual(a,b)
        self.assertFalse(set(PAIRS[a]) & set(PAIRS[b]))


class PerformanceTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(speaker_name(" Glóin: "), "Glóin")
        self.assertEqual(speaker_name("  Bill   Ferny  "), "Bill Ferny")
        for value in ('Accept','Decline','Rewards','What?','Level 12','A\nB','...',''):
            self.assertEqual(speaker_name(value),'')

    def test_modes(self):
        moods = [infer(s) for s in ('Hurry!', 'Farewell.', 'Hush!', 'Welcome home.',
                                  'A shadow moves.', 'We did it!', 'Take an oath.', 'Why?', 'Today.')]
        self.assertEqual(len(set(moods)),9)
        self.assertTrue(set(moods)<=set(DELIVERY))

    def test_no_rewrites(self):
        line = 'Mr. Reed paid 2.5 coins. "Run!" Where now? So... we wait.'
        self.assertEqual(' '.join(phrases(line)),line)
        parts = list(direct(line))
        self.assertEqual(' '.join(x[0] for x in parts),line)
        self.assertEqual(parts[1].mood,'Urgent')
        self.assertIn('Mr. Reed',parts[0].text)

    def test_disable(self):
        for mood in DELIVERY:
            item = next(direct('Hurry back to us.',mode=mood,strength=0))
            self.assertEqual(item[1:4],(1.,0.,0.))
        self.assertFalse(list(direct('...')))

    def test_ranges(self):
        for m in DELIVERY:
            for r in REGISTERS:
                for speed in (.8,1.2):
                    line = next(direct(COMMON,speed,m,r))
                    self.assertTrue(.72<=line.tempo<=1.35)
                    self.assertTrue(abs(line.pitch)<=2.5)
                    self.assertTrue(-8<=line.level<=5)
                    self.assertTrue(100<=line.pause<=1400)

    def test_gallery(self):
        rows = list(metadata())
        self.assertEqual(len({r['file'] for r in rows}),248)
        self.assertEqual(len({r['sid'] for r in rows if r['line']==COMMON}),211)
        self.assertEqual(len(SCENES),28)
        self.assertEqual(len({r['mood'] for r in rows if r['role']=='Same voice'}),9)


if __name__ == '__main__':
    unittest.main()
