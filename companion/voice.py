"""Local speech and bounded, content-addressed audio cache."""
from collections import OrderedDict
from contextlib import suppress
import hashlib
import os
from pathlib import Path
import queue
import sys
import tarfile
import tempfile
import threading
from time import perf_counter, sleep, time
import urllib.error
import urllib.request
import wave

from ensemble import NAMES, PAIRS, HOUSE
from health import workspace

PACK = 'kokoro-multi-lang-v1_0'
URL = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/' + PACK + '.tar.bz2'
# sherpa-onnx tts-models release asset 946910198, published 2026-12-26.
DIGEST = '554078e536e7f426be00f3bda601307dbc26b3baa3607af962abe61fe167c25c'

# The model expects its original number of rows. The 28 English voices always
# occupy the first rows. The spare rows hold blends, chosen once at start so
# that no character ever waits for the model to be opened again.
BASE = 28


def table_rows(folder):
    rows, remainder = divmod((folder / 'voices.bin').stat().st_size, 510 * 256 * 4)
    if remainder or not BASE < rows <= 128:
        raise ValueError('Unexpected Kokoro style table. Reinstall the pinned model.')
    return rows


def choose_blends(wanted, spare):
    """Blends already given to characters come first, then the house selection."""
    picked = []
    for sid in [*wanted, *HOUSE]:
        if BASE <= sid < len(PAIRS) and sid not in picked:
            picked.append(sid)
    return picked[:spare]


def render_table(folder, blends, target):
    import numpy as np
    rows = table_rows(folder)
    table = np.fromfile(folder / 'voices.bin', dtype='<f4').reshape(rows,510,256)
    for row, sid in enumerate(blends[:rows-BASE], BASE):
        a,b = PAIRS[sid]
        table[row] = .5 * (table[a] + table[b])
    if not np.isfinite(table).all():
        raise ValueError('Invalid model voice data.')
    table.tofile(target)


