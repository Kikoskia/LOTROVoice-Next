"""Permanent, append-only profile IDs. Base rows match the Kokoro v1.0 table."""
from itertools import combinations
import hashlib
import re
import unicodedata
from collections import Counter

BASE = ('Alloy Aoede Bella Heart Jessica Kore Nicole Nova River Sarah Sky '
        'Adam Echo Eric Fenrir Liam Michael Onyx Puck Santa '
        'Alice Emma Isabella Lily Daniel Fable George Lewis').split()
WOMEN = set(range(11)) | set(range(20,24))
PAIRS = [(i, i) for i in range(28)] + [
    (a, b) for a, b in combinations(range(28), 2) if (a in WOMEN) == (b in WOMEN)]
NAMES = [BASE[a] if a == b else BASE[a]+' + '+BASE[b] for a, b in PAIRS]
# Blends kept in memory for automatic casting. See voice.choose_blends.
HOUSE = [NAMES.index(n) for n in (
    'Daniel + George|Daniel + Lewis|George + Lewis|Fable + George|Fable + Lewis|Michael + Daniel|'
    'Fenrir + Onyx|Onyx + Lewis|Fenrir + Lewis|Puck + Fable|Liam + Daniel|Echo + George|Fenrir + Michael|'
    'Alice + Emma|Alice + Lily|Emma + Isabella|Isabella + Lily|Heart + Emma|Bella + Alice|'
    'Aoede + Isabella|Kore + Emma|Nova + Alice|Sarah + Isabella|Bella + Heart|Nicole + Isabella').split('|')]
# Adam and Santa are the two weakest recordings in the model. Keep them for
# people who pick them, and out of automatic casting.
CASTING = [i for i in range(28) if BASE[i] not in ('Adam','Santa')] + HOUSE
FEMALE = {i for i,(a,b) in enumerate(PAIRS) if a in WOMEN}
# Accent, and where the voice sits. Measured from the model, for people choosing by ear.
CHARACTER = dict(zip(BASE, [
    *('American · '+d for d in ('low','medium','high','high','high','low','low','low','medium','medium','low',
                                'medium','medium','light','light','medium','medium','deep','medium','light')),
    *('British · '+d for d in ('high','medium','high','medium','medium','medium','light','deep'))]))
POOLS = {
    'Any': list(range(28)), 'British': list(range(20, 28)),
    'Dwarf': [17, 27, 14, 24, 5, 23], 'Elf': [22, 21, 25, 26, 3, 1],
    'Hobbit': [20, 2, 18, 25, 7, 15], 'Human': [24, 16, 13, 9, 21, 23, 12, 4],
    'Orc': [14, 17, 5, 12, 11, 8], 'Narrator': [26, 21, 24, 22],
    'Ranger': [24, 16, 27, 5, 23, 9], 'Wizard': [26, 27, 19, 21, 22],
    'Ent': [17, 26, 19, 5, 22], 'Rider': [24, 14, 13, 5, 21, 23],
}
REGISTERS = {
    'Balanced': [], 'Bright': [2,7,10,20,18,25,15],
    'Gentle': [3,6,9,22,21,12,25,16],
    'Grave': [17,27,26,19,5,23,8], 'Commanding': [5,1,21,14,24,13,17],
    'Weathered': [19,27,26,11,23,5,8],
}
TEMPO = {'Balanced':1., 'Bright':1.025, 'Gentle':.975, 'Grave':.935,
         'Commanding':.99, 'Weathered':.95}


# Apparent size of a people, in semitones, and how far individuals spread around it.
BUILD = {'Dwarf':-1.6,'Hobbit':1.1,'Elf':.2,'Orc':-2.4,'Ent':-3.,'Wizard':-.7,'Ranger':-.5,'Rider':-.3}
SPREAD = .9


def describe(sid):
    a, b = PAIRS[sid]
    if a == b:
        return CHARACTER[BASE[a]]
    accents = {CHARACTER[BASE[i]].split(' · ')[0] for i in (a, b)}
    return 'Blend · '+(accents.pop() if len(accents) == 1 else 'mixed accent')


def identity(value):
    return ' '.join(unicodedata.normalize('NFKC', value).replace('’',"'").casefold().split())


def digest(key):
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], 'big')


def valid(sid):
    return type(sid) is int and 0 <= sid < len(PAIRS)

