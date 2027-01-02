"""Finds dialogue among words on screen. No image, text or speaker goes into the layout store."""
from dataclasses import dataclass
from difflib import SequenceMatcher
from statistics import median
import json
import re
from health import replace_json

from dialogue import clean, speaker_name, CONTROL
import quest_index

PRIVATE = re.compile(r'@|https?://|\b(?:password|account name|username|private message|whispers?|tells you|kinship chat|credit card|login|log in|sign in|billing|email address|enter code)\b', re.I)
CHAT = re.compile(r"\byou (?:tell|whisper(?: to)?|reply to) (?!me\b|us\b|him\b|her\b|them\b)[^\W\d_]+\s*[:,]|\bto [^\W\d_]{2,24}\s*:"
                  r'|\[.{1,28}\]|\]\s*[^\W\d_]{2,24}(?: [^\W\d_]{2,24})?\s*:|^\w{2,24}\s*:|\b(?:says|tells|shouts|chat channel|world chat)\b\s*[:,]', re.I)
BLOCK = re.compile(r'\b(?:backpacks?|inventory|bags? ?\d|item level|durability|armou?r value|binds? (?:on|to)|bound to|sell value|minimum level|requires level|damage per second|auction house|wallet|mailbox|quest log|crafting panel|vendor|key mapping|options|settings|graphics|audio options|interface settings|logout|log out|quit game|character panel|equipment|vault|lotro store|buyback|trade request|delete item|fellowship invitation|invite to|confirm purchase|auctioneer)\b|[+]\d+|\d+ ?/ ?\d+', re.I)
META = re.compile(r'^(?:quest level|quest type|type\s*:|level\s*[:\d]|(?:next |quest )?objectives?\b|(?:quest )?rewards?\s*:?$|choose (?:one|a reward)|select a reward|bestow quest|completing this quest will|this is a repeatable|you have (?:already |never )?completed|you will receive|requires?:|quest available|bonus objective|(?:accept|decline|finish|continue|cancel|back|close|complete|next|leave)(?: now| quest)?$)', re.I)
BUTTON = re.compile(r'^(?:accept|decline|finish|continue|complete|bestow)(?: now| quest)?$', re.I)
SIDE = re.compile(r'^(?:next|quest) objectives?\b', re.I)
# Windows often reads the colon after a label as a full stop.
NAME = re.compile(r'^(?:(?:NPC|speaker|talking to)\s*:|NPC\s*[.;,])\s*(.+)$', re.I)
LABELS = ('quest', 'uncertain', 'ignore')


@dataclass
class Row:
    text: str
    x: int
    y: int
    r: int
    b: int


@dataclass
class Scene:
    text: str
    npc: str
    category: str
    layout: dict
    source: str = ''
    line: int = 0       # Its place in the quest library, or 0.
    named: bool = False # The name stood in the window or comes from the library.
    more: bool = False  # It goes on from what was read before.


def rows(boxes):
    # Windows occasionally combines different columns into one OCR line.
    bands = []
    for word in sorted(boxes, key=lambda w: w[2]+w[4]):
        s, x, y, r, b = word
        if not s.strip() or r <= x or b <= y:
            continue
        if not bands or abs(bands[-1][0][2]+bands[-1][0][4]-y-b) > max(7, (b-y)*.95):
            bands.append([])
        bands[-1].append(word)
    result = []
    for band in bands:
        last = None
        h = median(w[4]-w[2] for w in band)
        for s, x, y, r, b in sorted(band, key=lambda w:w[1]):
            if last is None or x-last.r > 1.65*h:
                last = Row(s, x, y, r, b)
                result.append(last)
            else:
                last.text += ' '+s
                last.r = max(last.r,r)
                last.y, last.b = min(last.y,y), max(last.b,b)
    return result


def title(s):
    return ' '.join(re.findall('[a-z]+', s.lower())).strip()


def prose(s):
    return (len(re.findall(r'[^\W\d_]{2,}', s)) >= 3 and not META.match(s)
            and not NAME.match(s) and not BLOCK.search(s) and not CHAT.search(s)
            and not re.search(r'[=|%]|^\d|^[•*+]', s)
            and (bool(re.search(r"""[.!?,…'‘’“”"]""", s)) or any(
                w.islower() and len(w) > 2 for w in s.split()[1:])))


