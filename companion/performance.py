"""Sentence-level direction. No dialogue paraphrases or spoken stage directions added."""
import re
from ensemble import TEMPO

# Rate, level and terminal space in milliseconds.
DIRECTIONS = {
    'Natural': (1., 1., 105), 'Warm': (.985, .99, 125),
    'Urgent': (1.07, 1.08, 50), 'Hushed': (.945, .82, 155),
    'Sorrowful': (.915, .91, 245), 'Resolute': (.97, 1.06, 145),
    'Joyful': (1.045, 1.025, 90), 'Curious': (1.015, .99, 150),
    'Ominous': (.93, .955, 205),
}
MODES = ['Follow dialogue'] + list(DIRECTIONS)
CUES = [
    ('Urgent', r'\b(?:hurry|run|flee|quickly|take cover|behind you|watch out|at once|make haste|help me|look out|ambush)\b'),
    ('Sorrowful', r'\b(?:mourn|grief|funeral|farewell|alas|wept|died|never returned|forgive me|lost my|gone forever|too late)\b'),
    ('Hushed', r'\b(?:quiet|hush|softly|silence|whisper|keep your voice down|do not wake|they can hear)\b'),
    ('Joyful', r'\b(?:celebrate|wonderful|splendid|delighted|we did it|at last|hooray|what a feast|you made it)\b'),
    ('Ominous', r'\b(?:shadows?|beware|evil|darkness|dread|curse|doom|haunted|something stirs)\b'),
    ('Resolute', r'\b(?:oath|swear|stand fast|hold the|defend|we shall|will not yield|by my honour)\b'),
    ('Warm', r'\b(?:welcome|thank|friend|glad|kindness|rest here|join us|good to see|safe travels)\b'),
]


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


def direct(text, speed=1., mode='Follow dialogue', register='Balanced', strength=1.):
    from dialogue import segments
    strength = max(0., min(1., strength))
    for sentence in phrases(text):
        mood = infer(sentence) if mode == 'Follow dialogue' else mode
        rate, level, gap = DIRECTIONS.get(mood, DIRECTIONS['Natural'])
        if sentence.rstrip('"”’').endswith(('…','...','—')):
            gap += 155
        tempo = speed * TEMPO.get(register,1.) * (1 + (rate-1)*strength)
        parts = list(segments(sentence, 175, 230))
        for i, part in enumerate(parts):
            if any(ch.isalnum() for ch in part):
                yield (part, round(max(.75,min(1.3,tempo)),3),
                       round(1+(level-1)*strength,3),
                       round(105+(gap-105)*strength) if i == len(parts)-1 else 18, mood)
