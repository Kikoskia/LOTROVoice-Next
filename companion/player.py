"""One continuous voice output.

Everything the app says goes through a single open device. Sentences are laid
end to end with real pauses, level changes are ramped and every interruption
fades, so nothing clicks, drops out or stops in the middle of a sound.
"""
from collections import deque
from contextlib import suppress
import queue
import sys
import threading
import time

from live_audio import prioritise

RATE = 24000
BLOCK = 480            # 20 ms
RELEASE = 25           # Seconds of silence before the device is handed back.
IDLE, BUSY = 1, 8      # Blocks the device may hold. Few while silent, so that speech starts at once.
SOON, FADE = 28, 5     # A sentence makes way within this many blocks, and fades over the last few.
FORGET = 20            # Seconds without a device after which waiting speech is dropped.
PREBUFFER = .35        # Seconds to hold of a live stream before it may start.


class Clip:
    """Finished PCM, or a live stream that is still being generated."""
    def __init__(self, source, pause=0, token=None, on_start=None, on_end=None):
        self.source, self.pause, self.token = source, pause, token
        self.on_start, self.on_end = on_start, on_end
        self.stream = hasattr(source, 'blocks')
        self.data = bytearray() if self.stream else bytearray(source)
        self.complete = not self.stream
        self.started = False

    def fill(self):
        while not self.complete:
            try:
                block = self.source.blocks.get_nowait()
            except queue.Empty:
                return
            if block is None:
                self.complete = True
            else:
                self.data += block

    def available(self):
        return self.complete or self.seconds >= (self.source.reserve() if hasattr(self.source, 'reserve') else PREBUFFER)

    def breath(self):
        """The voice falls behind, and this is the last quiet moment in hand. Better to wait here than within a word."""
        if self.complete or not hasattr(self.source, 'late') or self.seconds > 1.6 or not self.source.late(self.seconds):
            return False
        import numpy as np
        x = np.frombuffer(bytes(self.data[:len(self.data)//(2*BLOCK)*2*BLOCK]), '<i2').astype(np.float32).reshape(-1, BLOCK)
        if len(x) < 2:
            return False
        quiet = np.sqrt((x*x).mean(axis=1)) < 260
        pairs = quiet[:-1] & quiet[1:]
        return bool(pairs[0] and not pairs[6:].any())

    @property
    def seconds(self):
        return len(self.data)/2/RATE


class Player:
    def __init__(self, open_sink, notify=lambda kind, value=None: None, clock=time.monotonic):
        self.open_sink, self.notify, self.clock = open_sink, notify, clock
        self.volume = 85
        self.level = 0.             # Loudness of the block just written, for the meter.
        self.clips = deque()
        self.current = None
        self.paused = False
        self.cut = 0                # Blocks left in a fade that ends with a discard.
        self.fade = 0
        self.rest = 0               # Blocks of silence still owed before the next clip.
        self.gate = 0.              # Smoothed output gain.
        self.sink = None
        self.gain = 1.
        self.ready = False          # Keep the device open and running, because speech may come any moment.
        self.ending = 0             # Blocks until the fade that makes way for something new.
        self.begun = None           # A clip whose first sound the device has not taken yet.
        self.unheard = deque()      # Blocks that a vanished device never played.
        self.changed = False
        self.closed = False
        self.wake = threading.Condition(threading.RLock())

    def start(self):
        threading.Thread(target=self.run, name='playback', daemon=True).start()
        return self

    # Called from any thread.
    def add(self, clip):
        with self.wake:
            self.clips.append(clip)
            self.wake.notify_all()

    def stop(self, fade=.09):
        """Fade out whatever is audible and drop the rest."""
        with self.wake:
            self.clips.clear()
            self.unheard.clear()
            self.paused = False
            self.ending = 0
            if self.current is not None and not self.cut:
                self.cut = self.fade = max(1, round(fade*RATE/BLOCK))
            self.rest = 0
            self.wake.notify_all()

    def finish_line(self):
        """Make way for something new: stop between two words, within a moment.

        What is left of a sentence that ends soon anyway is always heard.
        """
        import numpy as np
        with self.wake:
            self.clips.clear()
            clip = self.current
            if self.paused:
                self.stop()
            elif clip is not None and not self.ending and not self.cut:
                clip.fill()
                blocks = len(clip.data)//(2*BLOCK)
                if clip.complete and blocks <= SOON:
                    return
                blocks = min(blocks, SOON)
                if blocks < FADE+3:
                    self.cut = self.fade = FADE
                    return
                x = np.frombuffer(bytes(clip.data[:2*BLOCK*blocks]), '<i2').reshape(blocks, BLOCK).astype(np.float32)
                energy = (x*x).mean(axis=1)
                # The quietest 40 ms ahead. Of two alike the earlier one is better.
                calm = (energy[FADE:-1]+energy[FADE+1:]+100.)*(1+np.arange(blocks-FADE-1)/SOON)
                self.ending = int(calm.argmin())+1

    def keep_ready(self, on):
        with self.wake:
            self.ready = on
            self.wake.notify_all()

    def pause(self, held=True):
        with self.wake:
            self.paused = held
            self.wake.notify_all()

    @property
    def busy(self):
        return self.current is not None or bool(self.clips)

    @property
    def ahead(self):
        """Seconds of speech still waiting to be heard. A sentence that is making way hardly counts."""
        with self.wake:
            for clip in self.clips:     # What a stream holds counts as well, even while it waits for its turn.
                clip.fill()
            waiting = sum(c.seconds for c in self.clips)
            if self.current is not None:
                left = self.cut or self.ending+FADE if self.cut or self.ending else None
                waiting += self.current.seconds if left is None else min(self.current.seconds, left*BLOCK/RATE)
            return waiting

    def close(self):
        with self.wake:
            self.closed = True
            self.wake.notify_all()

    # Playback thread only.
    def next_block(self):
        """Return one block of samples and whether anything is still going on."""
        import numpy as np
        silence = np.zeros(BLOCK, dtype=np.float32)
        ended = None
        with self.wake:
            if self.current is None and self.clips and not self.paused:
                head = self.clips[0]
                head.fill()
                if self.rest <= 0 and head.available():
                    self.current = self.clips.popleft()
            clip = self.current
            target = 0. if (self.paused or self.cut) else 1.
            if clip is None or (self.paused and self.gate < .001):
                # A late sentence uses up the pause that was due before it.
                if clip is None and self.rest > 0:
                    self.rest -= 1
                self.level = 0.
                if clip is not None and self.cut:
                    ended = self._discard()
                block = silence
            else:
                clip.fill()
                waits = clip.started and not self.cut and not self.ending and clip.breath()
                if not clip.started:
                    clip.started = True
                    self.begun = clip
                    self.gate = target
                raw = b'' if waits else bytes(clip.data[:2*BLOCK])
                del clip.data[:len(raw)]
                x = np.frombuffer(raw, '<i2').astype(np.float32)
                starved = not clip.complete and (waits or not clip.data)
                if starved and len(x):      # Soften a stream that ran dry in the middle of a word.
                    n = min(len(x), 120)
                    x[-n:] *= np.linspace(1, 0, n, dtype=np.float32)
                x = np.concatenate((x, silence[len(x):]))
                step = (BLOCK/RATE)/.06 if not self.cut else 1/self.fade
                goal = max(target, self.gate-step) if target < self.gate else min(target, self.gate+step)
                x = x*np.linspace(self.gate, goal, BLOCK, dtype=np.float32)
                self.gate = goal
                block = x
                self.level = float(np.sqrt(np.mean(x*x)))/32768
                if self.ending and not self.cut:
                    self.ending -= 1
                    if not self.ending:
                        self.cut, self.fade = FADE+1, FADE
                if self.cut:
                    self.cut -= 1
                    if self.cut <= 0 or self.gate <= 0:
                        ended = self._discard()
                elif starved:
                    # Wait for a real reserve instead of stuttering block by block.
                    self.gate = 0.
                    self.clips.appendleft(clip)
                    self.current = None
                elif clip.complete and not clip.data:
                    ended = clip
                    self.current = None
                    self.ending = 0
                    self.rest = round(clip.pause*RATE/1000/BLOCK)
            active = self.current is not None or bool(self.clips) or self.rest > 0
        if ended and ended.on_end:
            self.call(ended.on_end)
        return block, active

    def taken(self, block):
        """The device accepted this block. Only real sound proves that a line has begun."""
        clip = self.begun
        if clip is not None and block.any():
            self.begun = None
            if clip.on_start:
                self.call(clip.on_start)

    def _discard(self):
        clip, self.current = self.current, None
        if clip is self.begun:
            self.begun = None
        self.cut = self.ending = 0
        self.gate = 0.
        self.rest = 4
        return clip

    def _open(self):
        self.sink = self.open_sink()
        self.gain = self.volume/100
        # Let amplifiers and wireless headsets wake up before the first word.
        for _ in range(5):
            self.sink.write(bytes(2*BLOCK))

    def _write(self, block, active):
        import numpy as np
        if hasattr(self.sink, 'depth'):
            self.sink.depth = BUSY if active and not self.paused else IDLE
        while True:
            with self.wake:
                left = self.unheard[0] if self.unheard else None
            if left is None:
                break
            self.sink.write(left)       # It stays in hand until the device has taken it.
            with self.wake:
                if self.unheard and self.unheard[0] is left:
                    self.unheard.popleft()
        goal = self.volume/100
        ramp = np.linspace(self.gain, goal, BLOCK, dtype=np.float32)
        self.gain = goal
        self.sink.write(np.clip(block*ramp, -32767, 32767).astype('<i2').tobytes())

    def _release(self):
        sink, self.sink = self.sink, None
        if sink:
            with suppress(Exception):
                left = [b for b in sink.close() or () if any(b)]
                self.unheard.extendleft(reversed(left))

    def reopen(self):
        """Use a newly chosen device from the next block on."""
        with self.wake:
            self.changed = True

    def call(self, action, *values):
        """Nothing a listener does may end the playback thread."""
        try:
            action(*values)
        except Exception:
            sys.excepthook(*sys.exc_info())

    def run(self):
        with suppress(OSError, AttributeError):
            prioritise()
        quiet = checked = self.clock()
        was_busy = active = False
        block = None
        since = None            # When speech began to wait for a device.
        lost = refused = False  # The device is missing. Or it opens, but turns real sound away.
        while not self.closed:
            with self.wake:
                if self.changed:
                    self.changed = False
                    self._release()
                while self.sink is None and block is None and not self.closed and not self.ready and (
                        self.paused or not self.busy):
                    self.wake.wait(.5)
                    quiet = self.clock()
            if self.closed:
                break
            try:
                now = self.clock()
                if self.sink is None:
                    self._open()
                    checked = now
                elif now-checked > .5 and hasattr(self.sink, 'moved'):
                    checked = now
                    if self.sink.moved():       # Headphones, for example. What was not heard yet moves along.
                        self._release()
                        self._open()
                if block is None:
                    block, active = self.next_block()
                self._write(block, active)
                self.taken(block)
                if block.any():
                    since, refused = None, False
                if lost and not refused:
                    lost = False
                    self.call(self.notify, 'audio_ok')
                block = None
            except Exception as exc:
                # Unplugged or busy. Keep the unheard sound and try again shortly.
                refused = refused or block is not None and bool(block.any())
                self._release()
                now = self.clock()
                waiting = self.busy or self.begun is not None
                if not waiting:
                    since = None
                elif since is None:
                    since = now
                if not lost and (waiting or self.ready):
                    lost = True
                    self.call(self.notify, 'audio_error', str(exc))
                with self.wake:
                    if self.cut:
                        self._discard()
                    if waiting and now-since > FORGET:      # Nobody wants to hear this minutes later.
                        self.clips.clear()
                        self.unheard.clear()
                        self._discard()
                        self.begun = block = None
                        since, was_busy = None, False
                        self.call(self.notify, 'silent')
                    if not self.busy and self.begun is None:
                        block = None
                        self.unheard.clear()
                    self.wake.wait(1. if waiting or self.ready else .2)
                continue
            now = self.clock()
            if active and not self.paused:
                quiet, was_busy = now, True
            elif was_busy and not self.busy and now-quiet > .2:
                was_busy = False
                self.call(self.notify, 'silent')
            if now-quiet > RELEASE and not self.ready:
                self._release()
        self._release()
