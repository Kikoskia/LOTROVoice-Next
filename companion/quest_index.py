"""The offline quest library: who says a line, how it is spelled and what comes next.

It is built once from three published data files. Afterwards every question is
answered from one open, read-only database.
"""
from collections import Counter
from contextlib import closing, suppress
from difflib import SequenceMatcher
import hashlib
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
from typing import NamedTuple
import urllib.request
import xml.etree.ElementTree as ET

SOURCE = 'https://raw.githubusercontent.com/LotroCompanion/lotro-data/b843503d2f66153d7a20493a2e45c0e8b94f8556/lore/'
FILES = [('quests.xml', 35055123, 'd546c429c2cea2483053a824d2d07ca5f798a5abe060bab758310358235a3b81'),
         ('labels/en/quests.xml', 39869197, '7bc83e385259a187e56276a373e8d260eae1c627fae43d99a42e33d4e38c5b73'),
         ('NPCs.xml', 1082370, '661880521d1fc37bbb5acbdfa6eade6d0d8e28d81f98c3766deef19ecc688477')]
NAME = 'quests-2.db'        # Raise the number when the layout changes.
VARIABLE = re.compile(r'\$\{(\w+)\}')
LASTING = {'PLAYER', 'CLASS', 'RACE'}   # The same in every line, unlike a count of wolves.


class Hit(NamedTuple):
    text: str           # What was seen, repaired when the library is certain.
    npc: str = ''
    line: int = 0       # Its place in the library, or 0.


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


def words(text):
    return re.findall(r'\w+', text.casefold().replace('’', '').replace("'", ''))


def tidy(text):
    """Dialogue as it appears on screen, without the markup of the data files."""
    return ' '.join(re.sub(r'<[^>]*>', '', text).replace('\\q', '"').replace('\\n', ' ').split())


def fingerprint(tokens):
    return int.from_bytes(hashlib.blake2b(' '.join(tokens).encode(), digest_size=7).digest(), 'big')


def people(data):
    """Names with one unambiguous gender in the published character list."""
    found = {}
    for el in ET.fromstring(data).iter('NPC'):
        name = ' '.join(words(el.get('name', '')))
        gender = {'MALE': 'Male', 'FEMALE': 'Female'}.get(el.get('gender'))
        if name and gender:
            found[name] = gender if found.get(name, gender) == gender else None
    return [(name, gender) for name, gender in found.items() if gender]


def quests(quest_file, label_file):
    """Yield (quest id, [(line, speaker), ...] in the order of play, ids of what follows)."""
    labels = {}
    for _, el in ET.iterparse(label_file):
        if el.tag == 'label':
            labels[el.get('key')] = el.get('value', '')
        el.clear()
    for _, el in ET.iterparse(quest_file):
        if el.tag != 'quest':
            continue
        said = []
        for part in [*el.iter('bestower'), *el.iter('dialog'), *el.iter('endDialog')]:
            line = tidy(labels.get(part.get('text'), ''))
            if line:
                said.append((line, part.get('npcName', '').strip()))
        yield (int(el.get('id')), said, [int(q.get('id')) for q in el.iter('nextQuest')],
               [int(q.get('id')) for q in el.iter('prerequisite')])
        el.clear()