def detect(boxes, size, target='', lookup=None):
    width, height = size
    lines = rows(boxes)
    if not lines or any(PRIVATE.search(a.text) or re.match(r'^(knowledgebase|contact support|my tickets|report a bug)$',a.text,re.I) for a in lines):
        return None
    h = max(6, median(a.b-a.y for a in lines))
    buttons = [a for a in lines if BUTTON.match(title(a.text))]
    sides = [a for a in lines if SIDE.match(title(a.text))]
    levels = [a for a in lines if re.match(r'q[uwv]est leve[lie]', title(a.text))]
    rewards = [a for a in lines if re.match(r'^(quest )?rewards?$', title(a.text))]
    # An isolated OK is never sufficient. Require quoted speech, a title,
    # a centred button below the text and no nearby interface/chat hazard.
    ok = [a for a in lines if title(a.text) in ('ok','okay')]
    blocked = [a for a in lines if BLOCK.search(a.text)]
    hazards = blocked + [a for a in lines if CHAT.search(a.text) and not NAME.match(a.text) and not META.match(a.text)]
    candidates = []
    for start in lines:
        if not prose(start.text):
            continue
        x, y = start.x, start.y
        # A nearby right-hand objective header defines the physical column boundary.
        side = next((a for a in sides if 7*h < a.x-x < 43*h and -3*h < y-a.y < 8*h), None)
        right = side.x-h if side else x+40*h
        # A title can line up with the prose, but sits above the opposite column's heading.
        if (side and y < side.y-h and not re.search(r'[.!?,…:]', start.text)
                and any(a.y>y and abs(a.y-side.y)<2*h and abs(a.x-x)<2*h and prose(a.text)
                        for a in lines) and all(w.istitle() or w.isupper() or w.lower() in
                        {'a','an','the','of','to','for','at','in','on','and'} for w in start.text.split())):
            continue
        if start.r > right:
            continue
        def column(strict):
            group = [start]
            for a in lines:
                if a.y < group[-1].b-h*.25 or abs(a.x-x) > 1.9*h:
                    continue
                if a.y-group[-1].b > 3.3*h or a.r > right:
                    break
                if CONTROL.fullmatch(a.text) or re.match('^this is a repeat',a.text,re.I) or META.search(a.text) or NAME.match(a.text):
                    break
                if not re.search(r'[a-zA-Z]',a.text):
                    break
                if strict and (BLOCK.search(a.text) or CHAT.search(a.text) or re.search(r'[=|%]|^\d|^[•*+]', a.text)):
                    break
                group.append(a)
            return group
        group = column(True)
        known = False
        if lookup and (side or buttons):
            # A quest may well speak of vaults and whispers. The library knows better than a list of words.
            whole = column(False)
            if len(whole) > len(group) and lookup(clean('\n'.join(a.text for a in whole))).pure:
                group, known = whole, True
        end = group[-1].b
        nearby = [a for a in buttons if x-4*h < a.x < x+44*h and end-h < a.y < y+54*h]
        level = any(x-3*h < a.x < x+30*h and 0 < y-a.y < 10*h for a in levels)
        if side and any(abs(a.x-side.x)<4*h and 0<a.y-side.y<32*h for a in rewards):
            level = True
        quoted = bool(re.match(r"""^[‘’'“"]""",start.text))
        confirm = [a for a in ok if x+3*h<a.x<x+50*h and end<a.y<y+70*h]
        headings = [a for a in lines if x+4*h<a.x<x+48*h and h<y-a.y<9*h
                    and len(a.text.split())>=2 and not BLOCK.search(a.text)
                    and not re.search(r"(?i)\b(?:says|whispers|tells|chat|shouts)\b",a.text)
                    and (not CHAT.search(a.text) or re.match(r"(?i)^crafting\s*:",a.text))]
        reminder = bool(quoted and confirm and headings)
        if reminder:
            nearby = confirm
        excluded = not known and any(x-3*h < a.x < right and y-9*h < a.y < end+7*h
                       for a in hazards if not (reminder and a in headings))
        if excluded:
            continue
        text = clean('\n'.join(a.text for a in group))
        if len(text.split()) < 4 or len(text)>3000 or not re.search(r'[a-z]{2}', text):
            continue
        above = [a for a in lines if 0 < y-a.y < 5*h and x-2*h <= a.x < right and a.r <= right]
        name = next((speaker_name(m[1]) for a in reversed(above) if (m:=NAME.match(a.text))), '')
        if not name and len(above) >= 2 and not levels:
            # Two distinct headings, e.g. a title followed by the speaker.
            s = above[-1].text
            if not META.match(s) and not re.search(r'[.!?]', s) and len(s.split()) <= 3 and s.istitle():
                name = speaker_name(s)
        flags = [bool(side),level,bool(nearby),len(nearby)>=2,bool(name)]
        if reminder:
            flags[1] = True
        score = (9*bool(side) + 5*level + 3*min(2,len(nearby)) + 3*bool(name)
                 + min(8,len(group)) + min(3,len(text)/140) + bool(re.search('[.!?]',text)))
        candidates.append((score,group,flags,text,name,nearby,side))
    def rect(a):
        return [round(n*1000/d) for n,d in zip((a.x,a.y,a.r,a.b),(width,height,width,height))]
    def layout(group, flags, markers, veto):
        return dict(rows=[rect(a) for a in group[:36]], marks=[rect(a) for a in markers[:5]],
                    cues=list(map(int,flags)), veto=int(veto), scale=round(1000*h/height),
                    aspect=round(width*100/height))
    if candidates:
        _,group,flags,text,name,nearby,side = max(candidates, key=lambda c:c[0])
        hit = lookup(text) if lookup and (any(flags) or target) else quest_index.Hit(text)
        if hit.mixed:
            return None
        speaker = speaker_name(hit.npc)
        side_on, level, button, pair, named = flags
        strong = (side_on and (button or level) or button and level
                  or named and button and len(group)>1)
        if strong or speaker or side_on or level or named or button or (len(group)>=2 and not blocked):
            shape = layout(group,flags,nearby+([side] if side else []),False)
            source = 'reference' if speaker else 'controls' if strong else 'candidate'
            if (not any(flags) and not blocked and len(group)>=2 and len(text.split())>=6
                    and re.match(r"""^[‘’'“"]""",text) and re.search(r"""[.!?][‘’'”"]?$""",text)):
                # A quote alone permits correction, never automatic approval.
                source = 'quotation'
            return Scene(hit.text, speaker or name or speaker_name(target),
                         'quest' if speaker or strong else 'uncertain',shape,source,hit.line,bool(speaker or name))
    if blocked:
        a = blocked[0]
        group = [v for v in lines if abs(v.x-a.x)<12*h and abs(v.y-a.y)<18*h]
        return Scene('','','ignore',layout(group,[0]*5,blocked,True),'interface')
    return None


