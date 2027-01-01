"""Find the default two-pane quest skin before OCR. No saved templates or pixels."""
from dataclasses import dataclass, replace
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

    def box(self, body, word):
        """A word found on this page, in the coordinates of the body's owner."""
        text, x, y, r, b = word
        left, top = body[0]+self.origin[0], body[1]+self.origin[1]
        return text, left+x/self.scale, top+y/self.scale, left+r/self.scale, top+b/self.scale

    def same(self, other):
        """Nothing but noise differs."""
        if other is None or self.ink.shape != other.ink.shape:
            return False
        return int((self.ink != other.ink).sum()) <= max(12, int(self.ink.sum())//200)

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


def locate(view):
    """Pair a blue cap with two vertical rails, inset column seam and blue footer.

    view holds rows of blue, green, red and a spare byte. Almost every look at the
    game ends after the first few lines, because there is no such cap.
    """
    h, w = view.shape[:2]
    step = max(1, w//960)
    small = view[::step, ::step]
    b = small[:, :, 0].copy()
    blue = b > 78
    if not blue.any():
        return None
    g, r = small[:, :, 1].copy(), small[:, :, 2].copy()
    np.subtract(b, 35, out=b)       # Values that wrap around are already excluded above.
    blue &= g < b
    np.subtract(b, 5, out=b)
    blue &= r < b
    minimum = max(95, int(.115*w/step))
    # Sky, water and night scenes are blue as well, and may touch the cap from above
    # or the sides. Its straight lower edge against the dark window gives it away.
    lower_edge = blue[:-2] & ~blue[1:-1] & ~blue[2:]
    rows = lower_edge.sum(axis=1)
    tries = [y for a, e in runs(rows[1:]+rows[:-1] >= .7*minimum) for y in range(e, a, -1)]
    tested = 0
    for last in tries[:200]:
        # Bridge thin gaps where the title glyphs cover the cap.
        row = lower_edge[last-1:last+1].any(axis=0)
        for a, e in runs(~row):
            if a and e < len(row) and e-a < max(4, len(row)*.012):
                row[a:e] = True
        cap = max(runs(row, minimum), key=lambda s: s[1]-s[0], default=None)
        if not cap:
            continue
        tested += 1
        if tested > 24:
            break
        start, end = (x*step for x in cap)
        length = end-start
        # How far up does it reach? Away from the title, and not into the sky.
        sides = np.r_[cap[0]+2:cap[0]+(cap[1]-cap[0])//6, cap[1]-(cap[1]-cap[0])//6:cap[1]-2]
        above = blue[max(0, last-40):last+1, sides][::-1]
        above = above[int(above.any(axis=1).argmax()):]
        tall = int(np.median(np.where(above.all(axis=0), len(above), (~above).argmax(axis=0))))
        if tall*step > .06*length:
            tall = max(2, round(.0165*length/step))
        top = max(0, last-tall+1)*step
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
            buttons = runs(blue[low+y0:high+y0, x0:x1].any(axis=0), .012*width/step)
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
            covered = spread > .30*width or bool((inside.sum(axis=1) > .115*width/step).any())
            return Panel(body, (first_button, upper, last_button, lower), 1 if spread < .14*width else 2, covered,
                         (left, top, right, lower), (start, top, end, last*step+step))
    return None


def capped(strip):
    """Could this thin slice of the screen be the title bar of a quest window?"""
    b, g, r = (strip[:, ::2, i] for i in range(3))
    return bool(((b > 78) & (g < b-np.minimum(b, 35)) & (r < b-np.minimum(b, 40))).mean() > .35)     # The title covers some of it.


INK = np.clip(255-(np.arange(256)-42)*2, 0, 255).astype(np.uint8)    # Bright neutral lettering becomes black.
HEIGHT = 26     # Of a line of text. The reader is at its most accurate here, and fast.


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
    ink = page < 128
    rows = np.flatnonzero(ink.any(axis=1))
    if not rows.size:
        return Page(None, ink, (0, 0), 1., 0)
    columns = np.flatnonzero(ink.any(axis=0))
    heights = [e-a for a, e in runs(ink.any(axis=1)) if e-a > 4] or [HEIGHT]
    height = sorted(heights)[len(heights)//2]
    scale = min(3., max(1., HEIGHT/height)) if height < 45 else 1.5     # Taller means that lines run together.
    top, left = max(0, rows[0]-3), max(0, columns[0]-3)
    page = page[top:rows[-1]+4, left:columns[-1]+4]
    if scale > 1.04:
        from PIL import Image
        size = round(page.shape[1]*scale), round(page.shape[0]*scale)
        page = np.asarray(Image.fromarray(page).resize(size, Image.Resampling.BICUBIC))
    else:
        scale = 1.
    edge = 12       # The reader misses letters that touch the rim.
    page = np.pad(page, edge, constant_values=255)
    return Page(page, ink, (left-edge/scale, top-edge/scale), scale, max(len(heights), ink.shape[0]//60 if height >= 45 else 0))


def unsafe(text):
    return (vision.PRIVATE.search(text) or vision.BLOCK.search(re.sub(
                r"\b(your|our|the|my|their) (equipment|inventory)\b",r"\1 gear",text,flags=re.I))
            or any(vision.CHAT.search(s.strip()) and not re.match(r"^wanted\s*:",s.strip(),re.I)
                   for s in text.splitlines())
            or re.search(r'\b(?:knowledgebase|contact support|my tickets|report a bug)\b',text,re.I))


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
    # Quests speak of vaults, whispers and equipment as well. What the library knows is a quest.
    if not hit.line and unsafe('\n'.join(a.text for a in lines)):
        return None, 'Blocked private text, chat or overlay'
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
