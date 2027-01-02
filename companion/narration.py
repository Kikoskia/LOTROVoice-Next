"""Turns dialogue into speech: one synthesis thread feeding one player.

Three promises hold everywhere. A line that has started is never chopped off by
something the listener did not ask for. What is prepared already is heard at once,
however busy the engine is. And if the expressive GPU voice is slow, busy or
fails, the Standard voice takes over instead of leaving a silence.
"""
from collections import deque
from contextlib import suppress
from dataclasses import dataclass, field
from itertools import count, islice
import sys
import threading
import time

import direction
from dialogue import pronounce
from depth import Depth, shifted
from ensemble import NAMES
from performance import direct, speakable
from player import Clip
from voice import read_pcm

AHEAD = 8       # Seconds of finished speech to keep in hand. A new quest must not wait for the end of an old one.
TRIES = 3       # Pieces in a row that cannot be spoken. Then it is the voice that fails, and not the text.
ids = count(1)


@dataclass
class Request:
    text: str
    sid: int = 26
    name: str = ''
    pitch: float = 0.
    mode: str = 'Follow dialogue'
    register: str = 'Balanced'
    strength: float = .85
    speed: float = 1.
    role: dict = None
    on_play: object = None
    sample: bool = False    # Played from the app to hear a voice, not read from the game.
    line: int = 0           # Its place in the quest library, when that is certain.
    epoch: int = None       # Which one it was given in, see Narrator.epoch.
    id: int = field(default_factory=lambda: next(ids))

    @property
    def voice(self):
        return self.role['actor'].replace('_', ' ') if self.role else NAMES[self.sid]


class Telling:
    """One request on its way to the speakers, and how far it has come."""
    def __init__(self, narrator, epoch, request):
        self.narrator, self.epoch, self.request = narrator, epoch, request
        self.spoken = 0             # Position in the original text, for the highlight.
        self.first = True
        self.beats = None           # For the GPU voice: what is left, or None to use the Standard voice.
        if request.role and narrator.studio:
            self.beats = deque(narrator.beats(request))
        self.restart(request.text if self.beats is None else '')

    def restart(self, text):
        """Speak this rest of the text with the Standard voice."""
        self.lines = self.narrator.plan(self.request, text) if text else iter(())
        self.line = next(self.lines, None)

    def advance(self):
        self.line = next(self.lines, None)

    @property
    def finished(self):
        return not self.beats and self.line is None

    def cancelled(self):
        return self.epoch != self.narrator.epoch or self.narrator.closed

    def publish(self, source, text, pause):
        narrator, request = self.narrator, self.request
        at = request.text.find(text[:40], self.spoken)
        at = self.spoken if at < 0 else at
        span = at, min(len(request.text), at+len(text))
        self.spoken = span[1]
        first, self.first = self.first, False

        def started():
            narrator.playing = request
            if first and request.on_play:
                request.on_play()
            narrator.tell('line', (request, span))
        with narrator.wake:         # A stop that arrives now must not be followed by sound.
            if self.cancelled():
                return
            narrator.player.add(Clip(source, pause, request, started))
        if first:
            narrator.tell('made', request)


