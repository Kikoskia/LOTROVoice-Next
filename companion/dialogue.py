"""Pure dialogue processing, casting and playback ordering."""
import re
import unicodedata
import threading
from queue import Queue, Empty, Full
from functools import partial

from ensemble import identity, cast, POOLS, FEMALE
from performance import direct


CONTROL = re.compile(
    r'(?:(?:next |quest )?objectives?|(?:quest )?rewards?|(?:choose|select) (?:a |one )?reward|'
    r'(?:accept|decline|finish|complete|continue|bestow|cancel|close|ok|okay)(?: quest| now)?)\s*:?', re.I)


def clean(text):
    lines = []
    for line in unicodedata.normalize('NFC', text).splitlines():
        line = ' '.join(line.split())
        if CONTROL.fullmatch(line):
            break
        if re.match(r'^(?:quest level|quest type|level)\s*[:\d]', line, re.I):
            continue
        if line:
            lines.append(line)
    return re.sub(r'\s+([?!.,;:])', r'\1', ' '.join(lines))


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


class StableText:
    def __init__(self):
        self.previous = self.spoken = ''
        self.empty = 0

    def offer(self, text, speaker):
        if not text or len(text.split()) < 3:
            self.empty += 1
            self.previous = ''
            if self.empty >= 2:
                self.spoken = ''
            return False
        self.empty = 0
        key = (identity(text), identity(speaker))
        ready = key == self.previous and key != self.spoken
        self.previous = key
        if ready:
            self.spoken = key
        return ready


class Pipeline:
    """One synthesis worker and a small playback buffer. Stop invalidates both."""
    def __init__(self, engine, play, notify, studio=None):
        self.studio = studio
        self.jobs = Queue(5)
        self.audio = Queue(3)
        self.serial = 0
        self.engine, self.play, self.notify = engine, play, notify
        self.lock = threading.RLock()
        self.paused = threading.Event()
        for target in (self.produce, self.consume):
            threading.Thread(target=target, daemon=True).start()

    def stop(self):
        with self.lock:
            self.serial += 1
            self.paused.clear()
            for q in (self.jobs, self.audio):
                while True:
                    try:
                        q.get_nowait()
                    except Empty:
                        break

    def submit(self, text, sid, speed, mode=None, register='Balanced', strength=1., role=None, on_play=None):
        with self.lock:
            try:
                self.jobs.put_nowait((self.serial, text, sid, speed, mode, register, strength, role, on_play))
                return True
            except Full:
                self.notify('Queue full. Use Stop to clear it, then read again.')
                return False

    def prime(self, engine):
        return self.submit('',0,1.,role={'prime':True,'engine':engine})

    def enqueue(self, serial, path, speaker, on_play=None):
        while serial == self.serial:
            try:
                self.audio.put((serial,path,speaker,on_play),timeout=.1)
                return
            except Full:
                pass

    def produce(self):
        while True:
            serial, text, sid, speed, mode, register, strength, role, on_play = self.jobs.get()
            cancelled = lambda serial=serial: serial!=self.serial
            try:
                if serial!=self.serial:
                    continue
                if role and role.get('prime'):
                    self.studio.prime(role['engine'],cancelled)
                    continue
                if role:
                    import direction
                    plan = direction.plan(text,role,speed,register,strength)
                else:
                    plan = (direct(text,speed,mode,register,strength) if mode else
                            ((part,speed,1.,0,'') for part in segments(text)))
                for job in plan:
                    if serial != self.serial:
                        break
                    if role:
                        if role.get('engine') in ('Live','Buffered'):
                            job['engine'] = role['engine']
                            path = self.studio.make(job,cancelled,
                                partial(self.enqueue,serial,speaker=job['actor'],on_play=on_play))
                        else:
                            path = self.studio.make(job,cancelled)
                    else:
                        part, rate, gain, gap, mood = job
                        path = (self.engine.make(part,sid,rate,gain,gap) if mode else
                                self.engine.make(part,sid,rate))
                    if path is not None:
                        self.enqueue(serial,path,job['actor'] if role else sid,on_play)
                    on_play = None
            except Exception as exc:
                if serial == self.serial:
                    self.notify('Voice error — ' + str(exc))

    def consume(self):
        while True:
            serial, path, sid, on_play = self.audio.get()
            if serial == self.serial:
                try:
                    args = (path, sid, lambda serial=serial: serial != self.serial, self.paused)
                    if on_play:
                        self.play(*args, on_play=on_play)
                    else:
                        self.play(*args)
                except Exception as exc:
                    if serial == self.serial:
                        self.notify('Playback error — ' + str(exc))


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
