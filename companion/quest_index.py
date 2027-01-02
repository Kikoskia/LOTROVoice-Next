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
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET

SOURCE = 'https://raw.githubusercontent.com/LotroCompanion/lotro-data/b843503d2f66153d7a20493a2e45c0e8b94f8556/lore/'
FILES = [('quests.xml', 35055123, 'd546c429c2cea2483053a824d2d07ca5f798a5abe060bab758310358235a3b81'),
         ('labels/en/quests.xml', 39869197, '7bc83e385259a187e56276a373e8d260eae1c627fae43d99a42e33d4e38c5b73'),
         ('NPCs.xml', 1082370, '661880521d1fc37bbb5acbdfa6eade6d0d8e28d81f98c3766deef19ecc688477')]
NAME = 'quests-3.db'        # Raise the number when the layout changes.
OLDER = 'quests-2.db'       # Still good for recognition until the new one is there.
VARIABLE = re.compile(r'\$\{(\w+)\}')
RUN = 4             # Foreign words in a row that are more than a smudge or another name.
LASTING = {'PLAYER', 'CLASS', 'RACE'}   # The same in every line, unlike a count of wolves.


class Hit(NamedTuple):
    text: str           # What was seen, repaired when the library is certain.
    npc: str = ''
    line: int = 0       # Its place in the library, or 0.
    pure: bool = False  # Nothing in the text comes from anywhere but this line.
    mixed: bool = False # It holds this line, and something foreign that could not be taken out.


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
    """The words without case, apostrophes and accents. The text reader seldom sees the accents."""
    if not text.isascii():
        text = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))
    return re.findall(r'\w+', text.casefold().replace('’', '').replace("'", ''))


def tidy(text):
    """Dialogue as it appears on screen, without the markup of the data files."""
    return ' '.join(re.sub(r'<[^>]*>', '', text).replace('\\q', '"').replace('\\n', ' ').split())


def fingerprint(tokens):
    return int.from_bytes(hashlib.blake2b(' '.join(tokens).encode(), digest_size=7).digest(), 'big')


def strangers(seen, line, anchors=(1, 3)):
    """Where the seen words hold something that is not a misreading of the line, as (start, end).

    A chat window over a quest adds words or replaces them by others. One odd word is
    a name or a smudge. Two or more that look like nothing in the line are not its own.
    """
    found = set()
    blocks = SequenceMatcher(None, seen, line, autojunk=False).get_matching_blocks()
    # Small words like "the" agree by chance and would hide what lies between them, so look with and without
    # them: anchors are the numbers of words in a row that count as agreement.
    for least in anchors:
        a = c = 0
        for block in blocks:
            if least <= block.size or block.a == len(seen):
                x, y = ''.join(seen[a:block.a]), ''.join(line[c:block.b])
                if block.a-a >= 2 and SequenceMatcher(None, x, y, autojunk=False).ratio() < .6:
                    found.add((a, block.a))
                a, c = block.a+block.size, block.b+block.size
    return sorted(found)


def excerpt(line, first, last):
    """The words of a line from one position to another, with their punctuation."""
    spots = list(re.finditer(r"\w+(?:['’]\w*)*", line))
    if len(spots) != len(words(line)):      # Counted differently. Rather the whole than a wrong piece.
        return line
    start = 0 if first == 0 else spots[first].start()
    end = len(line) if last >= len(spots)-1 else spots[last+1].start()
    return line[start:end].strip()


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
    """Yield (quest id, [(line, speaker), ...] in the order of play, next ids, earlier ids, level, places)."""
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
               [int(q.get('id')) for q in el.iter('prerequisite')], int(el.get('level') or 0),
               # Maps are large areas. Without one, the name of the region in the quest log has to do.
               {int(m.get('mapId')) for m in el.iter('map') if m.get('mapId')} or {-int(el.get('category') or 0)})
        el.clear()


