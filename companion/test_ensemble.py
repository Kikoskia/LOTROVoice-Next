import json
import unittest
import zlib
from collections import Counter, defaultdict
from ensemble import (cast, suggest, remember, forget, key_for, propose, describe, build,
                      NAMES, FEMALE, GUIDE, GROUPS, REGISTERS, CASTING, NARRATOR, valid)
from troupe import ROLES

MEN = ('Dwarf','Elf','Hobbit','Human','Ranger','Rider','Wizard','Orc','Ent')
WOMEN = ('Elf','Hobbit','Human','Ranger','Rider')       # Of the others nobody is met in the game.


def suits(sid, people):
    return people in ROLES[sid].peoples.split()


class CastTests(unittest.TestCase):
    def test_places_never_change(self):
        """Settings store them. New voices go to the end."""
        self.assertEqual(zlib.crc32('|'.join(NAMES[:51]).encode()),3469391810)
        self.assertEqual(NAMES[NARRATOR],'Aldric')
        self.assertEqual(len(set(NAMES)),len(ROLES))
        for odd in (True,-1,len(ROLES),None,'3',2.):
            self.assertFalse(valid(odd))

    def test_every_people_has_several_voices(self):
        for gender,peoples in (('Male',MEN),('Female',WOMEN)):
            for people in peoples:
                fits = [i for i in CASTING if suits(i,people) and ROLES[i].gender==gender]
                self.assertGreater(len(fits),1,(people,gender))
                prefs = {}
                given = {remember(f'Visitor {n}',prefs,hints=(people,gender,'Balanced'),pool=CASTING)[0] for n in range(40)}
                self.assertEqual(given,set(fits))       # Everybody has their turn, and nobody else.

    def test_a_dwarf_never_sounds_like_an_elf(self):
        prefs = {}
        for n in range(60):
            for people in MEN:
                sid = remember(f'{people} {n}',prefs,hints=(people,'Any','Balanced'),pool=CASTING)[0]
                self.assertTrue(suits(sid,people),(people,NAMES[sid]))

    def test_women_get_the_voices_of_women(self):
        prefs = {}
        for n,people in enumerate(GROUPS*4):
            for gender in ('Female','Male'):
                sid = remember(f'{gender} {n}',prefs,hints=(people,gender,'Grave'),pool=CASTING)[0]
                self.assertEqual(sid in FEMALE,gender=='Female',(people,NAMES[sid]))
        for name in ('Lady of the vale','Dwarf-matron','Old woman'):
            self.assertIn(propose(name,{}),FEMALE,name)

    def test_a_full_village(self):
        prefs = dict(style='Male',group='Human')
        ids = [remember(f'Visitor {n}',prefs,pool=CASTING)[0] for n in range(84)]
        self.assertLessEqual(max(Counter(ids).values())-min(Counter(ids).values()),1)     # Evenly.
        for a,b in zip(ids,ids[1:]):
            self.assertNotEqual(a,b)

    def test_the_same_person_keeps_their_voice(self):
        prefs = {}
        first = {n: remember(f'Visitor {n}',prefs)[0] for n in range(30)}
        prefs = json.loads(json.dumps(prefs))
        for n in reversed(range(30)):
            self.assertEqual(remember(f'  VISITOR   {n}',prefs)[0],first[n])
        self.assertEqual(propose('Tess',{}),propose('Tess',{}))
        a = propose('Tess',{})
        self.assertNotEqual(a,propose('Tess',{},avoid=a))

    def test_manner_decides_among_those_who_fit(self):
        for register in ('Gentle','Commanding','Weathered','Bright','Balanced'):
            self.assertEqual(ROLES[propose('Tom Reed',{},('Human','Male',register))].manner,register)

    def test_boards_and_letters_are_read_by_the_narrator(self):
        prefs = dict(narrator=4)
        for name in ('Tasks Bulletin Board','Wanted Poster','A Crumpled Letter','Old Journal','Signpost Sign','3rd Notice','12 Barrels',''):
            self.assertEqual(key_for(name,prefs),'',name)
            self.assertEqual(remember(name,prefs)[0],4,name)
        self.assertFalse(prefs.get('assignments'))
        for name in ('Boardman Reed','Letterby','Notley','Keeper of the Books','Mapleby'):
            self.assertTrue(key_for(name,prefs),name)

    def test_children(self):
        for name in ('Farm boy','Lost child','Young lad'):
            self.assertTrue(suits(propose(name,{}),'Child'),name)

    def test_a_girl_does_not_sound_like_a_boy(self):
        for name in ('Little girl','Farm lass'):
            self.assertIn(propose(name,{}),FEMALE,name)

    def test_another_voice_for_a_child_is_another(self):
        first = propose('Farm boy',{})
        self.assertNotEqual(propose('Farm boy',{},avoid=first),first)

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
        remember('  Bell   Keeper ',p,42,('Human','Male','Grave'),'Hushed',True)
        self.assertEqual(remember('Bell Keeper',p),(42,'Grave','Hushed'))
        forget('BELL KEEPER',p)
        self.assertFalse(p['cast_notes'])
        self.assertFalse(p['assignments'])

    def test_choices_made_before_are_kept(self):
        p = {'assignments':{'strider':0,'aragorn':11,'master':19}}
        self.assertEqual(remember('Strider',p)[0],0)
        self.assertEqual(remember('Aragorn',p)[0],11)
        self.assertEqual(remember('Master',p)[0],19)
        self.assertEqual(cast('',{'narrator':40}),40)
        self.assertEqual(cast('',{'narrator':400}),NARRATOR)
        self.assertEqual(remember('',p)[0],NARRATOR)
        self.assertEqual(len(p['assignments']),3)

    def test_suggestions(self):
        self.assertEqual(suggest('Elven scholar',{}),('Elf','Any','Gentle'))
        self.assertEqual(suggest('Lady of the vale',{}),('Any','Female','Commanding'))
        self.assertEqual(suggest('Uruk captain',{}),('Orc','Any','Commanding'))
        self.assertEqual(suggest('Innkeeper',{}),('Any','Any','Bright'))
        self.assertEqual(suggest('Shelford',{})[0],'Any')
        for name,(people,gender,register) in GUIDE.items():
            self.assertTrue(people in GROUPS and register in REGISTERS,name)
            sid = propose(name,{})
            self.assertTrue(suits(sid,people) and ROLES[sid].gender==gender,(name,NAMES[sid]))

    def test_people_keep_their_build(self):
        prefs = {'assignments':{'old friend':3},'cast_notes':{'old friend':{'name':'Old friend'}}}
        mean = defaultdict(float)
        for people in ('Dwarf','Hobbit'):
            for n in range(40):
                name = f'{people} {n}'
                remember(name,prefs,pool=CASTING)
                pitch = prefs['cast_notes'][name.casefold()]['pitch']
                self.assertEqual(pitch,build(name.casefold(),people))
                self.assertLess(abs(pitch),2)
                mean[people] += pitch/40
        self.assertGreater(mean['Hobbit'],mean['Dwarf']+.8)
        remember('Old friend',prefs,7,manual=True)
        self.assertEqual(prefs['cast_notes']['old friend']['pitch'],0)

    def test_the_last_few_people_sound_different(self):
        p = {}
        a = remember('Gimli',p)[0]
        b = remember('Dwalin',p)[0]
        parts = lambda sid: {ROLES[sid].first,ROLES[sid].second}-{''}
        self.assertFalse(parts(a) & parts(b))

    def test_every_voice_is_described(self):
        for i,role in enumerate(ROLES):
            height,manner,people = describe(i).split(' · ')
            self.assertIn(role.manner.lower(),manner)
            self.assertIn(people.title(),role.peoples)


if __name__ == '__main__':
    unittest.main()
