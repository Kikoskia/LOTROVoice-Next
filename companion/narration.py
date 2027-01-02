"""Turns dialogue into speech: one thread that makes it, feeding one player.

Two promises hold everywhere. A line that has started is never chopped off by something the
listener did not ask for. And the first passage is heard while it is still being made, so
nobody waits, however long the quest is.
"""
from collections import deque
from dataclasses import dataclass, field
from itertools import count
import sys
import threading
import time

from dialogue import pronounce
from ensemble import NAMES
from live_audio import Stream
from names import spoken
from performance import perform, speakable
from player import Clip

AHEAD = 9       # Seconds of finished speech to keep in hand. A new quest must not wait for the end of an old one.
SHORT = 1.5     # With less than this in hand there is no time to choose between takes.
TRIES = 3       # Pieces in a row that cannot be spoken. Then it is the voice that fails, and not the text.
ids = count(1)


@dataclass
class Request:
    text: str
    sid: int = 0
    name: str = ''
    pitch: float = 0.
    mode: str = 'Follow dialogue'
    strength: float = .85
    speed: float = 1.
    temper: object = None   # Who is speaking, see feelings.temper.
    before: object = None   # What they felt when they were last heard.
    feeling: object = None  # What they feel at the end of this.
    on_play: object = None
    sample: bool = False    # Played from the app to hear a voice, not read from the game.
    line: int = 0           # Its place in the quest library, when that is certain.
    more: bool = False      # It goes on from the one before.
    epoch: int = None       # Which one it was given in, see Narrator.epoch.
    id: int = field(default_factory=lambda: next(ids))

    @property
    def voice(self):
        return NAMES[self.sid]


class Telling:
    """One request on its way to the speakers, and how far it has come."""
    def __init__(self, narrator, epoch, request):
        self.narrator, self.epoch, self.request = narrator, epoch, request
        self.spoken = 0             # Position in the original text, for the highlight.
        self.first = True
        self.after = ''             # The key of the passage before.
        lines, request.feeling = perform(request.text, request.temper, request.speed, request.mode, request.strength, request.before)
        self.lines = deque(lines)

    @property
    def what(self):
        """What the engine is asked for, which is also how it remembers the result."""
        line, request = self.lines[0], self.request
        return (speakable(spoken(pronounce(line.text, self.narrator.rules), self.narrator.rules)), request.sid, line.tempo, line.level, line.energy, line.rest,
                round(max(-4., min(4., request.pitch)), 2), self.after)

    def advance(self):
        self.after = self.narrator.engine.key(*self.what)
        self.lines.popleft()

    @property
    def finished(self):
        return not self.lines

    def cancelled(self):
        return self.epoch != self.narrator.epoch or self.narrator.closed

    def publish(self, source):
        narrator, request, line = self.narrator, self.request, self.lines[0]
        at = request.text.find(line.text[:40], self.spoken)
        at = self.spoken if at < 0 else at
        span = at, min(len(request.text), at+len(line.text))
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
            narrator.player.add(Clip(source, line.pause, request, started))
        if first:
            narrator.tell('made', request)


