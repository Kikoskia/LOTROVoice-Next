"""Sentence-level direction for the Standard voices. The words are never changed.

The speech model reads each sentence on its own, so without direction every
sentence lands on the same pitch, at the same loudness, with the same pause.
That sameness is what makes narration sound monotone. Each Line carries the
register, level, pace and pause a storyteller would give that sentence.
"""
import hashlib
import re
from typing import NamedTuple

from ensemble import TEMPO


class Line(NamedTuple):
    text: str
    tempo: float    # 1.0 is the voice's own pace
    pitch: float    # semitones around the character's own register
    level: float    # decibels around the normal speaking level
    pause: int      # silence after this line, in milliseconds
    mood: str


# Tempo, register, level and the pause that follows, at full expression.
DELIVERY = {
    'Natural':   (1.00,  .0,  .0, 420), 'Warm':      ( .97,  .3, -.6, 450),
    'Urgent':    (1.13, 1.2, 2.6, 210), 'Hushed':    ( .92, -.5, -5., 560),
    'Sorrowful': ( .87, -.9, -2.8, 740), 'Resolute': ( .96, -.4, 1.6, 480),
    'Joyful':    (1.07, 1.3, 1.5, 330), 'Curious':   (1.01,  .7,  .2, 560),
    'Ominous':   ( .89, -1.2, -1.6, 690), 'Angry':   (1.06,  .6, 2.8, 320),
    'Afraid':    (1.08,  .9, -1.2, 330), 'Relieved': ( .95,  .3, -.8, 500),
}
MODES = ['Follow dialogue', *DELIVERY]
CUES = [
    ('Urgent', r'\b(?:hurry|run|flee|quickly|take cover|behind you|watch out|at once|make haste|help me|look out|ambush)\b'),
    ('Sorrowful', r'\b(?:mourn|grief|funeral|farewell|alas|wept|died|never returned|forgive me|lost my|gone forever|too late)\b'),
    ('Hushed', r'\b(?:quiet|hush|softly|silence|whisper|keep your voice down|do not wake|they can hear)\b'),
    ('Joyful', r'\b(?:celebrate|wonderful|splendid|delighted|we did it|at last|hooray|what a feast|you made it)\b'),
    ('Ominous', r'\b(?:shadows?|beware|evil|darkness|dread|curse|doom|haunted|something stirs)\b'),
    ('Resolute', r'\b(?:oath|swear|stand fast|hold the|defend|we shall|will not yield|by my honour)\b'),
    ('Warm', r'\b(?:well met|greetings|welcome|thank|friend|glad|kindness|rest here|join us|good to see|safe travels)\b'),
]
# An opening this short is on its way to the speakers within a second.
OPENING, CLAUSE, SENTENCE = 46, 130, 175


def infer(line):
    for mood, pattern in CUES:
        if re.search(pattern, line, re.I):
            return mood
    if '?' in line:
        return 'Curious'
    if '!' in line:
        return 'Resolute'
    return 'Natural'


def phrases(text):
    # Do not split initials, decimal numbers, honorifics or mid-word apostrophes.
    start = 0
    for match in re.finditer(r'([.?!…]+[”"’\']*|—)\s+', text):
        chunk = text[start:match.start()+len(match[1])].strip()
        if re.search(r'\b(?:Mr|Mrs|Ms|Dr|St|Prof|Capt|[A-Z])\.$', chunk):
            continue
        if any(ch.isalnum() for ch in chunk):
            yield chunk
            start = match.end()
    if text[start:].strip():
        yield text[start:].strip()


def vary(text, index, salt):
    """A repeatable value from -1 to 1. Only the words count, so that a misread
    comma does not change the delivery and speech made ahead of time still fits."""
    raw = hashlib.sha256(f"{salt}|{index}|{' '.join(re.findall(r'[^\W_]+', text.casefold()))}".encode()).digest()
    return int.from_bytes(raw[:4], 'big')/2**31-1


