"""Speech: finished takes on a shelf, and the troupe that makes new ones."""
from collections import OrderedDict
from contextlib import suppress
import hashlib
import os
import queue
import sys
import tempfile
import threading
from pathlib import Path
from time import monotonic, sleep, time
import urllib.error
import urllib.request
import wave
import zlib

import troupe
from troupe import ROLES, install, installed, mend    # noqa: F401 - for those who only know this module


def download(url, target, limit, report, attempts=5):
    """Fetch a large file. Interruptions continue where they stopped, even in a later session."""
    for attempt in range(attempts):
        have = target.stat().st_size if target.exists() else 0
        request = urllib.request.Request(url, headers={'Range': f'bytes={have}-'} if have else {})
        try:
            with urllib.request.urlopen(request, timeout=45) as inp:
                if have and inp.status != 206:
                    have = 0
                total = have+int(inp.headers.get('Content-Length') or 350_000_000)
                with target.open('ab' if have else 'wb') as out:
                    while block := inp.read(1 << 20):
                        out.write(block)
                        have += len(block)
                        if have > limit:
                            raise ValueError('Unexpected model size')
                        report(have/total)
            if have >= total:
                return
        except urllib.error.HTTPError as exc:
            if exc.code == 416:     # Nothing is left to fetch.
                return
            if attempt == attempts-1:
                raise
        except OSError as exc:
            if attempt == attempts-1 or getattr(exc, 'errno', None) == 28:
                raise
        sleep(min(8, 1.5*2**attempt))
    raise OSError('urlopen: the connection ended early')