class Narrator:
    def __init__(self, engine, player, notify, studio=None):
        self.engine, self.player, self.notify, self.studio = engine, player, notify, studio
        self.jobs = deque()
        self.hints = deque(maxlen=1)
        self.later = deque(maxlen=12)   # Lines that will probably be needed soon.
        self.spare = deque()        # Things to do in a quiet moment.
        self.helper = None          # Who prepares those lines: 'own' for a thread of its own, 'none' for this one.
        self.guessing = None
        self.stock = None           # Quests nearby, for when nothing else is left to do.
        self.tasks = deque()
        self.epoch = 0              # Changes when the current text is replaced.
        self.rules = {}             # Pronunciations. Applied to speech, never to the page.
        self.working = None
        self.playing = None
        self.closed = False
        self.wake = threading.Condition()
        threading.Thread(target=self.run, name='narration', daemon=True).start()

    @property
    def busy(self):
        return bool(self.jobs) or self.working is not None or self.player.busy

    @property
    def promised(self):
        """What is being said or comes later, without anything that had to make way."""
        with self.wake, self.player.wake:
            clips = [c for c in (self.player.current, *self.player.clips) if c]
            told = [*(c.token for c in clips), self.working, *(job.request for job in self.jobs)]
            return list({r.id: r for r in told if r and r.epoch == self.epoch}.values())

    def say(self, request, policy='switch'):
        """policy: 'now' interrupts with a fade, 'switch' fades out between two words first,
        'queue' waits for everything already promised."""
        with self.wake:
            if policy != 'queue':
                self.epoch += 1
                self.jobs.clear()
                if policy == 'now':
                    self.player.stop()
                else:
                    self.player.finish_line()
            self.hints.clear()
            waiting = policy == 'queue' and (self.jobs or self.working)
            request.epoch = self.epoch
            telling = Telling(self, self.epoch, request)
            if not waiting:
                self.hand_over(telling)
            if not telling.finished:
                self.jobs.append(telling)
            self.wake.notify_all()
        return request

    def hand_over(self, telling):
        """Pass on whatever exists already. That needs no engine, which may still be busy with an old line."""
        while not telling.finished and self.player.ahead < 4:
            if telling.beats:
                job, (written, pause) = telling.beats[0]
                pcm = self.studio.shelved(job)
                if not pcm:
                    return
                telling.publish(shifted(pcm, telling.request.pitch), written, pause)
                telling.beats.popleft()
            else:
                line = telling.line
                pcm = self.engine.shelved(*self.words(line, telling.request))
                if not pcm:
                    return
                telling.publish(pcm, line.text, line.pause)
                telling.advance()

    def prepare(self, request):
        """Render the opening of a line that will probably be confirmed in a moment."""
        with self.wake:
            self.hints.append(request)
            self.wake.notify_all()

    def foresee(self, requests):
        """Render the openings of lines that are likely to come up, whenever there is time."""
        with self.wake:
            self.later.clear()
            self.later.extend(requests)
            self.wake.notify_all()
        if requests:
            self.get_help()

    def get_help(self, early=False):
        """Start the thread that works ahead. Early means to load its engine now, while it is quiet."""
        with self.wake:
            if self.helper is None and not self.closed:
                self.helper = 'own'
                threading.Thread(target=self.rehearse, args=(early,), name='ahead', daemon=True).start()

    def sometime(self, task):
        """Run something on the synthesis thread when nothing else is going on."""
        with self.wake:
            self.spare.append(task)
            self.wake.notify_all()

    @property
    def resting(self):
        """Nothing is being spoken, rendered or prepared."""
        return not (self.busy or self.later or self.guessing or self.spare)

    def call(self, task):
        """Run something on the synthesis thread, such as opening the model."""
        with self.wake:
            self.tasks.append(task)
            self.wake.notify_all()

    def stop(self):
        with self.wake:
            self.epoch += 1
            self.jobs.clear()
            self.hints.clear()
            self.player.stop()
            self.playing = None
            self.wake.notify_all()

    def close(self):
        self.stop()
        with self.wake:
            self.closed = True
            self.wake.notify_all()

    def tell(self, kind, value=None):
        """Nothing a listener does may end the synthesis thread."""
        try:
            self.notify(kind, value)
        except Exception:
            sys.excepthook(*sys.exc_info())

    def words(self, line, request):
        """What the engine is asked for, which is also how it remembers the result."""
        pitch = max(-6., min(6., line.pitch+request.pitch))     # As far as the voice goes.
        return speakable(pronounce(line.text, self.rules)), request.sid, line.tempo, line.level, 0, round(pitch, 2)

    def render(self, line, request):
        return self.engine.speech(*self.words(line, request))

    def plan(self, request, text=None):
        return direct(text or request.text, request.speed, request.mode, request.register, request.strength)

    @property
    def leisure(self):
        """Time to work ahead: nothing is being said, or plenty of it is finished already."""
        return not self.player.busy or self.player.ahead > 4

    def run(self):
        while True:
            with self.wake:
                while not (self.closed or self.tasks or self.jobs or self.hints):
                    alone = self.later and self.helper == 'none'
                    if (self.spare or alone) and self.leisure or self.helper == 'none' and self.may_stock(True):
                        break
                    self.wake.wait(.25 if self.spare or alone else 3 if self.helper == 'none' and self.stock else None)
                if self.closed:
                    return
                task = self.tasks.popleft() if self.tasks else None
                job = self.jobs.popleft() if not task and self.jobs else None
                hint = self.hints.popleft() if not task and not job and self.hints else None
                chore = self.spare.popleft() if not (task or job or hint) and self.spare else None
                guess, idle = None, not (task or job or hint or chore) and self.helper == 'none'
                if idle and self.later:
                    guess = self.guessing = self.later.popleft()
                self.working = job.request if job else None
            try:
                if task:
                    task()
                elif job:
                    self.perform(job)
                elif hint and hint.role:
                    self.work_ahead(hint, self.engine)
                elif hint:
                    for line in islice(self.plan(hint), TRIES):
                        with suppress(ValueError):      # This piece will be left out, so the next one is the opening.
                            self.render(line, hint)
                            break
                elif chore:
                    chore()
                elif guess:
                    self.work_ahead(guess, self.engine, 90)     # Long ones would hold up a real line.
                elif idle and self.may_stock(True):
                    guess = self.guessing = self.stock.next()
                    if guess:
                        self.work_ahead(guess, self.engine, 90, True)
            except Exception as exc:
                if job and job.epoch == self.epoch or task:
                    self.tell('error', str(exc))
            finally:
                self.working = None
                if guess:
                    self.guessing = None
                if job:
                    self.tell('rendered', job.request)

    def step_aside(self):
        """Wait while the processor is needed for what is being said right now."""
        while (self.jobs or self.working) and self.player.ahead < 5 and not self.closed:
            time.sleep(.05)

    def rehearse(self, early=False):
        """The thread that works ahead, with a small engine of its own once it needs one."""
        engine = None
        if early:
            while not (self.engine.ready() or self.closed):
                time.sleep(.2)
            time.sleep(.5)
            self.step_aside()
            with suppress(Exception):
                engine = self.engine.understudy()
        rested = time.monotonic()
        while True:
            with self.wake:
                while not (self.later or self.closed or self.may_stock()):
                    self.wake.wait(3 if self.stock and self.stock.waiting else 60)
                    if time.monotonic()-rested > 900:
                        engine = None       # A long break. Give the memory back.
                if self.closed:
                    return
                near = not self.later
                guess = None if near else self.later.popleft()
                self.guessing = guess
            if near:
                guess = self.guessing = self.stock.next()
                if not guess:
                    continue
            self.step_aside()
            rested = time.monotonic()
            if not guess.role and engine is None:
                with suppress(Exception):       # Too little memory after all, for example.
                    engine = self.engine.understudy()
                if engine is None:
                    with self.wake:             # Then the main thread does it, in quiet moments.
                        if near:
                            self.stock.back()
                        else:
                            self.later.appendleft(guess)
                        self.helper, self.guessing = 'none', None
                        self.wake.notify_all()
                    return
            with suppress(Exception):           # A guess that fails costs nothing. The line is made when it comes.
                self.work_ahead(guess, engine, near=near)
            self.guessing = None
            if near and self.player.ready:      # Leave at least half of the time to the game.
                with self.wake:
                    if not (self.later or self.closed):
                        self.wake.wait(min(5, time.monotonic()-rested))

    def may_stock(self, alone=False):
        return self.stock is not None and self.stock.allowed(alone)

    def prepared(self, request):
        """The first words of this line exist already."""
        if request.role and self.studio:
            job, _ = next(self.beats(request), (None, None))
            return job is None or self.studio.cached(job)
        line = next(self.plan(request), None)
        return line is None or self.engine.prepared(*self.words(line, request))

    def work_ahead(self, request, engine, longest=400, near=False):
        """Make the first seconds of one line. The rest follows while they are being spoken.

        near: for a quest that may or may not come. It waits on disk and gives way to everything.
        """
        def needed():
            return self.closed or self.jobs or self.hints or self.tasks or self.working or near and not self.stock.quiet()
        if request.role and self.studio:
            if self.studio.ready:
                job, _ = next(self.beats(request), (None, None))
                if job and not self.studio.cached(job):
                    try:
                        self.studio.make(job, needed)
                    except InterruptedError:
                        if near:
                            self.stock.back()
                    except (RuntimeError, TimeoutError):
                        pass
            return
        seconds = bad = 0
        for line in self.plan(request):
            if engine is not self.engine:
                self.step_aside()
            words = self.words(line, request)
            if self.closed or engine is self.engine and needed() or len(words[0]) > longest or not engine.ready(request.sid):
                return
            if near and needed():
                return self.stock.back()
            try:
                seconds += len(engine.speech(*words, hold=not near))/48000
            except Exception:       # It will be left out.
                bad += 1
                if bad == TRIES:
                    return
            if seconds > 2.2:
                return

    def perform(self, telling):
        if telling.beats:
            telling.restart(self.act(telling))
        bad, fault = 0, None
        while telling.line and not telling.cancelled():
            if self.player.ahead > AHEAD:
                time.sleep(.05)
                continue
            line = telling.line
            try:
                pcm = self.render(line, telling.request)
            except Exception as exc:    # It costs only this piece, unless the voice itself has failed.
                bad, fault = bad+1, exc
                if bad == TRIES or not self.engine.ready():
                    raise
            else:
                bad = 0
                telling.publish(pcm, line.text, line.pause)
            telling.advance()
        if fault and telling.first:     # Nothing of it could be spoken.
            raise fault

    def beats(self, request):
        """The jobs for the GPU voice, each with its words as written."""
        for job in direction.plan(request.text, request.role, request.speed, request.register, request.strength):
            pause, written = job.pop('pause'), job['text']
            yield dict(job, text=pronounce(written, self.rules), engine=request.role.get('engine', 'Live')), (written, pause)

    def act(self, telling):
        """Speak with the GPU voice. Return whatever text it could not deliver."""
        while telling.beats:
            job, (written, pause) = telling.beats[0]
            pcm = self.studio.shelved(job)
            if pcm is None and not self.studio.ready:
                return self.rest(telling)
            heard = []
            try:
                if pcm is None:
                    def live(stream, text=written, pause=pause, heard=heard):
                        heard.append(True)
                        telling.publish(stream, text, pause)
                    path = self.studio.make(job, telling.cancelled, live, Depth(telling.request.pitch))
                    pcm = read_pcm(path) if path else None
                if pcm:
                    telling.publish(shifted(pcm, telling.request.pitch), written, pause)
            except InterruptedError:
                return ''
            except Exception as exc:
                self.tell('studio_error', str(exc))
                if heard:       # Part of this beat may already have been heard. Carry on after it.
                    telling.beats.popleft()
                return self.rest(telling)
            telling.beats.popleft()
            while not telling.cancelled() and self.player.ahead > AHEAD:
                time.sleep(.05)
            if telling.cancelled():
                return ''
        return ''

    @staticmethod
    def rest(telling):
        left = ' '.join(written for _, (written, _) in telling.beats)
        telling.beats = None
        return left
