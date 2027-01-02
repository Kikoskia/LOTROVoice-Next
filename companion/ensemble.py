"""Who speaks with which voice, for good. Voice numbers are the places in troupe.ROLES."""
import hashlib
import re
import unicodedata
from collections import Counter

from troupe import ROLES

NAMES = [role.name for role in ROLES]
FEMALE = {i for i, role in enumerate(ROLES) if role.gender == 'Female'}
CHILDREN = [i for i, role in enumerate(ROLES) if 'Child' in role.peoples]
# Everybody who may be given to somebody new without being asked for.
CASTING = [i for i in range(len(ROLES)) if i not in CHILDREN]
GROUPS = ('Any', 'Dwarf', 'Elf', 'Hobbit', 'Human', 'Ranger', 'Rider', 'Wizard', 'Orc', 'Ent', 'Narrator')
REGISTERS = ('Balanced', 'Bright', 'Gentle', 'Grave', 'Commanding', 'Weathered')
NARRATOR = 0


# Apparent size of a people, in semitones, and how far individuals spread around it.
BUILD = {'Dwarf':-.6,'Hobbit':.7,'Orc':-.8,'Ent':-1.,'Wizard':-.2}
SPREAD = .8


def describe(sid):
    """For people who choose by ear."""
    role = ROLES[sid]
    height = ('very deep', 'deep', 'medium', 'light', 'high')[sum(role.pitch >= edge for edge in
                                                                  ((-1, 3, 6, 9) if role.gender == 'Male' else (-9, 6, 9, 12)))]
    return f'{height} · {role.manner.lower()} · {role.peoples.split()[0].lower()}'


def identity(value):
    return ' '.join(unicodedata.normalize('NFKC', value).replace('’',"'").casefold().split())


def digest(key):
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], 'big')


def valid(sid):
    return type(sid) is int and 0 <= sid < len(ROLES)

# First-cast suggestions only. Use explicit aliases, not substring matches on
# short names. No actor references, dialogue or character audio are stored.
GUIDE = {}
for group, style, register, names in [
    ('Hobbit','Male','Bright','pippin|peregrin took|merry|meriadoc brandybuck|fredegar bolger|fatty bolger|lotho sackville-baggins'),
    ('Hobbit','Male','Gentle','frodo|frodo baggins|samwise gamgee|sam gamgee|sam|farmer cotton'),
    ('Hobbit','Male','Weathered','bilbo|bilbo baggins|gaffer gamgee|hamfast gamgee|farmer maggot|bounder boffin|mayor whitfoot|mayor will whitfoot'),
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

# Read by the narrator, because nobody speaks there.
THINGS = re.compile(r'\b(?:board|bulletin|notice|sign|letter|note|book|journal|page|scroll|plaque|poster|map|tablet|inscription|parchment)$'
                    r'|^(?:letter|orders|directions|invitation|message|notes?|bounty|ledger|journal|report|notice|scroll|tome|page|proclamation|placard)\b|^\d')


def key_for(name, prefs):
    key = identity(name)
    if THINGS.search(key):
        return ''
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
            if re.search(r'\b(?:lady|queen|woman|daughter|mistress|matron|wife|mother|princess|maiden|girl|lass|widow|aunt|sister|grandmother|gammer)\b',key):
                style = 'Female'
            elif re.search(r'\b(?:lord|king|man|son|father|prince|watchman|sir|boy|lad|uncle|brother|grandfather|gaffer)\b',key):
                style = 'Male'
    if prefs.get('group','Any') in GROUPS and prefs.get('group','Any') != 'Any':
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
    """The voice that fits best, and among those the one heard least and least like the last few people."""
    key = key_for(name,prefs)
    group, style, register = hints or suggest(key,prefs)
    everybody = [i for i in (pool or range(len(ROLES))) if i != avoid and (style == 'Any' or ROLES[i].gender == style)]
    if re.search(r'\b(?:child|boy|girl|lad|lass)\b',key) and style != 'Female':
        return min([i for i in CHILDREN if i != avoid],key=lambda i:digest(f'{key}/{i}'))
    # A dwarf never sounds like an elf, however many dwarves there are. They share voices, in another build and temper.
    choices = [i for i in everybody if group in ROLES[i].peoples.split()]
    if not choices or group == 'Any':
        choices = [i for i in everybody if 'Human' in ROLES[i].peoples.split()] or everybody or list(range(len(ROLES)))
    used = Counter(s for n,s in prefs.get('assignments',{}).items() if n!=key and valid(s))
    recent = prefs.get('recent',[])[-6:]
    relatives = Counter(part for i in recent if valid(i) for part in {ROLES[i].first,ROLES[i].second} if part)
    def rank(sid):
        role = ROLES[sid]
        alike = sum(relatives[part] for part in {role.first,role.second} if part)
        return (used[sid], sid == prefs.get('narrator',NARRATOR), sid in recent,
                alike-2*(role.manner == register), digest(f'{key}/{sid}'))
    return min(choices,key=rank)


def cast(name, prefs, forced=None, pool=None):
    if valid(forced):
        return forced
    key = key_for(name,prefs)
    if not key:
        sid = prefs.get('narrator',NARRATOR)
        return sid if valid(sid) else NARRATOR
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
