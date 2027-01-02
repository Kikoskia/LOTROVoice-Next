"""How a quest is performed: in passages that belong together, with one feeling that carries through.

The words are never changed. What the character feels comes from the words, and how much of it
shows, how fast they speak and how long they rest comes from who they are.
"""
import re
from typing import NamedTuple

import feelings


class Line(NamedTuple):
    text: str
    tempo: float    # 1.0 is the voice's own pace.
    level: float    # Decibels around the normal speaking level.
    energy: float   # From -1, tired or solemn, to 1, roused. It guides the choice of a take.
    rest: int       # The silence between two sentences within the passage, in milliseconds.
    pause: int      # Silence after it.


# A mood somebody picked for a character: energy, warmth, tension, hush.
MODES = {
    'Follow dialogue': None, 'Natural': (0, 0, 0, 0), 'Warm': (.05, .6, 0, 0), 'Urgent': (.75, 0, .5, 0),
    'Hushed': (-.2, .1, .2, .8), 'Sorrowful': (-.65, .2, .1, .1), 'Resolute': (.35, 0, .1, 0), 'Joyful': (.6, .6, 0, 0),
    'Curious': (.2, .2, .05, 0), 'Ominous': (-.35, -.2, .45, .25), 'Angry': (.65, -.6, .3, 0), 'Afraid': (.2, 0, .8, .15),
    'Relieved': (.1, .5, 0, 0),
}
SENTENCE, PARAGRAPH = 560, 920       # Milliseconds of rest for a calm speaker. At a comma it is less than half, see director.Phrasing.
EDGES = 140                          # What a passage has of its own at its two ends, see director.SOFT.
PLAIN = str.maketrans({'’': "'", '‘': "'", '‛': "'", '`': "'", '´': "'", '“': '"', '”': '"', '„': '"',
                       '…': '...', '–': '—', '\u00a0': ' '})


# Shouting is for the eye. A voice would spell some of these words letter by letter.
SHOUT = re.compile(r"\b[A-Z][A-Z']+(?:[ ,!?.]+[A-Z][A-Z']*)*[ ,!?.]+[A-Z][A-Z']+\b")
NOISE = re.compile(r'\*\s*(?:\w+ )?(?:sighs?|coughs?|hacks?|hic|hiccups?|sniffs?|sobs?|gasps?|yawns?|laughs?|chuckles?|grunts?|groans?|burps?|sneezes?)\s*\*',
                   re.I)
SHORTHAND = ((re.compile(r'\bT\.\s?A\.'), 'the year'), (re.compile(r'(\d+)\s?/\s?(\d+)'), r'\1 of \2'), (re.compile(r'\s&\s'), ' and '),
             (re.compile(r'\*'), ''))


def calm(shout):
    """The same words in normal letters, with capitals where a sentence begins."""
    words = shout[0]
    if re.fullmatch(r'[IVXLC ,.]+', words):     # Roman numbers.
        return words
    begins = not re.search(r'[\w,;]\s*$', shout.string[:shout.start()])
    words = re.sub(r"\bi\b", 'I', words.lower())
    words = re.sub(r'([.!?]\s+)(\w)', lambda m: m[1]+m[2].upper(), words)
    return words[0].upper()+words[1:] if begins else words


def speakable(text):
    """What the voice is given: the same words whichever way the page spelled them, without quotation marks.

    Recognition tends to lose the last full stop, and without one a passage sounds cut off.
    """
    text = text.translate(PLAIN)
    quiet = NOISE.sub(' ', text)
    text = quiet if any(c.isalnum() for c in quiet) else text
    for written, spoken in SHORTHAND:
        text = written.sub(spoken, text)
    text = SHOUT.sub(calm, text)
    text = re.sub(r"(?<!\w)'(?!(?:tis|twas|twere|twill|em|til|cause)\b)|'(?!\w)|\"", '', text, flags=re.I)
    text = ' '.join(re.sub(r'\.{4,}|\.\s\.\s\.', '...', text).split())
    return text+'.' if text[-1:].isalnum() else text


def perform(text, temper=None, speed=1., mode='Follow dialogue', strength=.85, before=None):
    """The passages of a text as Lines, and the feeling at its end, from which the same person goes on."""
    temper = temper or feelings.temper('')
    temper = temper._replace(show=temper.show*strength/.85)
    if MODES.get(mode):
        temper = temper._replace(base=feelings.Feeling(*(max(low, min(1., b+strength*m)) for low, b, m in
                                                         zip((-1., -1., 0., 0.), temper.base, MODES[mode]))), show=.4*temper.show)
        before = None
    pieces = [(piece, kind) for piece, kind in feelings.groups(text) if any(c.isalnum() for c in piece)]
    arc = feelings.arc(pieces, temper, before)
    lines = []
    for (piece, kind), now in zip(pieces, arc):
        energy, _, tension, hush = now
        tempo = speed*temper.speed*(1+.09*energy+.04*tension-.05*hush)
        # Who is roused rests less, and who is weary or whispers rests longer.
        calm = temper.rest/speed*(1-.25*max(0., energy)+.35*max(0., -energy)+.2*hush)
        lines.append(Line(piece, round(max(.72, min(1.35, tempo)), 3), round(max(-7., min(3., 1.8*energy+.6*tension-5*hush)), 2),
                          round(max(-1., min(1., energy+.3*tension-.5*hush)), 2), round(SENTENCE*calm),
                          max(60, round((PARAGRAPH if kind == 'paragraph' else .42*SENTENCE if kind == 'clause' else SENTENCE)*calm)-EDGES)))
    return lines, arc[-1] if arc else before