class Narrator:
    def __init__(self, engine, player, notify):
        self.engine, self.player, self.notify = engine, player, notify
        self.jobs = deque()
        self.tasks = deque()
        self.soon = None            # A request that is likely to come in a moment.
        self.epoch = 0              # Changes when the current text is replaced.
        self.rules = {}             # Pronunciations. Applied to speech, never to the page.
        self.working = None
        self.playing = None
        self.closed = False
        self.wake = threading.Condition()
        self.thread = threading.Thread(target=self.run, name='narration', daemon=True)
        self.thread.start()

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
            self.soon = None        # This is it, or something else is wanted more.
            if policy != 'queue':
                self.epoch += 1
                self.jobs.clear()
                if policy == 'now':
                    self.player.stop()
                else:
                    self.player.finish_line()
            waiting = policy == 'queue' and (self.jobs or self.working)
            request.epoch = self.epoch
            telling = Telling(self, self.epoch, request)
            if not waiting:
                self.hand_over(telling)
            if not telling.finished:
                self.jobs.append(telling)
            self.wake.notify_all()
        return request

    def prepare(self, request):
        """Have the opening of this at hand, because it will be wanted in a moment."""
        with self.wake:
            self.soon = request
            self.wake.notify_all()

    def get_ready(self):
        """Does that, unless something else is wanted by now. Says whether there was anything to do."""
        request, self.soon = self.soon, None
        if not request or not self.engine.ready():
            return False
        telling = Telling(self, self.epoch, request)
        if telling.finished:        # There is not a single word in it.
            return True
        what = telling.what
        def other():
            jobs = list(self.jobs)
            return self.closed or bool(jobs) and jobs[-1].first and jobs[-1].what != what
        try:
            self.engine.prepare(*what, cancelled=other)
        except Exception:
            pass        # It is made once more when it is really wanted, and a fault is told then.
        return True

    def hand_over(self, telling):
        """Pass on what exists already, such as a quest that was heard before. That needs no engine."""
        while not telling.finished and self.player.ahead < 4:
            pcm = self.engine.shelved(*telling.what)
            if not pcm:
                return
            telling.publish(pcm)
            telling.advance()

    def call(self, task):
        """Run something on the synthesis thread, such as opening the model."""
        with self.wake:
            self.tasks.append(task)
            self.wake.notify_all()

    def stop(self):
        with self.wake:
            self.epoch += 1
            self.jobs.clear()
            self.player.stop()
            self.playing = None
            self.wake.notify_all()

    def close(self):
        self.stop()
        with self.wake:
            self.closed = True
            self.wake.notify_all()
        # The program must not end while this one is inside the voice library. It stops within a piece of 80 ms.
        if self.thread is not threading.current_thread():
            self.thread.join(3)

    def tell(self, kind, value=None):
        """Nothing a listener does may end the synthesis thread."""
        try:
            self.notify(kind, value)
        except Exception:
            sys.excepthook(*sys.exc_info())

    def run(self):
        while True:
            with self.wake:
                while not (self.closed or self.tasks or self.jobs or self.soon):
                    self.wake.wait()
                if self.closed:
                    return
                task = self.tasks.popleft() if self.tasks else None
                job = self.jobs.popleft() if not task and self.jobs else None
                self.working = job.request if job else None
            try:
                if task:
                    task()
                elif job:
                    self.perform(job)
                else:
                    self.get_ready()
            except Exception as exc:
                if not job or job.epoch == self.epoch:
                    self.tell('error', str(exc))
            finally:
                self.working = None
                if job:
                    self.tell('rendered', job.request)

    def perform(self, telling):
        bad, fault = 0, None
        while not telling.finished and not telling.cancelled():
            if self.player.ahead > AHEAD:
                if not self.get_ready():
                    time.sleep(.05)
                continue
            try:
                self.passage(telling)
                bad = 0
            except Exception as exc:    # It costs only this piece, unless the voice itself has failed.
                bad, fault = bad+1, exc
                if bad == TRIES or not self.engine.ready():
                    raise
            telling.advance()
        if fault and telling.first:     # Nothing of it could be spoken.
            raise fault

    def passage(self, telling):
        what = telling.what
        pcm = self.engine.shelved(*what)
        if pcm or self.player.ahead > SHORT:
            pcm = pcm or self.engine.speech(*what, hurry=lambda: self.player.ahead < SHORT, cancelled=telling.cancelled)
            return pcm and telling.publish(pcm)
        # Somebody waits. So it is heard as it is made.
        stream = Stream(len(what[0])/15, self.engine.pace)
        begun = False
        try:
            for block in self.engine.live(*what, cancelled=telling.cancelled):
                if telling.cancelled():
                    return
                if block:
                    stream.put(block)
                    if not begun:
                        begun = True
                        telling.publish(stream)
        finally:
            stream.finish()
