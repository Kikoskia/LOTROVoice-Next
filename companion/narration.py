"""Turns dialogue into speech: one synthesis thread feeding one player.

Two promises hold everywhere. A line that has started is never chopped off by
something the listener did not ask for. And if the expressive GPU voice is slow,
busy or fails, the Standard voice takes over instead of leaving a silence.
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
from ensemble import NAMES
from performance import direct, speakable
from player import Clip
from voice import read_pcm

AHEAD = 24      # Seconds of finished speech to keep in hand. More would waste CPU.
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
    id: int = field(default_factory=lambda: next(ids))

    @property
    def voice(self):
        return self.role['actor'].replace('_', ' ') if self.role else NAMES[self.sid]


class Narrator:
    def __init__(self, engine, player, notify, studio=None):
        self.engine, self.player, self.notify, self.studio = engine, player, notify, studio
        self.jobs = deque()
        self.hints = deque(maxlen=1)
        self.later = deque(maxlen=12)   # Lines that will probably be needed soon.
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
            self.jobs.append((self.epoch, request))
            self.wake.notify_all()
        return request

    def prepare(self, request):
        """Render the opening of a line that will probably be confirmed in a moment."""
        with self.wake:
            self.hints.append(request)
            self.wake.notify_all()

    def foresee(self, requests):
        """Render the openings of lines that are likely to come up, whenever there is time.

        Anything else that can wait for a quiet moment may be handed over as a function.
        """
        with self.wake:
            self.later.clear()
            self.later.extend(requests)
            self.wake.notify_all()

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
        return (speakable(pronounce(line.text, self.rules)), request.sid, line.tempo, line.level, 0,
                round(line.pitch+request.pitch, 2))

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
                    if self.later and self.leisure:
                        break
                    self.wake.wait(.25 if self.later else None)
                if self.closed:
                    return
                task = self.tasks.popleft() if self.tasks else None
                job = self.jobs.popleft() if not task and self.jobs else None
                hint = self.hints.popleft() if not task and not job and self.hints else None
                guess = self.later.popleft() if not (task or job or hint) and self.later else None
                self.working = job[1] if job else None
            try:
                if task:
                    task()
                elif job:
                    self.perform(*job)
                elif hint and not hint.role:
                    for line in islice(self.plan(hint), 1):
                        self.render(line, hint)
                elif guess:
                    guess() if callable(guess) else self.work_ahead(guess)
            except Exception as exc:
                if job and job[0] == self.epoch or task:
                    self.tell('error', str(exc))
            finally:
                self.working = None
                if job:
                    self.tell('rendered', job[1])

    def work_ahead(self, request):
        """Make the first seconds of one line. The rest follows while they are being spoken."""
        def needed():
            return self.closed or self.jobs or self.hints or self.tasks
        if request.role and self.studio:
            if self.studio.ready:
                job, _ = next(self.beats(request), (None, None))
                if job and not self.studio.cached(job):
                    with suppress(InterruptedError, RuntimeError, TimeoutError):
                        self.studio.make(job, needed)
            return
        seconds = 0
        for line in self.plan(request):
            if needed():
                self.later.appendleft(request)
                return
            seconds += len(self.render(line, request))/48000
            if seconds > 2.2:
                return

    def perform(self, epoch, request):
        def cancelled():
            return epoch != self.epoch or self.closed
        if cancelled():
            return
        spoken = 0      # Position in the original text, for the highlight.

        def publish(source, text, pause):
            nonlocal spoken
            at = request.text.find(text[:40], spoken)
            at = spoken if at < 0 else at
            span = (at, min(len(request.text), at+len(text)))
            spoken = span[1]
            first = publish.first
            publish.first = False

            def started():
                self.playing = request
                if first and request.on_play:
                    request.on_play()
                self.tell('line', (request, span))
            with self.wake:     # A stop that arrives now must not be followed by sound.
                if not cancelled():
                    self.player.add(Clip(source, pause, epoch, started))
        publish.first = True

        remaining = request.text
        if request.role and self.studio:
            remaining = self.act(request, publish, cancelled)
        if not remaining:
            return
        for line in self.plan(request, remaining):
            while not cancelled() and self.player.ahead > AHEAD:
                time.sleep(.05)
            if cancelled():
                return
            publish(self.render(line, request), line.text, line.pause)

    def beats(self, request):
        """The jobs for the GPU voice, each with its words as written."""
        for job in direction.plan(request.text, request.role, request.speed, request.register, request.strength):
            pause, written = job.pop('pause'), job['text']
            yield dict(job, text=pronounce(written, self.rules), engine=request.role.get('engine', 'Live')), (written, pause)

    def act(self, request, publish, cancelled):
        """Speak with the GPU voice. Return whatever text it could not deliver."""
        jobs = list(self.beats(request))
        texts = [written for _, (written, _) in jobs]
        for i, (job, (written, pause)) in enumerate(jobs):
            left = ' '.join(texts[i:])
            pcm = self.studio.shelved(job)
            if pcm is None and not self.studio.ready:
                return left
            heard = []
            try:
                if pcm is None:
                    def live(stream, text=written, pause=pause, heard=heard):
                        heard.append(True)
                        publish(stream, text, pause)
                    path = self.studio.make(job, cancelled, live)
                    pcm = read_pcm(path) if path else None
                if pcm and not cancelled():
                    publish(pcm, written, pause)
            except InterruptedError:
                return ''
            except Exception as exc:
                self.tell('studio_error', str(exc))
                # Part of this beat may already have been heard. Carry on after it.
                return ' '.join(texts[i+bool(heard):])
            while not cancelled() and self.player.ahead > AHEAD:
                time.sleep(.05)
            if cancelled():
                return ''
        return ''