def build(path, records, folk=()):
    """records are the rows of quests(). Returns the number of searchable lines."""
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
            CREATE TABLE lines(id INTEGER PRIMARY KEY, line TEXT, npc TEXT, print INTEGER);
            CREATE VIRTUAL TABLE pages USING fts5(tokens, content='');
            CREATE TABLE steps(quest INTEGER, pos INTEGER, line INTEGER);
            CREATE TABLE follows(quest INTEGER, next INTEGER);
            CREATE TABLE quests(quest INTEGER PRIMARY KEY, level INTEGER);
            CREATE TABLE places(quest INTEGER, place INTEGER);
            CREATE TABLE people(name TEXT PRIMARY KEY, gender TEXT);''')
        ids, count = {}, 0
        for quest, said, after, before, *where in records:
            level, places = where or (0, ())
            db.execute('INSERT OR REPLACE INTO quests VALUES(?,?)', (quest, level))
            db.executemany('INSERT INTO places VALUES(?,?)', ((quest, place) for place in places))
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
                         'CREATE INDEX by_follow ON follows(quest); CREATE INDEX by_print ON lines(print); '
                         'CREATE INDEX by_place ON places(place); CREATE INDEX by_level ON quests(level); PRAGMA user_version=3;')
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
    return count


class Library:
    """Safe to ask from any thread. Without the data every answer is 'unknown'."""
    def __init__(self, folder):
        self.folder = Path(folder)
        self.lock = threading.Lock()
        self.db = None
        self.complete = False   # False with the library of an earlier version, which lacks levels and places.
        self.folk = {}
        self.known = {}         # The player's own name and the like. Never written to disk.
        self.votes = {}
        self.open()

    @property
    def ready(self):
        return self.db is not None

    def open(self):
        """Use the library if it is there and whole."""
        for name, version in ((NAME, 3), (OLDER, 2)):
            path, db = self.folder/name, None
            if self.db is not None or not path.is_file():
                continue
            try:
                db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, check_same_thread=False)
                if db.execute('PRAGMA user_version').fetchone()[0] != version:
                    raise sqlite3.DatabaseError('another layout')
                db.execute('PRAGMA mmap_size=67108864')
                self.folk = dict(db.execute('SELECT name,gender FROM people'))
                self.db, self.complete = db, name == NAME
            except sqlite3.Error:
                if db:
                    db.close()
        return self.ready

    def install(self, notify=lambda text, fraction=None: None, local=None):
        install(self.folder, notify, local)
        self.close()
        self.open()
        if self.complete:       # Nothing holds the older files open any more.
            for name in (OLDER, 'reference.db'):
                with suppress(OSError):
                    (self.folder/name).unlink(missing_ok=True)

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
        exact = self.ask('SELECT id,line,npc FROM lines WHERE print=? LIMIT 9', (fingerprint(query),))
        speakers = {npc for *_, npc in exact if npc}
        if exact:
            number, line, npc = max(exact, key=lambda row: bool(row[2]))
            return Hit(line, npc if len(speakers) < 2 else '', number, True)        # Several people may say the same.
        # Several ordered word pairs survive misreadings and changes in the player's name.
        pairs = [query[i:i+2] for i in range(len(query)-1)]
        terms = sorted(pairs, key=lambda p: -sum(map(len, p)))[:9]
        hits = self.ask('SELECT id,line,npc FROM (SELECT rowid AS n, rank AS r FROM pages WHERE pages MATCH ? '
                        'ORDER BY rank LIMIT 21) JOIN lines ON id=n ORDER BY r', (' OR '.join('"'+' '.join(p)+'"' for p in terms),))
        ranked, covered = [], False
        bag = set(query)
        for number, line, npc in hits:
            ref = words(self.fill(line))
            if len(bag & set(ref)) < .5*len(bag):
                continue
            blocks = SequenceMatcher(None, query, ref, autojunk=False).get_matching_blocks()[:-1]
            if not blocks:
                continue
            span = blocks[-1].b+blocks[-1].size-blocks[0].b
            same = sum(b.size for b in blocks)
            score = same/max(len(query), span)
            # Most of a known line with a whole piece of something else in it: a window lies over the quest.
            covered = covered or same >= .6*len(query) and any(b-a >= RUN for a, b in strangers(query, ref, (1,)))
            if score >= .82:
                ranked.append((score, number, line, npc))
        if not ranked or len(ranked) == 21:
            return Hit(visible, mixed=covered and not ranked)
        score = max(ranked)[0]
        near = [row for row in ranked if score-row[0] < .055]
        speakers = {npc for *_, npc in near if npc}
        if score < .88:
            return Hit(visible, mixed=covered)
        _, number, line, _ = max(near, key=lambda row: (bool(row[3]), row[0]))
        npc = next(iter(speakers), '') if len(speakers) < 2 else ''
        if len({text for _, _, text, _ in near}) > 1:
            _, number, line, _ = max(near)
            if score <= .97:
                return Hit(visible, npc)
            foreign = bool(strangers(query, words(self.fill(line))))
            return Hit(visible, npc, number, not foreign, foreign)
        self.learn(line, visible)
        line = self.fill(line)
        if strangers(query, words(line)):
            # Something else lies in the text. Say what the library has for this part, and only that.
            ref = words(line)
            blocks = SequenceMatcher(None, query, ref, autojunk=False).get_matching_blocks()[:-1]
            own = excerpt(line, blocks[0].b, blocks[-1].b+blocks[-1].size-1)
            if VARIABLE.search(own) or '{' in own:
                return Hit(visible, npc, number, mixed=True)
            return Hit(own, npc, number, True)
        # An unknown variable or a missing tail keeps what was seen.
        ref = words(line)
        if (not re.search(r'[{}\[\]<>|$@\\]', line) and len(ref) == len(query) and score >= .92
                and SequenceMatcher(None, ' '.join(query), ' '.join(ref), autojunk=False).ratio() >= .975):
            return Hit(line, npc, number, True)
        return Hit(visible, npc, number, True)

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

    def quests(self, number):
        """The quests that a line belongs to."""
        return [q for q, in self.ask('SELECT DISTINCT quest FROM steps WHERE line=? LIMIT 4', (number,))]

    def around(self, quests, limit=800, reach=3):
        """First lines of quests that someone who did these may meet next, the most likely first.

        Quests in the same places come before others of a similar level. Returns the level
        that was assumed and (quest, text, speaker) rows.
        """
        if not self.complete or not quests:
            return 0, []
        marks = ','.join('?'*len(quests))
        levels = sorted(n for n, in self.ask(f'SELECT level FROM quests WHERE level>0 AND quest IN ({marks})', quests))
        level = levels[len(levels)//2] if levels else 0
        rows = self.ask(f"""SELECT s.quest, l.line, l.npc FROM quests q JOIN steps s ON s.quest=q.quest AND s.pos=0
            JOIN lines l ON l.id=s.line LEFT JOIN (SELECT quest, count(*) AS n FROM places WHERE place IN
                (SELECT place FROM places WHERE quest IN ({marks})) GROUP BY quest) p ON p.quest=q.quest
            WHERE q.quest NOT IN ({marks}) AND (q.level BETWEEN ? AND ? OR p.n AND q.level<=0) AND length(l.line)>=38
            ORDER BY p.n IS NULL, abs(q.level-?), p.n DESC, s.quest LIMIT ?""",
                        (*quests, *quests, level-reach, level+reach, level, limit))
        return level, [(quest, self.fill(line), npc) for quest, line, npc in rows]