def threads():
    """Use enough cores to stay ahead of playback and leave the rest to the game."""
    return max(2, min(8, (os.cpu_count() or 4)//2+1))


def free_memory():
    """Bytes that programs can still use without slowing the computer down."""
    try:
        if sys.platform == 'win32':
            import ctypes
            state = (ctypes.c_uint64*8)()
            ctypes.cast(state, ctypes.POINTER(ctypes.c_uint32))[0] = 64
            return state[2] if ctypes.windll.kernel32.GlobalMemoryStatusEx(state) else 0
        with open('/proc/meminfo') as f:
            return next(int(line.split()[1])*1024 for line in f if line.startswith('MemAvailable'))
    except (OSError, StopIteration):
        return 0


def read_pcm(path):
    """The samples of a cached line, or None when the file is missing or damaged."""
    try:
        with wave.open(str(path), 'rb') as w:
            count = w.getnframes()
            if w.getparams()[:3] != (1, 2, 24000) or not count:
                return None
            pcm = w.readframes(count)
            return pcm if len(pcm) == 2*count else None
    except (OSError, EOFError, wave.Error, ValueError, OverflowError, MemoryError):
        return None


def write_pcm(path, pcm):
    fd, temp = tempfile.mkstemp(dir=path.parent, suffix='.part')
    os.close(fd)
    try:
        with wave.open(temp, 'wb') as w:
            w.setparams((1, 2, 24000, 0, 'NONE', ''))
            w.writeframes(pcm)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


class Shelf:
    """Finished speech: the latest in memory, everything on disk.

    Files are written, renewed and cleared away by a thread of its own, so that
    neither a slow disk nor a virus scanner ever holds up a sentence.
    """
    ROOM = 64*1024**2
    DISK = 1024**3

    def __init__(self, folder):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.held = OrderedDict()
        self.size = 0
        self.writes = 0
        self.work = queue.SimpleQueue()
        self.thread = None

    def path(self, key):
        return self.folder/(key+'.wav')

    def get(self, key):
        with self.lock:
            if key in self.held:
                self.held.move_to_end(key)
                return self.held[key]
        pcm = read_pcm(self.path(key))
        if pcm:
            self.hold(key, pcm)
            self.later(self.renew, key)
        return pcm

    def has(self, key):
        return key in self.held or self.path(key).is_file()

    def hold(self, key, pcm):
        with self.lock:
            self.size += len(pcm)-len(self.held.pop(key, b''))
            self.held[key] = pcm
            while self.size > self.ROOM and len(self.held) > 1:
                self.size -= len(self.held.popitem(last=False)[1])

    def put(self, key, pcm, hold=True):
        """hold: also in memory, because it will be heard in a moment."""
        if hold:
            self.hold(key, pcm)
        self.later(self.store, key, pcm)

    def later(self, task, *values):
        self.work.put((task, values))
        with self.lock:
            if self.thread is None:
                self.thread = threading.Thread(target=self.run, name='shelf', daemon=True)
                self.thread.start()

    def run(self):
        while True:
            task, values = self.work.get()
            with suppress(OSError):
                task(*values)

    def flush(self, timeout=5):
        """Wait until everything handed over so far is on disk."""
        done = threading.Event()
        self.later(done.set)
        done.wait(timeout)

    def renew(self, key):
        os.utime(self.path(key))

    def store(self, key, pcm):
        write_pcm(self.path(key), pcm)
        self.writes += 1
        if self.writes % 64 == 0:
            self.trim()

    def trim(self, limit=None):
        """Oldest first, until the folder fits. Unfinished files of a crash go as well."""
        limit = self.DISK if limit is None else limit
        files = []
        for p in self.folder.glob('*'):
            with suppress(OSError):
                st = p.stat()
                if p.suffix == '.part' and time()-st.st_mtime > 3600:
                    p.unlink()
                elif p.suffix == '.wav':
                    files.append((st.st_mtime_ns, p, st.st_size))
        size = sum(n for *_, n in files)
        for _, p, n in sorted(files):
            if size <= limit:
                break
            with suppress(OSError):
                p.unlink()
                size -= n


GOOD = 2.2      # A take that follows this well needs no rival, see director.strain. Measured: 2 takes on average, and bad ones are still replaced.
CLOSE = 2.      # Semitones from where a voice should begin that nobody minds.


class Engine:
    """Makes passages. They follow on from each other, so each one knows which came before."""
    TAKES = 5           # At most, for one passage.
    OPENINGS, SOON = 5, .5      # The same for the beginning of something that is waited for, and the seconds it may take.

    def __init__(self, root, shelf=None):
        self.root = root
        self.troupe = troupe.Troupe(root, threads())
        self.cache = root/'speech'
        self.shelf = shelf or Shelf(self.cache)
        self.sounds = OrderedDict()     # How the latest passages ended.
        self.early = None               # The key, first pieces and open take of a passage that will be wanted soon.
        self.speeds = {}                # How many letters per second of sound each voice speaks.
        self.pace = 4.                  # Seconds of speech made per second, updated as we go.

    def ready(self):
        return self.troupe.ready

    def warm(self, sid=0):
        """Open the model and have this voice at hand."""
        self.troupe.load()
        self.troupe.enter(sid)
        self.shelf.later(self.shelf.trim)

    @staticmethod
    def key(text, sid, tempo=1., level=0., energy=0., rest=400, pitch=0., after=''):
        """after: the key of the passage before, because another beginning leads to another take."""
        return hashlib.sha256(f'troupe-2|{sid}|{tempo}|{level}|{energy}|{rest}|{pitch}|{after}|{text}'.encode()).hexdigest()

    def shelved(self, *what):
        return self.shelf.get(self.key(*what))

    def finish(self, key, x, level, pitch, gain):
        """To the same loudness for everybody, and to the build of this character."""
        import numpy as np
        from depth import shifted
        x = x*10**((gain+level)/20)
        hot = np.abs(x) > .7
        x[hot] = np.sign(x[hot])*(.7+.28*np.tanh((np.abs(x[hot])-.7)/.28))      # Soft knee, so that a shout never crackles.
        pcm = shifted((x*32767).astype('<i2').tobytes(), pitch)
        self.shelf.put(key, pcm)
        return pcm

    def remember(self, key, sound, drift):
        """drift: how far from the usual loudness it was heard, or None when nobody knows any more."""
        sound.drift = drift
        self.sounds[key] = sound
        while len(self.sounds) > 60:
            self.sounds.popitem(last=False)

    def ending(self, key, home, pitch):
        """How the passage with this key sounds, before the build of the character was applied."""
        import numpy as np
        import director
        if key and key not in self.sounds:
            pcm = self.shelf.get(key)
            if not pcm:
                return None
            sound = director.Sound(np.frombuffer(pcm, '<i2').astype(np.float32)/32768, home+pitch)
            sound.start, sound.end, sound.middle = sound.start-pitch, sound.end-pitch, sound.middle-pitch
            self.remember(key, sound, None)
        return self.sounds.get(key)

    def speech(self, text, sid, tempo=1., level=0., energy=0., rest=400, pitch=0., after='', hurry=lambda: False, cancelled=lambda: False):
        """The take that follows on best, as 16-bit samples. hurry: the listener is about to wait, so be content with what there is.
        cancelled: nobody wants it any more. Then it ends at once, without a result."""
        import numpy as np
        import director
        key = self.key(text, sid, tempo, level, energy, rest, pitch, after)
        pcm = self.shelf.get(key)
        if pcm:
            return pcm
        phrasing = director.Phrasing(text, rest)
        before, best, lowest = self.ending(after, ROLES[sid].pitch, pitch), None, None
        for n in range(self.TAKES):
            began = monotonic()
            x = self.troupe.take(text, sid, tempo, zlib.crc32(text.encode()) % 9973+n, .7+.12*energy, cancelled=cancelled)
            if cancelled():
                return None
            x = director.trim(np.asarray(x))
            self.pace = .8*self.pace+.2*min(20., len(x)/24000/max(.01, monotonic()-began))
            if len(x) < 2400 or np.abs(x).max() < .005:
                continue
            sound = director.Sound(x, ROLES[sid].pitch)
            x, wrong, speed = director.phrased(x, phrasing)
            sound.speed = speed/tempo
            cost = director.strain(sound, ROLES[sid].pitch, before, energy, wrong)
            if best is None or cost < lowest:
                best, lowest, kept = x, cost, sound
            if cost < GOOD or hurry():
                break
        if best is None:
            raise ValueError('No usable speech was generated.')
        # The first passage was heard before anybody could know how loud it would be. Go back to normal little by little.
        drift = .6*(before.drift or 0.) if before else 0.
        self.remember(key, kept, drift)
        self.speeds[sid] = .7*self.speeds.get(sid, kept.speed)+.3*kept.speed
        return self.finish(key, best, level, pitch, director.LOUD+drift-kept.level)

    def prepare(self, *what, cancelled=lambda: False):
        """Choose the opening of a passage that will be wanted in a moment."""
        key = self.key(*what)
        if self.early and self.early[0] == key or self.shelf.get(key):
            return
        self.forgo()
        text, sid, tempo, _, energy, _, pitch, after = what
        parts, take = self.choose(text, sid, tempo, energy, self.ending(after, ROLES[sid].pitch, pitch), cancelled)
        if cancelled():
            take.close()
        else:
            self.early = key, parts, take

    def forgo(self):
        early, self.early = self.early, None
        if early:
            early[2].close()

    def choose(self, text, sid, tempo, energy, before, cancelled):
        """Begin several takes and keep the first one that starts where this voice belongs: its first pieces, and the open take.

        The same line can begin ten semitones higher or lower, and the first second tells where all of it will be.
        """
        import numpy as np
        import director
        began, best, lowest, parts = monotonic(), None, 0., []
        try:
            for n in range(self.OPENINGS):
                take = self.troupe.begin(text, sid, tempo, zlib.crc32(text.encode()) % 9973+n, .7+.12*energy)
                heard, seconds = [], 0.
                for x in take:
                    heard.append(np.asarray(x))
                    seconds += len(x)/24000
                    if seconds > 1 or cancelled():
                        break
                away = director.stray(np.concatenate(heard), ROLES[sid].pitch, before, energy) if heard else 99.
                away = 3. if away is None else away
                if best is None or away < lowest:
                    take, best, parts, lowest = best, take, heard, away
                if take is not None:
                    take.close()
                if lowest < CLOSE or cancelled() or monotonic()-began > self.SOON:
                    break
        except BaseException:
            if best is not None:
                best.close()
            raise
        return parts, best

    def opening(self, key, text, sid, tempo, energy, before, cancelled):
        """The first pieces of the chosen take, and the take itself. It may have been chosen already."""
        if self.early and self.early[0] == key:
            (_, parts, take), self.early = self.early, None
            return parts, take
        self.forgo()
        return self.choose(text, sid, tempo, energy, before, cancelled)

    def live(self, text, sid, tempo=1., level=0., energy=0., rest=400, pitch=0., after='', cancelled=lambda: False):
        """The same as it is being made, for a passage that somebody waits for. Yields 16-bit samples."""
        import numpy as np
        import director
        from depth import Depth
        began, role, phrasing = monotonic(), ROLES[sid], director.Phrasing(text, rest)
        key = self.key(text, sid, tempo, level, energy, rest, pitch, after)
        parts, take = self.opening(key, text, sid, tempo, energy, self.ending(after, role.pitch, pitch), cancelled)
        try:
            parts = list(parts)
            depth, flow, fader, out = Depth(pitch), director.Flow(
                phrasing, role.level, tempo*self.speeds.get(sid, director.SPEED)), director.Fader(role.level, level), []
            def sound(x):
                x = fader.push(flow.push(x))
                out.append(x)
                hot = np.abs(x) > .7
                x[hot] = np.sign(x[hot])*(.7+.28*np.tanh((np.abs(x[hot])-.7)/.28))
                return depth.push((x*32767).astype('<i2').tobytes())
            if parts:
                yield sound(np.concatenate(parts))
            for x in take:
                if cancelled():
                    return
                parts.append(np.asarray(x))
                yield sound(parts[-1])
        finally:
            take.close()
        yield depth.push((fader.push(flow.finish())*32767).astype('<i2').tobytes())
        yield depth.finish()
        x = director.trim(np.concatenate(parts)) if parts else np.zeros(0, np.float32)
        if len(x) < 2400 or np.abs(x).max() < .005:
            raise ValueError('No usable speech was generated.')
        self.pace = .7*self.pace+.3*min(20., len(x)/24000/max(.01, monotonic()-began))
        said = director.Sound(x, role.pitch)
        x, _, speed = director.phrased(x, phrasing)
        said.speed = speed/tempo
        self.speeds[sid] = .7*self.speeds.get(sid, said.speed)+.3*said.speed
        self.remember(key, said, director.Sound(np.concatenate(out), role.pitch).level-level-director.LOUD)
        self.finish(key, x, level, pitch, director.LOUD-said.level)