# First-cast suggestions only. Use explicit aliases, not substring matches on
# short names. No actor references, dialogue or character audio are stored.
GUIDE = {}
for group, style, register, names in [
    ('Hobbit','Male','Bright','pippin|peregrin took|merry|meriadoc brandybuck|fredegar bolger|fatty bolger|lotho sackville-baggins'),
    ('Hobbit','Male','Gentle','frodo|frodo baggins|samwise gamgee|sam gamgee|sam|farmer cotton'),
    ('Hobbit','Male','Weathered','bilbo|bilbo baggins|gaffer gamgee|hamfast gamgee|farmer maggot|bounder boffin|mayor whitfoot'),
    ('Hobbit','Female','Bright','rosie cotton|rose cotton|elanor gamgee|goldilocks gamgee|lalia'),
    ('Hobbit','Female','Commanding','lobelia sackville-baggins|lobelia'),
    ('Elf','Female','Gentle','arwen|arwen undómiel|arwen undomiel|nimrodel'),
    ('Elf','Female','Commanding','galadriel|lady galadriel|celebrían|celebrian'),
    ('Elf','Male','Grave','elrond|master elrond|lord elrond|celeborn|círdan|cirdan|thranduil'),
    ('Elf','Male','Commanding','glorfindel|haldir|elladan|elrohir|gildor inglorion'),
    ('Elf','Male','Gentle','legolas|legolas greenleaf|lindir|rumil|rúmil|orophin'),
    ('Dwarf','Male','Grave','gimli|gimli son of glóin|dáin ironfoot|dáin|dwalin|thorin oakenshield|thorin'),
    ('Dwarf','Male','Weathered','glóin|gloin|balin|bifur|bofur|bombur|dori|nori|ori|óin|oin'),
    ('Dwarf','Male','Commanding','broin|bósi|bosi|bóri|bori|fíli|kíli'),
    ('Ranger','Male','Grave','aragorn|strider|elessar|aragorn son of arathorn|king elessar|thorongil|halbarad'),
    ('Ranger','Male','Weathered','calenglad|candaith|saeradan|saeradan the ranger|toradan|golodir|corunir|corunír|amdir'),
    ('Ranger','Female','Commanding','lorniel'),
    ('Human','Male','Commanding','boromir|imrahil|prince imrahil|beregond|bard|bain'),
    ('Human','Male','Gentle','faramir|bergil|barliman butterbur|barliman|butterbur'),
    ('Human','Male','Weathered','denethor|denethor ii|tom bombadil|old tom bombadil|beorn'),
    ('Human','Female','Gentle','ioreth|morwen|finduilas|gilraen'),
    ('Rider','Male','Weathered','théoden|theoden|king théoden|king theoden|gamling|háma|hama'),
    ('Rider','Male','Commanding','éomer|eomer|éomer son of éomund|théodred|theodred|erkenbrand'),
    ('Rider','Female','Commanding','éowyn|eowyn|lady éowyn|lady eowyn'),
    ('Wizard','Male','Weathered','gandalf|gandalf the grey|gandalf the white|mithrandir|radagast'),
    ('Wizard','Male','Commanding','saruman|saruman the white|curunír'),
    ('Ent','Male','Grave','treebeard|fangorn|quickbeam|bregalad'),
    ('Orc','Male','Grave','azog|bolg|shagrat|gorbag|ugluk|uglúk|grishnákh'),
]:
    for name in names.split('|'):
        GUIDE[name] = group,style,register

ALIASES = {}
for chain in (
    'aragorn|strider|elessar|king elessar|aragorn son of arathorn|thorongil',
    'gandalf|gandalf the white|gandalf the grey|mithrandir',
    'pippin|peregrin took','merry|meriadoc brandybuck','samwise gamgee|sam gamgee|sam',
    'bilbo baggins|bilbo','frodo baggins|frodo','hamfast gamgee|gaffer gamgee',
    'rosie cotton|rose cotton','lobelia sackville-baggins|lobelia',
    'arwen|arwen undómiel|arwen undomiel','galadriel|lady galadriel','elrond|master elrond|lord elrond',
    'legolas|legolas greenleaf','gimli|gimli son of glóin','glóin|gloin','thorin|thorin oakenshield',
    'théoden|theoden|king théoden|king theoden','éowyn|eowyn|lady éowyn|lady eowyn',
    'éomer|eomer|éomer son of éomund','tom bombadil|old tom bombadil','saruman|saruman the white|curunír',
    'radagast|radagast the brown','barliman butterbur|barliman|butterbur','treebeard|fangorn','quickbeam|bregalad'
):
    for alias in chain.split('|'):
        ALIASES[alias] = chain.split('|')[0]

def key_for(name, prefs):
    key = identity(name)
    # Preserve explicit pre-upgrade choices even for an alias.
    if key in prefs.get('assignments', {}) or not prefs.get('lore', True):
        return key
    canonical = ALIASES.get(key,key)
    for alias, root in ALIASES.items():
        if root == canonical and alias in prefs.get('assignments', {}):
            return alias
    return canonical