def distance(a,b):
    if a['veto'] != b['veto'] or abs(a['aspect']-b['aspect'])>10:
        return 99
    x,y = a['rows'][0][:2]
    u,v = b['rows'][0][:2]
    return (abs(x-u)+abs(y-v)+4*abs(a['scale']-b['scale'])+
            18*sum(m!=n for m,n in zip(a['cues'],b['cues']))+
            min(15,abs(len(a['rows'])-len(b['rows']))*3))


def valid_item(item):
    if not isinstance(item,dict) or set(item)!={'layout','label','source','manual'}:
        return False
    data = item['layout']
    if (item['label'] not in LABELS or type(item['manual'])!=bool or
        item['source'] not in ('reference','candidate','controls','interface','quotation') or
        not isinstance(data,dict) or set(data)!={'rows','marks','cues','veto','scale','aspect'}):
        return False
    binary = lambda x: type(x)==int and x in (0,1)
    if not (binary(data['veto']) and isinstance(data['cues'],list) and
            len(data['cues'])==5 and all(map(binary,data['cues']))):
        return False
    if any(type(data[k])!=int or not 0<data[k]<=10000 for k in ('aspect','scale')):
        return False
    for field,low,high in [('rows',1,36),('marks',0,5)]:
        rects = data[field]
        if not isinstance(rects,list) or not low<=len(rects)<=high:
            return False
        for rect in rects:
            if not isinstance(rect,list) or len(rect)!=4 or not all(type(n)==int and -100<n<1100 for n in rect):
                return False
    return True


