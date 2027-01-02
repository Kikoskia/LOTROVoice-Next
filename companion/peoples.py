"""Which people somebody belongs to, from where they are met and how their name sounds.

The quest library knows the map of every quest. Nearly everybody in the Shire is a hobbit, and
whoever has an elvish name in Bree-land is most likely a ranger.
"""
from collections import Counter
import re
import unicodedata

# Maps of the game, and regions of the quest log as negative numbers.
LANDS = {land: {int(n) for n in numbers.split()} for land, numbers in {
    'Hobbit': '''
        -396 -386 -22 268437678 268440610 268453922 268454188''',
    'Dwarf': '''
        -384 -381 -379 -377 -375 -373 -371 -367 -352 -351 -346 -313 -304 -303 -302 -301 -300 -298 -297 -175 -126 -125
        -124 -123 -121 -107 -87 -82 -72 268437722 268440613 268442326 268442341 268442342 268442343 268442344
        268442345 268442346 268442347 268442348 268442349 268442350 268452631 268452634 268452655 268452659 268452663
        268453516 268453519 268453555 268453582 268453641 268453645 268453656 268453669 268453670 268453671 268453673
        268453867 268455152''',
    'Elf': '''
        -290 -145 -98 268437713 268440591 268442330 268443779 268452525 268455133''',
    'Rider': '''
        -197 -196 -194 -191 -190 -189 -188 -187 -186 -185 -180 -179 -178 -177 -176 -158 -157 -155 -154 -153 -136 -130
        268447051 268447390 268447745 268448407 268448410 268448413 268448416 268448419 268448422 268448916 268448941
        268449335 268449363 268449746 268449749 268449752 268449755 268449758 268449761 268449767 268450628 268453444
        268453445 268453893''',
    'Dunland': '''
        -139 -138 -135 -134 -132 -131 -110 -63 268441431 268444443 268446977 268446984 268447030 268447169''',
    'North': '''
        -393 -392 -295 -70 -49 -47 -34 -28 -19 -13 268437603 268437615 268437634 268437653 268437716 268437719
        268439511 268441764 268445087 268445092 268451973 268453543 268453878 268453997 268454004''',
    'Wood': '''
        -324 -101 -84 -18 -6 268437592 268437691 268442268 268443855 268452526''',
    'Blue': '''
        -14 268437576''',
}.items()}
LAND = {number: land for land, numbers in LANDS.items() for number in numbers}
# Who lives there: with an elvish name, and with any other.
FOLK = {'Hobbit': ('Hobbit', 'Hobbit'), 'Dwarf': ('Elf', 'Dwarf'), 'Elf': ('Elf', 'Elf'), 'Rider': ('Rider', 'Rider'),
        'Dunland': ('Human', 'Human'), 'North': ('Ranger', 'Human'), 'Wood': ('Elf', 'Any'), 'Blue': ('Elf', 'Dwarf')}
FAMILIES = re.compile(r'\b(?:took|brandybuck|baggins|boffin|bolger|bracegirdle|bunce|burrows|chubb|cotton|gamgee|goodbody|greenhand|grubb|'
                      r'hornblower|maggot|proudfoot|roper|sackville|sandyman|smallburrow|twofoot|oddfoot|whitfoot|brownlock|goldworthy|noakes|'
                      r'haresfoot|longhole|tunnelly|sandheaver|mugwort|brockhouse|goodchild|puddifoot|smallbottom|headstrong|brownlocks)\b')
ELVISH = re.compile(
    r'(?:[aeiouy](?:n?dir|hir|thir|mir|nir|ril|n?dil|thil|gil|ion|las|glas|los|ros|nor|dor|lor|ron|bor|loth|roth|neth|reth|leth|dan|lan|'
    r'rond|nas|rog|roch|born)|iel|ien|wen|wing|nnas|ndis|aer|aith|edhel|edhril|'
    r'\b(?:gil|cel|gal|glor|el[aelr]|fin|mith|laer|an?dr|haed|loth|nim|aeg|tad|sael|cal|gwae|ithil|eryn|thal|leg|maed|saer|maer)[a-z]*'
    r'(?:or|on|ir|il|eth|ith|el|en|in|an|ar|as|os|edh|ant|ael|ad|usc))$')


def people(name, places):
    """Dwarf, Elf and so on, or Any. places: how many of their quests lie on which map."""
    letters = unicodedata.normalize('NFD', name.casefold())
    name = ''.join(c for c in letters if not unicodedata.combining(c))
    if FAMILIES.search(name):
        return 'Hobbit'
    lands = Counter()
    for place, quests in places.items():
        if place in LAND:
            lands[LAND[place]] += quests
    if not lands:
        return 'Any'
    elvish = any(len(word) > 3 and ELVISH.search(word) for word in re.findall(r'[a-z]+', name))
    return FOLK[lands.most_common(1)[0][0]][not elvish]
