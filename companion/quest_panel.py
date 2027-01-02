"""Find the default two-pane quest skin before OCR. No saved templates or pixels."""
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
import re
from statistics import median

import numpy as np

from dialogue import clean, speaker_name
import quest_index
import vision


@dataclass(frozen=True)
class Panel:
    """Rectangles as left, top, right, bottom."""
    body: tuple
    footer: tuple
    count: int
    covered: bool = False
    outer: tuple = (0, 0, 0, 0)
    cap: tuple = (0, 0, 0, 0)

    def moved(self, x, y):
        def shift(r):
            return r[0]+x, r[1]+y, r[2]+x, r[3]+y
        return replace(self, body=shift(self.body), footer=shift(self.footer), outer=shift(self.outer), cap=shift(self.cap))


@dataclass
class Page:
    """Dialogue on white, cut to the text and sized for the reader."""
    pixels: object      # Grey, or None when there is no text.
    ink: object         # True where there is lettering, for the whole body.
    origin: tuple       # Of the pixels, inside the body.
    scale: float
    lines: int
    letters: float = 0.     # Their height in the game, which changes when somebody picks another size. 0 with a single line.

    def box(self, body, word):
        """A word found on this page, in the coordinates of the body's owner."""
        text, x, y, r, b = word
        left, top = body[0]+self.origin[0], body[1]+self.origin[1]
        return text, left+x/self.scale, top+y/self.scale, left+r/self.scale, top+b/self.scale

    def same(self, other):
        """Nothing but noise differs."""
        if other is None or self.ink.shape != other.ink.shape:
            return False
        few = max(12, int(self.ink.sum())//200)
        if int((self.ink != other.ink).sum()) <= few:
            return True
        # Something that moves behind the window makes the edges of the letters a little thicker or thinner.
        return int((self.ink & ~grown(other.ink)).sum()+(other.ink & ~grown(self.ink)).sum()) <= few

    def altered(self, other):
        """This could be the other page with something lying over it.

        The first line stands unchanged and so does a good part of the rest. Text
        that only grew at the end is new. Two quests may begin alike, though, so
        the words have the last say.
        """
        if other is None or self.ink.shape != other.ink.shape:
            return False
        written = np.flatnonzero(other.ink.any(axis=1))
        hidden = int((other.ink & ~self.ink).sum())
        if not written.size or hidden <= max(12, int(other.ink.sum())//200):
            return False
        equal = (self.ink[written] != other.ink[written]).sum(axis=1) <= 1
        first = written < written[0]+10
        return bool(equal[first].all() and .3 <= equal.mean() < .999)


def runs(line, minimum=1):
    ends = np.flatnonzero(np.diff(np.r_[False, line, False])).reshape(-1, 2)
    return [(int(a), int(b)) for a, b in ends if b-a >= minimum]


def deep_blue(view):
    """The blue of title bars and buttons, about 20, 17, 154. Sky and water hold far more red and green."""
    half = view[:, :, 0] >> 1
    return (view[:, :, 0] > 78) & (view[:, :, 1] < half) & (view[:, :, 2] < half)


def locate(view):
    """Pair a blue cap with two vertical rails, inset column seam and blue footer.

    view holds rows of blue, green, red and a spare byte. Almost every look at the
    game ends after the first few lines, because there is no such cap.
    """
    h, w = view.shape[:2]
    step = max(1, min(w, 2880)//960)    # The game draws its windows at the same size on a wide screen.
    small = view[::step, ::step]
    blue = deep_blue(small)
    if not blue.any():
        return None
    minimum = max(95, int(.115*min(w, 2480)/step))
    # The bar is brightest at its top, above the letters of the title. Below it lies the dark window.
    wide = np.flatnonzero(blue.sum(axis=1) >= minimum)
    green = small[:, :, 1]
    seen, tested = [], 0
    for y in wide.tolist():
        row = blue[y].copy()
        for a, e in runs(~row):     # Bridge thin gaps, such as a crack in the scenery behind a see-through window.
            if a and e < len(row) and e-a < max(4, len(row)*.012):
                row[a:e] = True
        cap = max(runs(row, minimum), key=lambda s: s[1]-s[0], default=None)
        if not cap or any(y-v < 40 and abs(cap[0]-m) < 4 and abs(cap[1]-n) < 4 for v, m, n in seen):
            continue
        seen.append((y, *cap))
        length = (cap[1]-cap[0])*step
        below = y+round(.07*length/step), y+round(.085*length/step)+1
        if below[1] >= len(green) or (green[below[0]:below[1], cap[0]:cap[1]] < 66).mean() < .7:
            continue
        tested += 1
        if tested > 24:
            break
        top, (start, end) = y*step, (x*step for x in cap)
        mid = (start+end)//2
        if top+length*.29 >= h:
            continue
        # Silver outer rails sit beyond the ends of the title, even after resizing.
        near = max(0, mid-length), min(w, mid+length)
        strip = view[top+int(length*.09):top+int(length*.29):3, near[0]:near[1], 1]
        rails = np.percentile(strip, 20, axis=0)

        def edge(direction):
            x = mid-near[0]+direction*np.arange(int(.51*length), int(.94*length))
            x = x[(x >= 6) & (x < len(rails)-6)]
            hit = np.flatnonzero((rails[x] > 83) & (rails[x-6*direction] < 45))
            return int(x[hit[0]])+near[0] if hit.size else None
        left, right = edge(-1), edge(1)
        if left is None or right is None:
            continue
        width = right-left
        center = (left+right)//2
        if width < 250 or abs(center-mid) > .065*width:
            continue
        # Multiple adjacent bottom buttons or a single OK button.
        x0, x1 = int((center-.18*width)/step), int((center+.18*width)/step)
        y0 = (top+int(.23*width))//step
        for low, high in runs(blue[y0:, x0:x1].sum(axis=1) > .034*width/step, 2):
            upper, lower = (low+y0)*step, (high+y0)*step
            if lower-upper > .065*width or lower >= h:
                continue
            # The letters on a button cut it into pieces. The space between two buttons is wider.
            pieces, buttons = runs(blue[low+y0:high+y0, x0:x1].any(axis=0), 2), []
            for a, e in pieces:
                if buttons and a-buttons[-1][1] < .026*width/step:
                    buttons[-1] = buttons[-1][0], e
                else:
                    buttons.append((a, e))
            buttons = [(a, e) for a, e in buttons if e-a >= .012*width/step]
            if not buttons or len(buttons) > 4:
                continue
            first_button, last_button = (x0+buttons[0][0])*step, (x0+buttons[-1][1])*step
            if abs((first_button+last_button)/2-center) > .075*width:
                continue
            # The horizontal pane border and divider survive changes of font size.
            interior = view[top:upper, left:right, 1]
            if (interior[::8, ::8] < 66).mean() < .78:
                continue
            profile = np.median(interior[::max(3, len(interior)//90)], axis=0)
            pairs = runs(profile > 27)
            seams = [(a, e) for (_, a), (e, _) in zip(pairs, pairs[1:])
                     if .38*width < a < .77*width and .004*width < e-a < .038*width]
            if not seams:
                continue
            seam = min(seams, key=lambda s: abs(s[0]-.665*width))
            divider = left+seam[0]
            rows = np.percentile(interior[:int(width*.17), int(width*.025):seam[0]-6:3], 20, axis=1)
            header = [j for i, j in runs(rows > 27) if .038*width < i < .14*width]
            if not header:
                continue
            body = (left+round(.018*width), top+header[0]+3, divider-5, upper-round(.016*width))
            if body[3]-body[1] < 45:
                continue
            # A second blue title (e.g. Help) covers the quest. Fail closed.
            inside = blue[body[1]//step:body[3]//step, x0:x1]
            spread = last_button-first_button
            # Buttons can be a fifth of the window wide, and there may be several. One blue piece wider than that is a title bar.
            covered = max(e-a for a, e in buttons) > .30*width/step or bool((inside.sum(axis=1) > .115*width/step).any())
            return Panel(body, (first_button, upper, last_button, lower), 1 if spread < .14*width else 2, covered,
                         (left, top, right, lower), (start, top, end, top+step))
    return None


def capped(strip):
    """Could this thin slice of the screen be the title bar of a quest window?"""
    return bool(deep_blue(strip[:, ::2]).mean() > .5)


INK = np.clip(255-(np.arange(256)-42)*2, 0, 255).astype(np.uint8)    # Bright neutral lettering becomes black.
HEIGHT = 26     # Of a line of text. The reader is at its most accurate here, and fast.


def grown(mark, by=1):
    """The marked pixels and those next to them."""
    out = mark.copy()
    for _ in range(by):
        out[:, 1:] |= out[:, :-1].copy()
        out[:, :-1] |= out[:, 1:].copy()
        out[1:] |= out[:-1].copy()
        out[:-1] |= out[1:].copy()
    return out


def prepare(body):
    """Turn the dialogue pane into a clean page. Coloured instruction rows are left out."""
    b, g, r = (body[:, :, i] for i in range(3))
    low, high = np.minimum(b, g), np.maximum(b, g)
    np.minimum(low, r, out=low)
    np.maximum(high, r, out=high)
    tint = high-low
    colour = ((tint > 65) & (high > 105)).sum(axis=1) > max(6, body.shape[1]*.012)
    colour = np.convolve(colour.astype(int), [1]*5, mode='same') > 0
    page = INK[low]
    page[colour] = 255
    page[tint > 58] = 255
    # The window is a little transparent. Names of things behind it shine through, and the reader is keen on faint
    # letters. So only what belongs to lettering about as bright as the brightest stays, with its soft edges.
    ink = page < 128
    if ink.any():
        ink &= grown(low >= .78*np.percentile(low[ink], 85), 2)
    page[~grown(ink, 2)] = 255
    rows = np.flatnonzero(ink.any(axis=1))
    if not rows.size:
        return Page(None, ink, (0, 0), 1., 0)
    columns = np.flatnonzero(ink.any(axis=0))
    bands = [(a, e) for a, e in runs(ink.any(axis=1)) if e-a > 4] or [(0, HEIGHT)]
    height = sorted(e-a for a, e in bands)[len(bands)//2]
    # Lines that stand apart can simply be measured. There may be empty ones between them, so the shortest way counts.
    tops = [a for a, e in bands if e-a > .5*height]
    gaps = [b-a for a, b in zip(tops, tops[1:]) if b-a > height]
    gaps = sorted(g for g in gaps if g < 1.4*min(gaps))
    if gaps and height < 1.9*min(e-a for a, e in bands if e-a > .5*height):
        apart = gaps[len(gaps)//2]
        if apart > 2.2*height:      # Every line is followed by an empty one.
            apart /= 2
    else:
        apart = pitch(ink)
    if apart:           # Better than the letters themselves, which are taller with a g or an l among them, or run together.
        height = .74*apart
    count = max(len(bands), round((rows[-1]-rows[0])/apart) if apart else 0)
    # The reader is best at letters of a middling size.
    scale = min(3., HEIGHT/height) if height < HEIGHT else 1. if height <= 40 else max(.3, 32/height)
    top, left = max(0, rows[0]-3), max(0, columns[0]-3)
    page = page[top:rows[-1]+4, left:columns[-1]+4]
    if abs(scale-1) > .04:
        from PIL import Image
        size = round(page.shape[1]*scale), round(page.shape[0]*scale)
        page = np.asarray(Image.fromarray(page).resize(size, Image.Resampling.BICUBIC))
    else:
        scale = 1.
    edge = 12       # The reader misses letters that touch the rim.
    page = np.pad(page, edge, constant_values=255)
    return Page(page, ink, (left-edge/scale, top-edge/scale), scale, count, .74*apart)


def pitch(ink):
    """Pixels from one line of text to the next, or 0 when there are too few lines to tell."""
    dark = ink.sum(axis=1).astype(float)
    dark = dark[np.flatnonzero(dark)[0]:np.flatnonzero(dark)[-1]+1]
    if len(dark) < 30:
        return 0
    dark -= dark.mean()
    size = 1 << (2*len(dark)-1).bit_length()
    same = np.fft.irfft(np.abs(np.fft.rfft(dark, size))**2)[:len(dark)//2]
    peaks = np.flatnonzero((same[1:-1] >= same[:-2]) & (same[1:-1] > same[2:]) & (same[1:-1] > .25*same[0]))+1
    peaks = peaks[peaks > 9]
    return int(peaks[0]) if peaks.size else 0


def bigger(page, factor):
    """The same page for a second reading."""
    from PIL import Image
    return np.asarray(Image.fromarray(page).resize((round(page.shape[1]*factor), round(page.shape[0]*factor)), Image.Resampling.BICUBIC))


TITLE = 32, 1024    # Rows and columns of the picture of a title, each of them 2 by 2 pixels of the screen.


def heading(view, panel):
    """The name of the quest in the title bar as a small picture, or None when there is none to be seen.

    It tells two quests apart without reading anything, and it stays as it is when the text below changes its size.
    """
    left, top, right, _ = panel.cap
    length = right-left
    strip = view[top:top+max(8, round(.055*length)), left+length//25:right-length//25, :3].min(axis=2).astype(np.float32)
    if strip.shape[0] < 8 or strip.shape[1] < 60:
        return None
    usual = np.median(strip, axis=1)
    edge = np.flatnonzero(usual[3:] > 70)       # The silver edge is the same for every quest.
    if edge.size:
        strip, usual = strip[:edge[0]+2], usual[:edge[0]+2]
    strip = np.clip(strip-usual[:, None]-12, 0, 120)        # The letters, whatever the brightness of the bar behind them.
    if strip.shape[0] < 5 or (strip > 30).mean() < .004:
        return None
    # Around the middle, because the ends of the bar are only found to a few pixels.
    sheet = np.zeros((2*TITLE[0], 2*TITLE[1]), np.float32)
    strip = strip[:len(sheet), max(0, (strip.shape[1]-sheet.shape[1])//2):][:, :sheet.shape[1]]
    start = (sheet.shape[1]-strip.shape[1])//2
    sheet[:len(strip), start:start+strip.shape[1]] = strip
    small = sheet.reshape(TITLE[0], 2, TITLE[1], 2).mean(axis=(1, 3))
    for side in (0, 1):     # A little out of focus, so that a pixel more or less to one side does not matter.
        small = (np.roll(small, 1, side)+2*small+np.roll(small, -1, side))/4
    # Only what stands out from its neighbourhood, or any two rows of letters would look a little alike.
    total = np.cumsum(np.pad(small, ((0, 0), (13, 12))), axis=1)
    small = small-np.pad(total[:, 25:]-total[:, :-25], ((0, 0), (0, TITLE[1]-total.shape[1]+25)))/25
    return small/max(1e-6, float(np.sqrt((small**2).sum())))


def alike(one, other):
    """Two headings are the same. The ends of the bar are only found to a few pixels, so they are moved over each other."""
    if one is None or other is None:
        return False
    best = np.fft.irfft2(np.fft.rfft2(one)*np.conj(np.fft.rfft2(other)), TITLE)
    near = np.r_[best[:6], best[-5:]]
    return float(max(near[:, :25].max(), near[:, -24:].max())) > .72


def resembles(word, *others):
    return any(abs(len(word)-len(o)) < 3 and SequenceMatcher(None, word.casefold(), o, autojunk=False).ratio() >= .7 for o in others)


def message(row):
    """A line of chat between players, even with a letter or two misread."""
    t = re.findall(r'\w+|[:,]', row)
    for i, end in enumerate(t):
        if end in ':,' and i >= 2:
            if i >= 3 and (resembles(t[i-1], 'you') and resembles(t[i-2], 'tells', 'whispers')
                           or resembles(t[i-3], 'you') and resembles(t[i-2], 'tell', 'whisper') and t[i-1][:1].isupper()):
                return True
            if resembles(t[i-1], 'whispers'):
                return True
    return False


# How chat is laid out, as opposed to a quest that speaks of whispers, a password or what somebody says.
TALK = re.compile(
    r"""@\w|https?://|\bwhispers? to (?:you|[A-Z]\w+)\s*[,:]|\btells you\s*[,:]|\b(?:says|shouts|tells \w+)\s*(?::|,\s*['"‘’“`])"""
    r"""|\byou (?:tell|whisper(?: to)?|reply to) (?!me\b|us\b|him\b|her\b|them\b|it\b)[^\W\d_]+\s*(?::|,\s*['"‘’“`])"""
    r"""|\[[^\]]{1,28}\]\s*[^\W\d_]{2,24}|\]\s*[^\W\d_]{2,24}(?: [^\W\d_]{2,24})?\s*:|\b(?:chat channel|world chat|kinship chat)\b"""
    r"""|^\s*(?:to\s+)?(?!(?:note|hint|warning|wanted|attention|beware|remember|notice|reward|tbd)\b)(?-i:[A-Z])[^\W\d_]{1,23}\s*:""", re.I)
# Quests speak of these as well. Anything else of vision.BLOCK belongs to an item or a menu.
HOUSEHOLD = re.compile(r'(?:equipment|inventory|quest log|bound to|vault|crafting panel|vendor|options|settings|graphics|invite to|lotro store|'
                       r'auction house|auctioneer|mailbox|wallet|minimum level|backpacks?|\d+ ?/ ?\d+)', re.I)
SUPPORT = re.compile(r'\b(?:knowledgebase|contact support|my tickets|report a bug|enter code|credit card|billing|email address|account name)\b', re.I)


def unsafe(text):
    """Not the words of a quest: chat, or another window of the game, which has more than one word of its kind."""
    gear = re.sub(r'\b(your|our|the|my|their) (equipment|inventory)\b', r'\1 gear', text, flags=re.I)
    rows = [row.strip() for row in text.splitlines()]
    # A row of its own without a full stop is the label of something else.
    label = any(len(row.split()) < 4 and row[-1:].isalnum() and (vision.BLOCK.search(row) or vision.PRIVATE.search(row)) for row in rows)
    found = {re.sub(r'\d+', '9', m[0].casefold()) for m in vision.BLOCK.finditer(gear)}
    return bool(label or any(message(row) or TALK.search(row) for row in rows) or SUPPORT.search(text)
                or len(found) > 1 or any(not HOUSEHOLD.fullmatch(word) for word in found))


def extract(boxes, size, panel, target='', lookup=None):
    """Words and panel are in the coordinates of the game window, which has this size."""
    lines = vision.rows(boxes)
    if not lines:
        return None, 'No text inside the frame'
    body = []
    for a in lines:
        s = a.text.strip()
        if re.match(r'^(?:this is a repeatable|completing this quest will|you have (?:never|previously) completed|next objective|quest level|quest rewards?)\b', s, re.I):
            break
        if re.search(r'[^\W\d_]', s):
            body.append(a)
    text = clean('\n'.join(a.text for a in body))
    text = re.sub(r'(?<=\w)- (?=[a-z])', '-', text)
    hit = lookup(text) if lookup and text else quest_index.Hit(text)
    # Quests speak of vaults, whispers and equipment as well. Text that is the library's own, and nothing else, may pass.
    if not hit.pure and unsafe('\n'.join(a.text for a in lines)):
        return None, 'Blocked private text, chat or overlay'
    if hit.mixed:
        return None, 'Something lies over the quest text'
    if not text or len(text) > 3000 or not re.search(r'[a-zA-Z]{2}', text):
        return None, 'No readable dialogue'
    npc = speaker_name(hit.npc)
    w, h = size

    def rect(x, y, u, v):
        return [round(1000*q/d) for q, d in zip((x, y, u, v), (w, h, w, h))]
    layout = dict(rows=[rect(a.x, a.y, a.r, a.b) for a in body[:36]], marks=[rect(*panel.footer)],
                  cues=[1, 0, 1, int(panel.count > 1), 0], veto=0,
                  scale=max(1, round(1000*median(a.b-a.y for a in body)/h)), aspect=round(100*w/h))
    confident = npc or len(text.split()) >= 3 or re.search(r'[.!?]', text)
    return (vision.Scene(hit.text, npc or speaker_name(target), 'quest' if confident else 'uncertain',
                         layout, 'reference' if npc else 'controls', hit.line),
            'Single button' if panel.count == 1 else 'Quest buttons')