def build(path, records, folk=()):
    """records are the rows of quests(). Returns the number of searchable lines."""
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
            CREATE TABLE lines(id INTEGER PRIMARY KEY, line TEXT, npc TEXT, print INTEGER);
            CREATE VIRTUAL TABLE pages USING fts5(tokens, content='');
            CREATE TABLE steps(quest INTEGER, pos INTEGER, line INTEGER);
            CREATE TABLE follows(quest INTEGER, next INTEGER);
            CREATE TABLE people(name TEXT PRIMARY KEY, gender TEXT);''')
        ids, count = {}, 0
        for quest, said, after, before in records:
            for pos, key in enumerate(said):
                if key not in ids:
                    ids[key] = number = len(ids)+1
                    tokens = words(key[0])
                    db.execute('INSERT INTO lines VALUES(?,?,?,?)', (number, *key, fingerprint(tokens)))
                    if len(key[0]) >= 24:
                        count += 1
                        db.execute('INSERT INTO pages(rowid,tokens) VALUES(?,?)', (number, ' '.join(tokens)))
                db.execute('INSERT INTO steps VALUES(?,?,?)', (quest, pos, ids[key]))
            db.executemany('INSERT INTO follows VALUES(?,?)',
                           {*((quest, q) for q in after), *((q, quest) for q in before)})
        db.executemany('INSERT OR REPLACE INTO people VALUES(?,?)', folk)
        db.executescript('CREATE INDEX by_line ON steps(line); CREATE INDEX by_quest ON steps(quest,pos);'
                         'CREATE INDEX by_follow ON follows(quest); CREATE INDEX by_print ON lines(print); PRAGMA user_version=2;')
        db.commit()
        return count


def install(folder, notify=lambda text, fraction=None: None, local=None):
    """Download, check and build the library. An older one is removed afterwards."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder, prefix='unfinished-', ignore_cleanup_errors=True) as tmp:
        total, done, files = sum(size for _, size, _ in FILES), 0, []
        for i, entry in enumerate(FILES):
            def report(fraction, done=done, size=entry[1]):
                notify('Downloading quest library', (done+fraction*size)/total)
            dest = Path(tmp)/str(i)
            dest.write_bytes(fetch(entry, local[i] if local else None, report))
            files.append(dest)
            done += entry[1]
        notify('Linking dialogue to speakers', None)
        built = Path(tmp)/NAME
        count = build(built, quests(files[0], files[1]), people(files[2].read_bytes()))
        if count < 10000:
            raise ValueError('Incomplete index')
        built.replace(folder/NAME)
    with suppress(OSError):
        (folder/'reference.db').unlink(missing_ok=True)
    return count


class Library:
    """Safe to ask from any thread. Without the data every answer is 'unknown'."""
    def __init__(self, folder):
        self.folder = Path(folder)
        self.lock = threading.Lock()
        self.db = None
        self.folk = {}
        self.known = {}         # The player's own name and the like. Never written to disk.
        self.votes = {}
        self.open()

    @property
    def ready(self):
        return self.db is not None

    def open(self):
        """Use the library if it is there and whole."""
        path = self.folder/NAME
        if self.db is not None or not path.is_file():
            return self.ready
        db = None
        try:
            db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, check_same_thread=False)
            if db.execute('PRAGMA user_version').fetchone()[0] != 2:
                raise sqlite3.DatabaseError('older layout')
            db.execute('PRAGMA mmap_size=67108864')
            self.folk = dict(db.execute('SELECT name,gender FROM people'))
            self.db = db
        except sqlite3.Error:
            if db:
                db.close()
        return self.ready

    def install(self, notify=lambda text, fraction=None: None, local=None):
        install(self.folder, notify, local)
        self.open()

    def close(self):
        with self.lock:
            if self.db:
                self.db.close()
                self.db = None

    def ask(self, query, values=()):
        with self.lock:
            if self.db is None:
                return []
            try:
                return self.db.execute(query, values).fetchall()
            except sqlite3.Error:
                return []

    def gender(self, name):
        return self.folk.get(' '.join(words(name))) if name else None

    def fill(self, line):
        """Put known names into a line. Unknown ones stay as they are."""
        return VARIABLE.sub(lambda m: self.known.get(m[1], m[0]) if m[1] in LASTING else m[0], line)

    def learn(self, line, visible):
        """Find out what the game put in place of ${PLAYER} and the like."""
        for m in VARIABLE.finditer(line):
            if m[1] not in LASTING:
                continue
            before, after = re.findall(r'\w+', line[:m.start()])[-2:], re.findall(r'\w+', line[m.end():])[:2]
            if len(before)+len(after) < 2 or '$' in line[max(0, m.start()-12):m.start()]:
                continue
            pattern = r'\W+'.join([*map(re.escape, before), r"([^\W\d_]{2,24}(?:[-’'][^\W\d_]+)?)", *map(re.escape, after)])
            found = {f.casefold(): f for f in re.findall(pattern, visible, re.I)}
            if len(found) == 1:
                # Believed once two readings agree, so that one misread letter cannot stick.
                votes = self.votes.setdefault(m[1], Counter())
                votes[next(iter(found.values()))] += 1
                value, count = votes.most_common(1)[0]
                if count > 1:
                    self.known[m[1]] = value

    def match(self, visible):
        """Recognise a passage. Never completes a partial page and never guesses a speaker."""
        query = words(visible)
        if len(query) < 7 or len(visible) < 38 or not self.ready:
            return Hit(visible)
        same = self.ask('SELECT id,line,npc FROM lines WHERE print=? LIMIT 9', (fingerprint(query),))
        speakers = {npc for *_, npc in same if npc}
        if same:
            number, line, npc = max(same, key=lambda row: bool(row[2]))
            return Hit(line, npc if len(speakers) < 2 else '', number)      # Several people may say the same.
        # Several ordered word pairs survive misreadings and changes in the player's name.
        pairs = [query[i:i+2] for i in range(len(query)-1)]
        terms = sorted(pairs, key=lambda p: -sum(map(len, p)))[:9]
        hits = self.ask('SELECT id,line,npc FROM (SELECT rowid AS n, rank AS r FROM pages WHERE pages MATCH ? '
                        'ORDER BY rank LIMIT 21) JOIN lines ON id=n ORDER BY r', (' OR '.join('"'+' '.join(p)+'"' for p in terms),))
        ranked = []
        bag = set(query)
        for number, line, npc in hits:
            ref = words(self.fill(line))
            if len(ref) < .82*len(query) or len(bag & set(ref)) < .6*len(bag):
                continue
            blocks = SequenceMatcher(None, query, ref, autojunk=False).get_matching_blocks()[:-1]
            if not blocks:
                continue
            span = blocks[-1].b+blocks[-1].size-blocks[0].b
            score = sum(b.size for b in blocks)/max(len(query), span)
            if score >= .82:
                ranked.append((score, number, line, npc))
        if not ranked or len(ranked) == 21:
            return Hit(visible)
        score = max(ranked)[0]
        near = [row for row in ranked if score-row[0] < .055]
        speakers = {npc for *_, npc in near if npc}
        if score < .88:
            return Hit(visible)
        _, number, line, _ = max(near, key=lambda row: (bool(row[3]), row[0]))
        npc = next(iter(speakers), '') if len(speakers) < 2 else ''
        if len({text for _, _, text, _ in near}) > 1:
            return Hit(visible, npc, max(near)[1] if score > .97 else 0)
        self.learn(line, visible)
        line = self.fill(line)
        # An unknown variable or a missing tail keeps what was seen.
        ref = words(line)
        if (not re.search(r'[{}\[\]<>|$@\\]', line) and len(ref) == len(query) and score >= .92
                and SequenceMatcher(None, ' '.join(query), ' '.join(ref), autojunk=False).ratio() >= .975):
            return Hit(line, npc, number)
        return Hit(visible, npc, number)

    def ahead(self, number, limit=7):
        """Lines likely to be seen after this one, soonest first, as (text, speaker)."""
        found, here = [], self.ask('SELECT quest,min(pos) FROM steps WHERE line=? GROUP BY quest LIMIT 4', (number,))
        for quest, pos in here:
            found += self.ask('SELECT line FROM steps WHERE quest=? AND pos>? ORDER BY pos LIMIT ?', (quest, pos, limit))
        for quest, _ in here:
            found += self.ask('SELECT line FROM steps WHERE pos=0 AND quest IN (SELECT next FROM follows WHERE quest=?) LIMIT 3',
                              (quest,))
        result = []
        for n in dict.fromkeys(row[0] for row in found):
            if n != number and len(result) < limit:
                (line, npc), = self.ask('SELECT line,npc FROM lines WHERE id=?', (n,))
                result.append((self.fill(line), npc))
        return result