def moods(sentences, mode):
    """Let a feeling linger into the next plain sentence, at reduced strength."""
    from direction import detect
    previous, carry = 'Natural', 0.
    for sentence in sentences:
        if mode != 'Follow dialogue':
            yield mode, 1.
            continue
        mood = detect(sentence)
        if mood == 'Natural' and carry > .3 and previous not in ('Natural', 'Curious'):
            carry *= .55
            yield previous, carry
            continue
        previous, carry = mood, 1.
        yield mood, 1.


def joined(text):
    """Attach a one-word exclamation to the sentence it belongs to."""
    held = ''
    for sentence in phrases(text):
        if not any(ch.isalnum() for ch in sentence):
            continue
        if held:
            sentence, held = held+' '+sentence, ''
        if len(sentence) <= 9 and sentence[-1] in '.!':
            held = sentence
            continue
        yield sentence
    if held:
        yield held


PLAIN = str.maketrans({'’': "'", '‘': "'", '‛': "'", '`': "'", '´': "'", '“': '"', '”': '"', '„': '"',
                       '…': '...', '–': '—', '\u00a0': ' '})


def speakable(text):
    """What the model is given. It sees the same words whichever way the page spelled them.

    Quotation marks are dropped. The model garbles a lone short word, so that leans on
    the next phrase instead.

    Recognition tends to lose the last full stop, and without one a line sounds cut off.
    """
    text = text.translate(PLAIN)
    text = re.sub(r"(?<!\w)'(?!(?:tis|twas|twere|twill|em|til|cause)\b)|'(?!\w)|\"", '', text, flags=re.I)
    text = ' '.join(re.sub(r'\.{4,}|\.\s\.\s\.', '...', text).split())
    text = re.sub(r'^([^\W\d_]{1,8})[.!] (?=\w)', r'\1, ', text)
    return text+'.' if text[-1:].isalnum() else text


def clauses(sentence, opening):
    """Break only at punctuation where a speaker would breathe."""
    from dialogue import segments
    limit = OPENING if opening else SENTENCE
    if len(sentence) <= limit+18:
        return [sentence]
    parts = []
    while len(sentence) > limit+18:
        ends = [m.end() for m in re.finditer(r'[,;:—] +', sentence[:SENTENCE]) if m.end() > 14]
        if not ends:
            break
        cut = max((e for e in ends if e <= limit+1), default=ends[0])
        parts.append(sentence[:cut].strip())
        sentence = sentence[cut:].strip()
        limit = CLAUSE
    return parts+[s for s in segments(sentence, 230, 230) if s]


def direct(text, speed=1., mode='Follow dialogue', register='Balanced', strength=1.):
    strength = max(0., min(1., strength))
    sentences = list(joined(text))
    last = len(sentences)-1
    for i, (sentence, (mood, weight)) in enumerate(zip(sentences, moods(sentences, mode))):
        rate, pitch, level, pause = DELIVERY.get(mood, DELIVERY['Natural'])
        amount = strength*weight
        # A speaker opens a thought high and settles as it closes.
        arc = .5-i/last if last > 0 else 0.
        pitch = amount*pitch + strength*(1.4*arc + .6*vary(sentence, i, 'pitch'))
        level = amount*level + strength*(1.6*arc + 1.1*vary(sentence, i, 'level'))
        rate = 1+(rate-1)*amount + strength*.035*vary(sentence, i, 'tempo')
        if strength and last > 0 and i == last:
            rate -= .025*strength
        tempo = max(.72, min(1.35, speed*TEMPO.get(register, 1.)*rate))
        rest = 420+(pause-420)*amount + strength*90*vary(sentence, i, 'pause')
        if sentence.rstrip('"”’\'').endswith(('…', '...', '—')):
            rest += 260
        if len(sentence) < 24:
            rest *= .72
        parts = clauses(sentence, i == 0)
        for n, part in enumerate(parts):
            if any(ch.isalnum() for ch in part):
                yield Line(part, round(tempo, 3), round(pitch-.25*strength*n, 2), round(level, 2),
                           round(rest/speed) if n == len(parts)-1 else 130, mood)
