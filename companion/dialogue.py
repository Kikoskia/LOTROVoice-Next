"""Pure dialogue processing: cleanup, pronunciation and stable reading."""
import re
import unicodedata

from ensemble import identity


CONTROL = re.compile(
    r'(?:(?:next |quest )?objectives?|(?:quest )?rewards?|(?:choose|select) (?:a |one )?reward|'
    r'(?:accept|decline|finish|complete|continue|bestow|cancel|close|ok|okay)(?: quest| now)?)\s*:?', re.I)


def clean(text):
    lines = []
    for line in unicodedata.normalize('NFC', text).splitlines():
        line = ' '.join(line.split())
        if CONTROL.fullmatch(line):
            break
        # A level of its own is no dialogue, but "level 50 is what you need" can be the beginning of a wrapped row.
        if re.match(r'^(?:quest level|quest type)\s*[:\d]|^level\s*:|^level\s*\d+$', line, re.I):
            continue
        if line:
            lines.append(line)
    text = re.sub(r'\s+([?!.,;:])', r'\1', ' '.join(lines))
    # A lone small L or a bar is the word I, as in "l have" or "l'll".
    return re.sub(r"(?<![\w’'.-])([‘’'“\"]?)[l|](?=\s+[a-z]|['’](?:m|ll|ve|d)\b)", r'\1I', text)


def pronounce(text, rules):
    if not rules:
        return text
    words = {identity(k): v.strip() for k, v in rules.items() if k.strip() and v.strip()}
    if not words:
        return text
    # Fold only matched spans. Keep dialogue punctuation and the displayed line intact.
    text = unicodedata.normalize('NFC', text)
    pattern = '|'.join(re.escape(k).replace("'", "['’]").replace(r'\ ', r'\s+')
                       for k in sorted(words, key=len, reverse=True))
    return re.sub(r'(?<!\w)(?:'+pattern+r')(?!\w)', lambda m: words.get(identity(m[0]), m[0]), text, flags=re.I)


def segments(text, first=145, later=290):
    # Keep phrases intact and start playback after a short opening passage.
    while text:
        limit = first
        if len(text) <= limit:
            yield text
            return
        cut = 0
        for pattern in (r'[.!?…][”"’]? +', r'[,;:—] +', r'\s+'):
            ends = [m.end() for m in re.finditer(pattern, text[:limit+1])
                    if not re.search(r'\b(?:Dr|Mr|Mrs|St|Capt)\. $', text[:m.end()])]
            if ends:
                cut = ends[-1]
                break
        cut = cut or limit
        yield text[:cut].strip()
        text = text[cut:].strip()
        first = later


def speaker_name(text):
    """Reject obvious multi-line crops, game controls and OCR noise."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) != 1:
        return ''
    name = ' '.join(lines[0].split()).rstrip(':')
    if not 2 <= len(name) <= 60 or len(name.split()) > 7 or not name[0].isalpha():
        return ''
    if not all(ch.isalpha() or ch in " ’'-." for ch in name) or not clean(name):
        return ''
    return name
