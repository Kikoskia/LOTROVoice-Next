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
FEMALE = {i for i,(a,b) in enumerate(PAIRS) if a in WOMEN}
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


def identity(value):
    return ' '.join(unicodedata.normalize('NFKC', value).replace('’',"'").casefold().split())


def digest(key):
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], 'big')


def valid(sid):
    return type(sid) is int and 0 <= sid < len(PAIRS)