def suggest(name, prefs):
    key = identity(name)
    group, style, register = 'Any','Any','Balanced'
    if prefs.get('lore', True):
        group,style,register = GUIDE.get(ALIASES.get(key,key), (group,style,register))
        if group == 'Any':
            for kind, pattern in [
                ('Dwarf','dwarves|dwarf|dwarven'),('Hobbit','hobbit|bounder|shirriff'),
                ('Elf','elf|elven|elvish|galadhrim'), ('Ranger','ranger|dúnadan|dúnedain'),
                ('Rider','rider|rohirrim'),('Orc','orc|uruk|goblin|hobgoblin'),
                ('Ent','ent'),('Wizard','wizard'),('Human','man|woman')]:
                if re.search(r'\b(?:'+pattern+r')\b',key):
                    group = kind
                    break
            for tone, pattern in [
                ('Commanding','captain|chief|lord|lady|marshal|king|queen|commander|sergeant'),
                ('Weathered','old|elder|veteran|grey|smith|elderly'),
                ('Gentle','healer|herbalist|loremaster|scholar|gardener'),
                ('Bright','baker|innkeeper|singer|apprentice|bard'),
                ('Grave','warden|sentinel|guard|keeper|watchman')]:
                if re.search(r'\b(?:'+pattern+r')\b',key):
                    register = tone
                    break
            if re.search(r'\b(?:lady|queen|woman|daughter|mistress|matron|wife|mother|princess|maiden)\b',key):
                style = 'Female'
            elif re.search(r'\b(?:lord|king|man|son|father|prince|watchman|sir)\b',key):
                style = 'Male'
    if prefs.get('group','Any') in POOLS and prefs.get('group','Any') != 'Any':
        group = prefs['group']
    if prefs.get('style') in ('Male','Female'):
        style = prefs['style']
    return group,style,register


def build(key, group):
    """A lasting personal register, so that two people sharing a voice still differ."""
    if not key:
        return 0.
    return round(BUILD.get(group,0.) + SPREAD*(digest(key+'/build')/2**63-1), 2)


def propose(name, prefs, hints=None, avoid=None, pool=None):
    key = key_for(name,prefs)
    group, style, register = hints or suggest(key,prefs)
    base = set(POOLS.get(group,POOLS['Any']))
    tone = set(REGISTERS.get(register,[]))
    choices = [i for i in (pool or range(len(PAIRS))) if i != avoid
               and (style == 'Any' or (i in FEMALE) == (style == 'Female'))]
    if group == 'British':
        choices = [i for i in choices if set(PAIRS[i]) <= base]
    used = Counter(s for n,s in prefs.get('assignments',{}).items() if n!=key and valid(s))
    recent = prefs.get('recent',[])[-6:]
    components = Counter(a for i in recent if valid(i) for a in set(PAIRS[i]))
    def rank(sid):
        a,b = PAIRS[sid]
        match = sum(4*(row in base) + 2*(row in tone) for row in (a,b))
        # Contrast with the last few people, even for unused blends that
        # share a constituent with another nearby speaker.
        contrast = sum(components[row] for row in (a,b))
        return (used[sid], sid == prefs.get('narrator',26),
                sid in recent, contrast - match, a!=b, digest(f'{key}/{sid}'))
    return min(choices,key=rank)


def cast(name, prefs, forced=None, pool=None):
    if valid(forced):
        return forced
    key = key_for(name,prefs)
    if not key:
        sid = prefs.get('narrator',26)
        return sid if valid(sid) else 26
    sid = prefs.get('assignments',{}).get(key)
    return sid if valid(sid) else propose(key,prefs,pool=pool)

def remember(name, prefs, sid=None, hints=None, mode='Follow dialogue', manual=False, pool=None):
    key = key_for(name,prefs)
    if not key:
        return cast('',prefs), prefs.get('narrator_register','Balanced'), prefs.get('narrator_mode','Follow dialogue')
    assignments = prefs.setdefault('assignments',{})
    details = prefs.setdefault('cast_notes',{})
    if manual or not valid(assignments.get(key)):
        group,style,register = hints or suggest(key,prefs)
        new = not valid(assignments.get(key))
        assignments[key] = sid if valid(sid) else propose(key,prefs,(group,style,register),pool=pool)
        # Characters cast by earlier versions have no build and keep their exact sound.
        pitch = build(key,group) if new else details.get(key,{}).get('pitch',0.)
        details[key] = dict(name=' '.join(name.split()),group=group,style=style,
                            register=register,mode=mode,manual=manual,pitch=pitch)
    sid = assignments[key]
    info = details.get(key,{})
    prefs['recent'] = ([i for i in prefs.get('recent',[]) if i!=sid]+[sid])[-6:]
    return sid, info.get('register','Balanced'), info.get('mode','Follow dialogue')


def forget(name, prefs):
    key = key_for(name,prefs)
    prefs.get('assignments',{}).pop(key,None)
    prefs.get('cast_notes',{}).pop(key,None)