def continuation(before, text):
    """The part of a scrolled or grown page that has not been read yet."""
    a, b = (t.split() for t in (before, text))
    x, y = ([''.join(shapes(w)) for w in t] for t in (a, b))
    for drop in range(3):       # The last words of a page are often cut in half.
        head = x[:len(x)-drop]
        for overlap in range(min(len(head), len(y)), 7, -1):
            odd = []
            for pair in zip(head[-overlap:], y):
                if pair[0] != pair[1]:
                    odd.append(pair)
                    if len(odd) > max(1, overlap//10):
                        break
            else:       # A misread letter here and there does not count.
                if all(SequenceMatcher(None, *pair, autojunk=False).ratio() >= .6 for pair in odd):
                    return ' '.join(b[overlap:])
    return text


class Memory:
    """Bounded nearest-neighbour model. Explicit corrections outrank inferred labels."""
    def __init__(self,path):
        self.path = path
        if path.exists() and path.stat().st_size>2_000_000:
            raise ValueError('Invalid layout file size')
        self.items = json.loads(path.read_text('utf8')) if path.exists() else []
        if not isinstance(self.items,list) or len(self.items)>510 or not all(map(valid_item,self.items)):
            raise ValueError('Invalid layout data')

    def decide(self, scene):
        if scene.layout['veto']:
            return False
        cues = scene.layout['cues']
        if scene.source=='quotation':
            # Only the most recent close, explicit match can authorize unmarked text.
            for e in reversed(self.items):
                if e['manual'] and e['source']=='quotation' and distance(scene.layout,e['layout'])<=10:
                    return e['label']=='quest'
            return False
        matches = sorted((distance(scene.layout,e['layout']),-i,e['label'])
                          for i,e in enumerate(self.items) if e['manual'] and e['source']!='quotation')
        if matches and matches[0][0] <= 34:
            return matches[0][2]=='quest' and bool(any(cues) or scene.source=='reference')
        if scene.category=='quest':
            return True
        # Confirmed reference hits teach the location of partly obscured controls.
        return bool(any(cues[:2]) and sum(
            e['label']=='quest' and e['source']=='reference' and distance(scene.layout,e['layout']) <= 42
            for e in self.items) >= 3)

    def add(self, scene, label=None, replace=None):
        items = self.items.copy()
        if replace is not None:
            items.pop(replace)
        if label=='quest' and not any(scene.layout['cues']) and scene.source not in ('reference','quotation'):
            return False
        if scene.layout['veto'] and label=='quest':
            return False
        prediction = label or scene.category
        item = dict(layout=scene.layout,label=prediction,source=scene.source,manual=bool(label))
        if not valid_item(item):
            return False
        for i,e in enumerate(items):
            a,b = e['layout'],scene.layout
            if (distance(a,b)<=10 and len(a['rows'])==len(b['rows']) and
                all(abs(m-n)<=5 for row,other in zip(a['rows'],b['rows']) for m,n in zip(row,other))):
                if label or (not e['manual'] and scene.source=='reference' and e['source']!='reference'):
                    items.pop(i)
                    break
                return False
        same = [i for i,e in enumerate(items) if e['label']==prediction and e['manual']==bool(label)]
        if len(same)>= (50 if label else 120):
            items.pop(same[0])
        items.append(item)
        self.commit(items)
        return True

    def delete(self,index):
        items = self.items.copy()
        items.pop(index)
        self.commit(items)

    def commit(self,items):
        replace_json(self.path,items,verify=True)
        self.items = items


LIKE = str.maketrans('ltfj1eco0yuvhrnzs5gq9', 'iiiiioooouuunnnsssggg')


def shapes(text):
    """The words with one letter for all that look much like it, so that "to" and "fo" are the same."""
    return [w.translate(LIKE) for w in quest_index.words(text)]


def near(a,b):
    """True when two word lists differ only by recognition noise, not by wording."""
    if a==b:
        return True
    if min(len(a),len(b))<5:
        return False
    changes = 0
    for kind,i,j,k,l in SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if kind=='equal':
            continue
        x,y = ''.join(a[i:j]),''.join(b[k:l])
        if not x or not y:
            if len(x or y)>1:
                return False
        elif SequenceMatcher(None,x,y,autojunk=False).ratio()<.6:
            return False
        changes += 1
    return changes<=max(1,len(a)//10)


# What a digit inside a word may have been, the likeliest first.
LOOKS = {'0': 'oO', '1': 'il', '2': 'zZ', '3': 'sE', '4': 'A', '5': 'sS', '6': 'bG', '7': 'VTY', '8': 'Bg', '9': 'g'}


def mixed(word):
    """Letters and digits in one word, other than 2nd or 20s."""
    bare = re.sub(r"[^\w'’-]|_", '', word)
    return bool(re.search(r'\d', bare) and re.search(r'[^\W\d_]', bare) and not re.fullmatch(r"\d+(?:st|nd|rd|th|x)|\d\d+s", bare, re.I))


def odd(word, knows):
    """Probably misread: no quest and no name holds such a word. Each part of a word like gate-house counts."""
    return mixed(word) or any(len(p) > 3 and p.isalpha() and not knows(p) for p in re.findall(r"\w+", re.sub(r"['’]", '', word)))


def unlike(word, knows):
    """A word that nobody knows, with one letter put right that looks much like another. Names are left alone."""
    for group in ('il', 'ce'):      # Only what is misread all the time. More would change good words.
        for n, letter in enumerate(word):
            if letter in group:
                for other in group:
                    if other != letter and knows(word[:n]+other+word[n+1:]):
                        return word[:n]+other+word[n+1:]
    return word


def mend(first, second, factor, knows):
    """Words of a page, with the odd ones taken from a second reading at another size when that makes more sense.

    first and second are (word, left, top, right, bottom), the second in pixels that are factor times as many.
    """
    result = []
    for word, x, y, r, b in first:
        if odd(word, knows):
            cx, cy = (x+r)/2*factor, (y+b)/2*factor
            other = next((w for w, l, t, e, u in second if l <= cx <= e and t <= cy <= u), '')
            # Not half a word, where the other reading has seen two.
            if other and len(other) >= len(word)-2 and not mixed(other) and (mixed(word) or not odd(other, knows)) and SequenceMatcher(
                    None, word.casefold(), other.casefold(), autojunk=False).ratio() >= .5:
                word = other
            if mixed(word):
                def swap(match):
                    return next((c for c in LOOKS[match[0]] if knows(word[:match.start()]+c+word[match.end():])), LOOKS[match[0]][0])
                word = re.sub(r'(?<=[^\W\d_])\d|\d(?=[^\W\d_])', swap, word)
            elif word[:1].islower() and odd(word, knows):
                word = unlike(word, knows)
        result.append((word, x, y, r, b))
    return result


def overlap(text, known):
    """How many of the words are also in the known ones, whatever their order, from 0 to 1. Short words say nothing."""
    bag = [w for w in quest_index.words(text) if len(w) > 3]
    return sum(w in known for w in bag)/len(bag) if bag else 1.


def part(a, b):
    """The words a are a piece of b, as an imperfect reader sees it: a word dropped here, another misread there.

    With letters of another size less of a page is in view, and other words of it are misread.
    """
    if len(a) < 8:
        return False
    steps = SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    if steps and steps[0][0] == 'insert':       # What b has before and after the piece does not matter.
        steps = steps[1:]
    if steps and steps[-1][0] == 'insert':
        steps = steps[:-1]
    changes, more = 0, 0
    for kind, i, j, k, l in steps:
        if kind == 'equal':
            continue
        changes += max(j-i, l-k)
        if kind == 'replace':
            l = min(l, k+j-i) if j == len(a) else l     # The last word in view, and nothing of what follows it.
            if SequenceMatcher(None, ''.join(a[i:j]), ''.join(b[k:l]), autojunk=False).ratio() < .6:
                return False
            changes -= max(0, max(j-i, l-k)-(j-i))
        elif kind == 'delete':      # A word that b does not have is new, unless b may have been misread in a long text.
            more += j-i
            if j == len(a) or j-i > 1 or more > len(a)//20:
                return False
        elif l-k > 2:
            return False
    return changes <= max(2, len(a)//7)


def shared(text, other):
    """How much of the other text is still there, word for word and in order, from 0 to 1."""
    a, b = quest_index.words(text), quest_index.words(other)
    blocks = SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    return sum(m.size for m in blocks if m.size > 2)/max(1, len(b))


def echoes(text, other):
    """The same passage again, or a piece of it, whatever the speaker was taken to be."""
    if not text or not other:
        return False
    a, b = shapes(text), shapes(other)
    bag = set(a)
    if len(bag & set(b)) < .6*len(bag):
        return False
    return near(a, b) or len(a) >= 5 and ' '+' '.join(a)+' ' in ' '+' '.join(b)+' ' or part(a, b)


def another(name, other):
    """Two names that are both known and do not look like misreadings of each other."""
    a, b = (' '.join(quest_index.words(n)) for n in (name, other))
    return bool(a and b) and SequenceMatcher(None, a, b, autojunk=False).ratio() < .6


class Heard:
    """What was read lately, so that nothing is said twice.

    A passage counts as known until it has been out of sight for a while. Hovering
    over a reward or glancing at another window must not start it again.
    """
    KEEP = 30

    def __init__(self):
        self.items = []     # [last seen, text, speaker], most recent last.

    def find(self, text, now, npc=''):
        """Give a name only when it is certain and the old text has left the screen."""
        self.items = [i for i in self.items if now-i[0] < self.KEEP]
        found = next((i for i in reversed(self.items) if echoes(text, i[1]) and not another(npc, i[2])), None)
        if found:
            found[0] = now
        return found

    def forget(self, text, now):
        """Somebody asks for this passage again, by opening it once more."""
        # More of it may be in view than the last time, or less.
        self.items = [i for i in self.items if not echoes(text, i[1]) and not echoes(i[1], text)]

    def still(self, now):
        """The passage read last is still on screen."""
        if self.items and now-self.items[-1][0] < self.KEEP:
            self.items[-1][0] = now

    def rest(self, seconds):
        """Nobody could see the page for so long, which says nothing about it."""
        for item in self.items:
            item[0] += seconds

    def fresh(self, text, npc, now, apart=False):
        """Remember a passage and return the part of it that is new."""
        last = self.items[-1] if self.items else None
        if last and not apart and last[2] == npc and now-last[0] < self.KEEP:
            rest = continuation(last[1], text)
            if rest != text:
                last[0], last[1] = now, (last[1]+' '+rest).strip()
                return rest
        self.items = [*self.items[-5:], [now, text, npc]]
        return text


class Motion:
    """Notices when something new has appeared in the game and come to rest.

    While the world moves, nothing in it is ever still. A window that opens is.
    So the slow reading of the whole screen is saved for moments that deserve it.
    """
    STEP, TILE = 8, 6

    def __init__(self):
        self.before = self.read = None

    def sample(self, view):
        return view[self.STEP//2::self.STEP, self.STEP//2::self.STEP, 1].astype('int16')

    def tiles(self, flags):
        n = self.TILE
        h, w = (v//n*n for v in flags.shape)
        return flags[:h, :w].reshape(h//n, n, w//n, n).mean(axis=(1, 3))

    def settled(self, view):
        """True when a sizeable area is at rest and differs from what was read last."""
        now = self.sample(view)
        before, self.before = self.before, now
        if before is None or before.shape != now.shape:
            self.read = None
            return False
        still = self.tiles(abs(now-before) > 7) < .05
        new = still if self.read is None else still & (self.tiles(abs(now-self.read) > 14) > .1)
        # A block of 4 by 3 tiles in one piece. Scattered ones are flat scenery that happens to match.
        new = new[:-2] & new[1:-1] & new[2:]
        return bool((new[:, :-3] & new[:, 1:-2] & new[:, 2:-1] & new[:, 3:]).any())

    def changed(self):
        """Anything at all differs from what was read last."""
        return self.read is None or self.before is not None and (
            self.before.shape != self.read.shape or float((abs(self.before-self.read) > 14).mean()) > .002)

    def done(self):
        self.read = self.before
