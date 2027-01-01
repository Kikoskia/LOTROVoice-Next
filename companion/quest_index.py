"""Optional, offline English reference. Only fetch the two published data files on request."""
from difflib import SequenceMatcher
from contextlib import closing
import hashlib
from pathlib import Path
import re
import sqlite3
import tempfile
import urllib.request
import xml.etree.ElementTree as ET

SOURCE = 'https://raw.githubusercontent.com/LotroCompanion/lotro-data/b843503d2f66153d7a20493a2e45c0e8b94f8556/lore/'
FILES = [('quests.xml', 35055123, 'd546c429c2cea2483053a824d2d07ca5f798a5abe060bab758310358235a3b81'),
         ('labels/en/quests.xml', 39869197, '7bc83e385259a187e56276a373e8d260eae1c627fae43d99a42e33d4e38c5b73')]

PEOPLE = ('NPCs.xml', 1082370, '661880521d1fc37bbb5acbdfa6eade6d0d8e28d81f98c3766deef19ecc688477')


def fetch(entry, source=None, report=lambda fraction: None):
    """Read one published file and accept it only if it matches the pinned hash."""
    name, size, digest = entry
    data = bytearray()
    with (open(source, 'rb') if source else urllib.request.urlopen(SOURCE+name, timeout=90)) as src:
        while block := src.read(1 << 20):
            data += block
            if len(data) > size:
                break
            report(len(data)/size)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Reference download incomplete or changed. Please retry later.')
    return bytes(data)


def people(data):
    """Names with one unambiguous gender in the published character list."""
    found = {}
    for el in ET.fromstring(data).iter('NPC'):
        name = ' '.join(words(el.get('name', '')))
        gender = {'MALE': 'Male', 'FEMALE': 'Female'}.get(el.get('gender'))
        if name and gender:
            found[name] = gender if found.get(name, gender) == gender else None
    return [(name, gender) for name, gender in found.items() if gender]


def add_people(path, data):
    with closing(sqlite3.connect(path)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS people(name TEXT PRIMARY KEY, gender TEXT)')
        db.executemany('INSERT OR REPLACE INTO people VALUES(?,?)', people(data))
        db.commit()


def complete(path):
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True)) as db:
            return db.execute('SELECT count(*) FROM people').fetchone()[0] > 0
    except sqlite3.Error:
        return False


def gender(path, name):
    if not name or not path.is_file():
        return None
    try:
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
            row = db.execute('SELECT gender FROM people WHERE name=?', (' '.join(words(name)),)).fetchone()
            return row[0] if row else None
    except sqlite3.Error:
        return None


def words(text):
    return re.findall(r'\w+', text.casefold().replace('’', '').replace("'", ''))


def index(path, records):
    with closing(sqlite3.connect(path)) as db:
        db.execute('CREATE VIRTUAL TABLE pages USING fts5(tokens, line UNINDEXED, npc UNINDEXED)')
        db.executemany('INSERT INTO pages VALUES(?,?,?)',
                       ((' '.join(words(line)), line, npc) for line, npc in records))
        count = db.execute('SELECT count(*) FROM pages').fetchone()[0]
        db.commit()
        return count


def install(path, notify=lambda text, fraction=None: None, local=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and not complete(path) and not local:
        # An index from an earlier version only lacks the character list.
        notify('Downloading character list', None)
        add_people(path, fetch(PEOPLE))
        return
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        files = []
        entries = [*FILES, PEOPLE]
        total = sum(size for _, size, _ in entries)
        done = 0
        for i, entry in enumerate(entries):
            def report(fraction, done=done, size=entry[1]):
                notify('Downloading quest library', (done+fraction*size)/total)
            dest = Path(tmp)/str(i)
            dest.write_bytes(fetch(entry, local[i] if local else None, report))
            files.append(dest)
            done += entry[1]
        notify('Linking dialogue to speakers', None)
        labels = {}
        for _, el in ET.iterparse(files[1]):
            if el.tag == 'label':
                labels[el.get('key')] = el.get('value', '')
            el.clear()

        def records():
            seen = set()
            for _, el in ET.iterparse(files[0]):
                if el.tag in ('dialog', 'bestower', 'endDialog'):
                    line = labels.get(el.get('text'), '')
                    line = ' '.join(re.sub(r'<[^>]*>', '', line).split())
                    key = line, el.get('npcName', '').strip()
                    if len(line) >= 24 and key not in seen and key[1]:
                        seen.add(key)
                        yield key
                el.clear()

        built = Path(tmp)/'reference.db'
        count = index(built, records())
        if count < 10000:
            raise ValueError('Incomplete index')
        add_people(built, files[2].read_bytes())
        built.replace(path)
        return count


def match(path, visible):
    """Return (visible or safely repaired text, speaker). Never complete a partial page."""
    query = words(visible)
    if len(query) < 7 or len(visible) < 38 or not path.is_file():
        return visible, ''
    # Several ordered word pairs survive OCR and changes in the player name.
    pairs = [query[i:i+2] for i in range(len(query)-1)]
    terms = sorted(pairs, key=lambda p: -sum(map(len, p)))[:9]
    expr = ' OR '.join('"'+' '.join(p)+'"' for p in terms)
    try:
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
            hits = db.execute('SELECT tokens,line,npc FROM pages WHERE pages MATCH ? ORDER BY rank LIMIT 21',
                              (expr,)).fetchall()
    except sqlite3.Error:
        return visible, ''
    ranked = []
    for tokens, line, npc in hits:
        ref = tokens.split()
        if len(ref) < .82*len(query):
            continue
        seq = SequenceMatcher(None, query, ref, autojunk=False)
        blocks = seq.get_matching_blocks()[:-1]
        if not blocks:
            continue
        span = blocks[-1].b + blocks[-1].size - blocks[0].b
        score = sum(b.size for b in blocks)/max(len(query), span)
        if score >= .82:
            ranked.append((score, line, npc))
    if not ranked or len(ranked) == 21:
        return visible, ''
    score, line, npc = max(ranked)
    near = {(l,n) for s,l,n in ranked if score-s < .055}
    if score < .88 or len({n for l,n in near}) != 1:
        return visible, ''
    # A named variable, gender variant, missing tail or competing line keeps the OCR.
    if (len(near) == 1 and not re.search(r'[{}\[\]<>|$@\\]', line)
            and len(words(line)) == len(query) and score >= .92
            and SequenceMatcher(None, ' '.join(query), ' '.join(words(line)), autojunk=False).ratio() >= .975):
        return line, npc
    return visible, npc