def shift(samples, semitones):
    """Move a whole line up or down by resampling in the frequency domain.

    The model is asked for a correspondingly slower or faster read first, so the
    final pace is unchanged. Small moves sound like the same person speaking up
    or settling down. Larger ones change the apparent size of the speaker.
    """
    import numpy as np
    if abs(semitones) < .02:
        return np.asarray(samples, dtype=np.float32)
    x = np.asarray(samples, dtype=np.float32)
    pad = 1200
    x = np.pad(x, pad)
    size = round(len(x) / 2**(semitones/12))
    bins = np.fft.rfft(x)
    out = np.zeros(size//2+1, dtype=bins.dtype)
    keep = min(len(out), len(bins))
    out[:keep] = bins[:keep]
    y = np.fft.irfft(out, size) * (size/len(x))
    edge = round(pad / 2**(semitones/12))
    return y[edge:size-edge].astype(np.float32)


def master(samples, rate, emphasis=1., gap=0):
    """Bring speech to a steady reference, then apply the directed emphasis.

    Emphasis is a linear gain. It is what keeps a whisper quieter than a shout.
    """
    import numpy as np
    x = np.array(samples, dtype=np.float32, copy=True)
    if x.size < 1000 or not np.isfinite(x).all() or np.abs(x).max() < .0001:
        raise ValueError('No usable speech was generated.')
    peak = np.abs(x).max()
    active = np.flatnonzero(np.abs(x) > peak*.006)
    x = x[max(0, active[0] - int(rate*.045)):active[-1]+int(rate*.085)]
    window = int(rate*.02)
    if len(x) < window:
        raise ValueError('Speech too short.')
    frames = x[:len(x)//window*window].reshape(-1,window)
    energy = np.mean(frames**2, axis=1)
    rms = float(np.sqrt(energy[energy > energy.max()*.003].mean()))
    x *= min(3.2, .135*emphasis/max(rms,.0001))
    # Soft knee above -3 dBFS, no processing below that threshold.
    hot = np.abs(x) > .71
    x[hot] = np.sign(x[hot])*(.71 + .23*np.tanh((np.abs(x[hot])-.71)/.23))
    fade = min(len(x)//2, int(rate*.005))
    x[:fade] *= np.linspace(0,1,fade)
    x[-fade:] *= np.linspace(1,0,fade)
    return np.pad(x, (0, int(rate*gap/1000))) if gap else x

SAMPLES = [
    (26, 'The river has risen in the night. We must find another way across.'),
    (22, 'Listen. There is a bell in the valley, and no one left to ring it.'),
    (17, 'Keep that lamp steady, friend. These old stones have a story to tell.'),
    (20, 'Here you are! I was beginning to think I would have to eat both pies.'),
]
REQUIRED = ('tokens.txt', 'model.onnx', 'voices.bin', 'lexicon-us-en.txt', 'espeak-ng-data/phontab')


def installed(root):
    return all((root / PACK / p).is_file() for p in REQUIRED)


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


def install(root, report=lambda text, fraction=None: None):
    if installed(root):
        return
    root.mkdir(parents=True, exist_ok=True)
    archive = root/'voices.part'
    download(URL, archive, 400_000_000, lambda fraction: report('Downloading voices', fraction))
    report('Checking and unpacking voices', None)
    with archive.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    if digest != DIGEST:
        archive.unlink()
        raise ValueError('Model checksum mismatch. Check for a newer release.')
    with workspace(root) as tmp:
        with tarfile.open(archive) as tar:
            for m in tar:
                if m.isfile() and m.name.startswith(PACK + '/'):
                    tar.extract(m, tmp, filter='data')
        if not installed(tmp):
            raise RuntimeError('Incomplete speech model')
        if (root / PACK).exists():
            (root / PACK).rename(root / f'damaged-model-{round(time())}')
        (tmp / PACK).rename(root / PACK)
    archive.unlink(missing_ok=True)


def cached_pcm(path, minimum=1):
    """Both packaged backends create 24 kHz, mono, signed 16-bit PCM."""
    try:
        with wave.open(str(path),'rb') as w:
            if w.getparams()[:3]!=(1,2,24000) or w.getnframes()<minimum:
                return False
            w.setpos(w.getnframes()-1)
            if len(w.readframes(1))!=2:
                return False
    except (OSError, EOFError, wave.Error, ValueError, OverflowError):
        return False
    try:
        os.utime(path)
    except OSError:
        pass
    return True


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
    except (OSError, EOFError, wave.Error, ValueError, OverflowError):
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


class Engine:
    """Opens the model once and keeps it open. Synthesis belongs to one thread."""
    def __init__(self, root, shelf=None, cores=None):
        self.root = root
        self.cores = cores or threads()
        self.tts = None
        self.blends = []
        self.wanted = []
        self.cost = .45   # Seconds of work per second of speech, updated as we go.
        self.cache = root/'audio'
        self.shelf = shelf or Shelf(self.cache)

    def load(self, sid=0):
        import sherpa_onnx as so
        if not installed(self.root):
            raise RuntimeError('The voice library is not installed yet.')
        folder = self.root / PACK
        def path(name):
            return str(folder / name)
        wanted = [sid]+self.wanted if sid >= BASE else self.wanted
        for name in REQUIRED:       # The library ends the whole program when it may not read one of these.
            with (folder/name).open('rb'):
                pass
        blends = choose_blends(wanted, table_rows(folder)-BASE)
        self.tts = None
        model = so.OfflineTtsKokoroModelConfig(
            model=path('model.onnx'), voices=str(self.table(folder, blends)),
            tokens=path('tokens.txt'), data_dir=path('espeak-ng-data'),
            lexicon=path('lexicon-us-en.txt'))
        cfg = so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
            kokoro=model, num_threads=self.cores, provider='cpu'), max_num_sentences=1)
        if not cfg.validate():
            raise RuntimeError('The model could not be opened.')
        self.tts = so.OfflineTts(cfg)
        self.blends = blends

    def table(self, folder, blends):
        """The voice table with these blends. It is kept, because it rarely changes between starts."""
        name = hashlib.sha256(f'{DIGEST}|{blends}'.encode()).hexdigest()[:16]
        kept = folder/f'voices-{name}.bin'
        if not kept.is_file() or kept.stat().st_size != (folder/'voices.bin').stat().st_size:
            fresh = kept.with_suffix('.part')
            render_table(folder, blends, fresh)
            os.replace(fresh, kept)
            for other in folder.glob('voices-*.bin'):
                if other != kept:
                    with suppress(OSError):
                        other.unlink()
        return kept

    def row(self, sid):
        return sid if sid < BASE else BASE+self.blends.index(sid)

    def ready(self, sid=0):
        return self.tts is not None and (sid < BASE or sid in self.blends)

    def warm(self, wanted=()):
        """Open the model with the voices that are in use."""
        self.wanted = [sid for sid in dict.fromkeys(wanted) if sid >= BASE]
        if not self.ready():
            self.load()
        self.shelf.later(self.shelf.trim)

    def understudy(self):
        """A second copy on a few cores, which prepares lines while this one stays free.

        Synthesis cannot be interrupted, so with a single copy a wrong guess would keep a
        real line waiting. None when the computer has too little to spare.
        """
        cores = os.cpu_count() or 1
        if cores < 4 or free_memory() < 6e9 or not self.ready():
            return None
        other = Engine(self.root, self.shelf, max(1, cores//4))
        other.wanted = self.blends
        other.load()
        return other

    def exercise(self):
        """The first line after opening is a little slower. Get that over with in a quiet moment."""
        if self.tts:
            self.tts.generate('Ready.', sid=26, speed=1.)

    @staticmethod
    def key(text, sid, speed=1., level=0., gap=0, pitch=0.):
        return hashlib.sha256(f'{DIGEST}|6|{level}|{gap}|{pitch}|{sid}|{speed}|{text}'.encode()).hexdigest()

    def prepared(self, *line):
        return self.shelf.has(self.key(*line))

    def shelved(self, *line):
        """The finished samples of a line, or None. Any thread may ask."""
        return self.shelf.get(self.key(*line))

    def speech(self, text, sid, speed=1., level=0., gap=0, pitch=0., hold=True):
        """16-bit samples of one line, from the shelf or freshly made."""
        if not text.strip() or not 0 <= sid < len(NAMES) or not .6 <= speed <= 1.6 or abs(pitch) > 6:
            raise ValueError('Check the voice, speed and text.')
        key = self.key(text, sid, speed, level, gap, pitch)
        pcm = self.shelf.get(key)
        if pcm:
            return pcm
        if not self.ready(sid):
            self.load(sid)
        start = perf_counter()
        a = self.tts.generate(text, sid=self.row(sid), speed=speed/2**(pitch/12))
        samples = master(shift(a.samples, pitch), a.sample_rate, 10**(level/20), gap)
        self.cost = .7*self.cost + .3*(perf_counter()-start)/max(.3, len(samples)/a.sample_rate)
        pcm = (samples*32767).astype('<i2').tobytes()
        self.shelf.put(key, pcm, hold)
        return pcm

    def make(self, text, sid, speed=1., level=0., gap=0, pitch=0.):
        """The same as a WAV file, for tools that want one."""
        path = self.shelf.path(self.key(text, sid, speed, level, gap, pitch))
        pcm = self.speech(text, sid, speed, level, gap, pitch)
        self.shelf.flush()
        if not cached_pcm(path):
            write_pcm(path, pcm)
        return path


def audition(root, dest):
    import shutil
    import numpy as np
    dest.mkdir(parents=True, exist_ok=True)
    install(root)
    engine = Engine(root)
    for sid, line in SAMPLES:
        start = perf_counter()
        path = engine.make(line, sid, .98)
        with wave.open(str(path)) as w:
            seconds = w.getnframes()/w.getframerate()
            pcm = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(float)
            rms = np.mean(pcm**2)**.5
            assert 1 < seconds < 30 and rms > 30 and w.getframerate() == 24000
        print(f'SAMPLE {NAMES[sid]} duration={seconds:.2f}s render={perf_counter()-start:.2f}s rms={rms:.1f}', flush=True)
        shutil.copyfile(path, dest / (NAMES[sid]+'.wav'))
        assert engine.make(line, sid, .98) == path


if __name__ == '__main__':
    audition(Path('check'), Path('auditions'))
