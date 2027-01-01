"""Turns dialogue into speech: one synthesis thread feeding one player.

Two promises hold everywhere. A line that has started is never chopped off by
something the listener did not ask for. And if the expressive GPU voice is slow,
busy or fails, the Standard voice takes over instead of leaving a silence.
"""
from collections import deque
from dataclasses import dataclass, field
from itertools import count
import threading
import time
import wave

import direction
from dialogue import pronounce
from ensemble import NAMES
from performance import direct, speakable
from player import Clip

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


def pcm(path):
    with wave.open(str(path), 'rb') as w:
        return w.readframes(w.getnframes())


class Narrator:
    def __init__(self, engine, player, notify, studio=None):
        self.engine, self.player, self.notify, self.studio = engine, player, notify, studio
        self.jobs = deque()
        self.hints = deque(maxlen=1)
        self.tasks = deque()
        self.epoch = 0              # Changes when the current text is replaced.
        self.halts = 0              # Changes when the listener wants silence now.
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
        """policy: 'now' interrupts with a fade, 'switch' lets the sentence end first,
        'queue' waits for everything already promised."""
        with self.wake:
            if policy != 'queue':
                self.epoch += 1
                self.jobs.clear()
                if policy == 'now':
                    self.halts += 1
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

    def call(self, task):
        """Run something on the synthesis thread, such as opening the model."""
        with self.wake:
            self.tasks.append(task)
            self.wake.notify_all()

    def stop(self):
        with self.wake:
            self.epoch += 1
            self.halts += 1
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

    def render(self, line, request):
        return self.engine.make(speakable(pronounce(line.text, self.rules)), request.sid, line.tempo, line.level, 0,
                                round(line.pitch+request.pitch, 2))

    def plan(self, request, text=None):
        return direct(text or request.text, request.speed, request.mode, request.register, request.strength)

    def run(self):
        while True:
            with self.wake:
                while not (self.closed or self.tasks or self.jobs or self.hints):
                    self.wake.wait()
                if self.closed:
                    return
                task = self.tasks.popleft() if self.tasks else None
                job = self.jobs.popleft() if not task and self.jobs else None
                hint = self.hints.popleft() if not task and not job and self.hints else None
                self.working = job[1] if job else None
            try:
                if task:
                    task()
                elif job:
                    self.perform(*job)
                elif hint and not hint.role:
                    first = next(self.plan(hint), None)
                    if first:
                        self.render(first, hint)
            except Exception as exc:
                if job and job[0] == self.epoch or task:
                    self.notify('error', str(exc))
            finally:
                self.working = None
                if job:
                    self.notify('rendered', job[1])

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
                self.notify('line', (request, span))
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
            path = self.render(line, request)
            if cancelled():
                return
            publish(pcm(path), line.text, line.pause)

    def act(self, request, publish, cancelled):
        """Speak with the GPU voice. Return whatever text it could not deliver."""
        halts = self.halts
        jobs = list(direction.plan(request.text, request.role, request.speed,
                                   request.register, request.strength))
        texts = [job['text'] for job in jobs]
        for i, job in enumerate(jobs):
            left = ' '.join(texts[i:])
            pause, written = job.pop('pause'), job['text']
            job['text'] = pronounce(written, self.rules)
            job['engine'] = request.role.get('engine', 'Live')
            if not self.studio.cached(job) and not self.studio.ready:
                return left
            heard = []
            try:
                def live(stream, text=written, pause=pause):
                    heard.append(True)
                    publish(stream, text, pause)
                def halted(heard=heard):
                    # New dialogue may not chop a beat that is already audible.
                    return halts != self.halts or self.closed or cancelled() and not heard
                path = self.studio.make(job, halted, live)
                if path is not None and not cancelled():
                    publish(pcm(path), written, pause)
            except InterruptedError:
                return ''
            except Exception as exc:
                self.notify('studio_error', str(exc))
                # Part of this beat may already have been heard. Carry on after it.
                return ' '.join(texts[i+bool(heard):])
            while not cancelled() and self.player.ahead > AHEAD:
                time.sleep(.05)
            if cancelled():
                return ''
        return ''
