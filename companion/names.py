"""Names of Middle-earth that a voice would read wrongly, spelled the way they sound.

names.txt holds a word and its plain spelling per line. A word is only in there when the voices
came closer to the sounds of its language that way, or when its letters mislead every reader of
English, such as the hard C of the elves. It changes speech only, never the page.
"""
import functools
from pathlib import Path
import re
import unicodedata

WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")


@functools.cache
def book():
    try:
        lines = Path(__file__).with_name('names.txt').read_text(encoding='utf-8').splitlines()
    except OSError:
        return {}       # Speech works without it.
    return dict(line.split('\t') for line in lines if line.count('\t') == 1)


def spoken(text, rules=None):
    """rules: the person's own pronunciations. What they wrote is not changed again."""
    known = book()
    theirs = {word.casefold() for sound in (rules or {}).values() for word in WORD.findall(sound)}
    def say(match):
        word, end = match[0], ''
        key = word.replace('’', "'").casefold()
        if key not in known and key.endswith("'s"):
            key, end = key[:-2], "'s"
        sound = known.get(key) if key not in theirs else None
        return word if not sound else (sound[0].upper()+sound[1:] if word[0].isupper() else sound)+end
    return WORD.sub(say, unicodedata.normalize('NFC', text))
