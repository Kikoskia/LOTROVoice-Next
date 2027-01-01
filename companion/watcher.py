"""Watches the game for quest dialogue. No interface code and no speech code here.

One thread captures, reads and remembers layouts. It reports three things: a
dialogue that looks likely (sighted), a dialogue that has been read twice and
agrees (dialogue), and its own state for the status line.
"""
import asyncio
from collections import deque
import threading
import time
import zlib

from dialogue import StableText, clean, speaker_name
from health import Monitor
import quest_index
import quest_panel
import screen
import vision

STALL = 15


class Watcher:
    def __init__(self, root, notify):
        self.notify = notify
        self.db = root/'reference.db'
        self.path = root/'learning'/'layouts-v2.json'
        self.monitor = Monitor(self.path.parent)
        self.learning = True
        self.region = self.name_region = None
        self.active = False
        self.closed = False
        self.state = ''
        self.detail = 'No scan yet'
        self.problem = ''
        self.window = None
        self.asked = deque()
        self.wake = threading.Condition()
        self.serial = 0
        self.beat = time.monotonic()
        self.reset()
        self.load()

    def load(self):
        self.memory = None
        try:
            previous = self.path.with_name('layouts-v1.json')
            if not self.path.exists() and previous.is_file():
                migrated = vision.Memory(previous)
                migrated.path = self.path
                migrated.commit(migrated.items)
            self.memory = vision.Memory(self.path)
        except (OSError, ValueError):
            self.problem = 'Saved layouts could not be opened. Clear them in Settings to start fresh.'

    def reset(self):
        """Forget what was on screen. What was already spoken stays remembered."""
        spoken, recent = (self.stable.spoken, self.stable.recent) if hasattr(self, 'stable') else (None, [])
        self.stable = vision.Stable()
        self.stable.spoken, self.stable.recent = spoken, recent
        self.fixed = StableText()
        self.signature = self.lookup = self.hinted = None
        self.next_frame = self.last_save = 0
        self.first_frame = None
        self.delay = .45

    # Called from any thread.
    def start(self):
        self.serial += 1
        self.beat = time.monotonic()
        threading.Thread(target=self.run, args=(self.serial,), name='watcher', daemon=True).start()

    def set_active(self, active):
        with self.wake:
            self.active = active
            self.stable.misses = 0
            if active and not self.monitor.active and self.memory is not None:
                self.monitor.start(len(self.memory.items))
            self.wake.notify_all()

    def ask(self, kind):
        """kind: 'read' for one immediate pass, or a 'quest' / 'ignore' correction."""
        with self.wake:
            self.asked.append(kind)
            self.wake.notify_all()

    def check(self):
        """Replace a thread stuck inside a Windows call. At most a few times."""
        if self.active and not self.closed and time.monotonic()-self.beat > STALL and self.serial < 4:
            self.detail = 'Capture stopped responding and was restarted'
            self.start()

    def clear(self):
        with self.wake:
            self.monitor.finish()
            for path in (self.path, self.path.with_name('layouts-v1.json'), self.monitor.path):
                path.unlink(missing_ok=True)
            self.memory = vision.Memory(self.path)
            self.problem = ''
            if self.active:
                self.monitor.start(0)

    def close(self):
        with self.wake:
            self.closed = True
            self.monitor.finish()
            self.wake.notify_all()

    # Watcher thread only.
    def run(self, serial):
        while not self.closed and serial == self.serial:
            with self.wake:
                kind = self.asked.popleft() if self.asked else None
            self.beat = time.monotonic()
            self.delay = .45
            try:
                if kind or self.active:
                    self.step(kind)
                    self.monitor.flush()
            except Exception as exc:
                self.detail = 'Scan failed. '+str(exc)[:140]
                self.stable.last = None
                self.monitor.observed('error', 0, 0)
                if self.monitor.errors >= 3:
                    self.delay = 1.8
                    self.report('problem')
            with self.wake:
                if not self.asked and not self.closed:
                    self.wake.wait(self.delay if self.active else None)

    def report(self, state):
        if state != self.state:
            self.state = state
            self.notify('watch', state)

    def step(self, kind):
        window = screen.game()
        self.monitor.set_state('scanning' if window else 'waiting')
        if not window:
            # Away from the game. Speech continues and nothing is forgotten.
            self.delay = .7
            self.report('waiting')
            return
        if window != self.window:
            self.window = window
            self.reset()
        if self.state != 'problem':     # A lasting problem clears only after a good scan.
            self.report('watching')
        if self.region and not kind in ('quest', 'ignore'):
            self.read_region(window, kind == 'read')
        else:
            self.read_panel(window, kind)
        self.report('watching')

    def read_region(self, window, manual):
        speaker = ''
        if self.name_region:
            crop = screen.capture(self.name_region)
            if crop is not None:
                speaker = speaker_name(asyncio.run(screen.recognize(crop)))
        speaker = speaker or screen.npc()
        image = screen.capture(self.region)
        if image is None:
            return
        raw = asyncio.run(screen.recognize(image))
        text = clean(raw)
        if quest_panel.unsafe(raw):
            self.detail = 'Private text or another window covers the reading area'
            return
        self.detail = f'Reading area · {len(text.split())} words'
        if screen.game() == window and text and (self.fixed.offer(text, speaker) or manual):
            self.notify('dialogue', (text, speaker, manual, time.monotonic()))

    def read_panel(self, window, kind):
        started = time.monotonic()
        image = screen.frame(window)
        if image is None:
            raise RuntimeError('The game window is too small or hidden')
        target = screen.npc()
        panel = quest_panel.locate(image)
        if panel and panel.covered:
            self.detail = 'Another window covers the quest. Close it to continue.'
            self.stable.update(None)
            return
        pixels = (image.crop(panel.body) if panel else image).tobytes('raw', 'BGRA')
        stamp = (image.size, panel, zlib.crc32(pixels), target)
        if not kind and stamp == self.signature and started < self.next_frame:
            self.monitor.observed('unchanged', time.monotonic()-started, 0)
            return
        page = image
        if panel:
            page = quest_panel.prepare(image, panel)
            pixels = page.tobytes('raw', 'BGRA')
        boxes = asyncio.run(screen.recognize(page, True, pixels))
        if screen.game() != window:
            return
        if panel:
            scene, reason = quest_panel.extract(boxes, image.size, panel, page.size, self.db, target, self.match)
        else:
            scene = vision.detect(boxes, image.size, self.db, target, self.match)
            reason = ('Text layout' if scene else 'No quest on screen' if boxes else
                      'No readable text. Check that English OCR is installed in Windows.')
        self.judge(scene, reason, stamp, started, len(boxes), kind)

    def match(self, db, text):
        if not self.lookup or self.lookup[0] != text:
            self.lookup = text, quest_index.match(db, text)
        return self.lookup[1]

    def judge(self, scene, reason, stamp, started, words, kind):
        now = time.monotonic()
        manual = kind is not None
        label = kind if kind in ('quest', 'ignore') else None
        self.monitor.observed(scene.source if scene else 'empty', now-started, words)
        self.signature = None
        self.detail = f'{reason} · {words} words · {round(1000*(now-started))} ms'
        stable, new = self.stable.update(scene, manual, now)
        if not stable or manual or self.first_frame is None:
            self.first_frame = started
        allowed = bool(scene) and (self.memory.decide(scene) if self.memory else scene.category == 'quest')
        if not stable:
            if not scene:
                self.signature, self.next_frame = stamp, now+1.8
            elif allowed and new:
                # Begin speaking preparations, then read again to be certain.
                if scene.text != self.hinted:
                    self.hinted = scene.text
                    self.notify('sighted', (scene.text, scene.npc))
                finished = scene.text.rstrip('»”’\"\' ').endswith(('.', '!', '?', '…'))
                self.delay = max(.05, (.2 if finished else .47)-(now-started))
            return
        if label == 'quest' and (scene.layout['veto'] or not scene.text or not any(scene.layout['cues'])
                                 and scene.source not in ('reference', 'quotation')):
            self.detail += ' · This does not look like dialogue, so nothing was changed'
            return
        if (self.learning or label) and self.memory and (
                label or now-self.last_save > 1.4 or scene.category == 'quest' and new):
            self.learn(scene, label)
            allowed = self.memory.decide(scene)
        self.signature, self.next_frame = stamp, now+2.5
        self.detail += ' · '+('Another window' if scene.layout['veto'] else 'Not a quest' if not allowed else
                              'Already read' if not new else 'Dialogue')
        if not (new and allowed and scene.text and label != 'ignore'):
            return
        text = scene.text if manual else vision.continuation(self.stable.spoken, scene)
        self.stable.accepted(scene, now)
        if text:
            self.monitor.counts['queued'] += 1
            self.notify('dialogue', (text, scene.npc, manual, self.first_frame))

    def learn(self, scene, label):
        try:
            if self.memory.add(scene, label):
                self.monitor.counts['writes'] += 1
                self.monitor.saved = len(self.memory.items)
            else:
                self.monitor.counts['duplicates'] += 1
            self.last_save = time.monotonic()
        except (ValueError, OSError):
            self.learning = False
            self.monitor.failed = True
            self.problem = 'New layouts cannot be saved. Reading continues without learning.'
