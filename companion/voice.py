"""Local speech and bounded, content-addressed audio cache."""
import os
import hashlib
import tempfile
import tarfile
import wave
import urllib.request
from pathlib import Path
from time import perf_counter

PACK = 'kokoro-multi-lang-v1_0'
URL = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/' + PACK + '.tar.bz2'
# sherpa-onnx tts-models release asset 946910198, published 2026-12-26.
DIGEST = '554078e536e7f426be00f3bda601307dbc26b3baa3607af962abe61fe167c25c'
from ensemble import NAMES, PAIRS, HOUSE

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


def install(root, report=lambda text, fraction=None: None):
    if installed(root):
        return
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as d:
        tmp = Path(d)
        archive = tmp / 'model.tar.bz2'
        h = hashlib.sha256()
        with urllib.request.urlopen(URL, timeout=60) as inp, archive.open('wb') as out:
            total = int(inp.headers.get('Content-Length') or 350_000_000)
            while block := inp.read(1024 * 1024):
                h.update(block)
                out.write(block)
                if out.tell() > 400_000_000:
                    raise ValueError('Unexpected model size')
                report('Downloading voices', out.tell()/total)
        if h.hexdigest() != DIGEST:
            raise ValueError('Model checksum mismatch. Check for a newer release.')
        report('Unpacking voices', None)
        with tarfile.open(archive) as tar:
            for m in tar:
                if m.isfile() and m.name.startswith(PACK + '/'):
                    tar.extract(m, tmp, filter='data')
        if not installed(tmp):
            raise RuntimeError('Incomplete speech model')
        if (root / PACK).exists():
            (root / PACK).rename(Path(tempfile.mkdtemp(dir=root, prefix='damaged-model-')) / PACK)
        (tmp / PACK).rename(root / PACK)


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
    return max(2, min(6, (os.cpu_count() or 4)//2+1))


class Engine:
    """Owned by one synthesis thread. Opens the model once and keeps it open."""
    def __init__(self, root):
        self.root = root
        self.tts = None
        self.blends = []
        self.wanted = []
        self.writes = 0
        self.cost = .45   # Seconds of work per second of speech, updated as we go.
        self.cache = root / 'audio'
        self.cache.mkdir(parents=True, exist_ok=True)

    def load(self, sid=0):
        import sherpa_onnx as so
        if not installed(self.root):
            raise RuntimeError('The voice library is not installed yet.')
        folder = self.root / PACK
        def path(name):
            return str(folder / name)
        wanted = [sid]+self.wanted if sid >= BASE else self.wanted
        blends = choose_blends(wanted, table_rows(folder)-BASE)
        self.tts = None
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            data = Path(tmp) / 'voices.bin'
            render_table(folder, blends, data)
            model = so.OfflineTtsKokoroModelConfig(
                model=path('model.onnx'), voices=str(data),
                tokens=path('tokens.txt'), data_dir=path('espeak-ng-data'),
                lexicon=path('lexicon-us-en.txt'))
            cfg = so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
                kokoro=model, num_threads=threads(), provider='cpu'), max_num_sentences=1)
            if not cfg.validate():
                raise RuntimeError('The model could not be opened.')
            self.tts = so.OfflineTts(cfg)
        self.blends = blends

    def row(self, sid):
        return sid if sid < BASE else BASE+self.blends.index(sid)

    def ready(self, sid=0):
        return self.tts is not None and (sid < BASE or sid in self.blends)

    def warm(self, wanted=()):
        """Open the model and run one short line so the first quest is not slow."""
        self.wanted = [sid for sid in dict.fromkeys(wanted) if sid >= BASE]
        if not self.ready():
            self.load()
            self.tts.generate('Ready.', sid=26, speed=1.)
        self.trim()

    def make(self, text, sid, speed=1.0, level=0., gap=0, pitch=0.):
        """Return the cached WAV for one line, rendering it first if needed."""
        if not text.strip() or not 0 <= sid < len(NAMES) or not .6 <= speed <= 1.6 or abs(pitch) > 6:
            raise ValueError('Check the voice, speed and text.')
        key = hashlib.sha256(f'{DIGEST}|5|{level}|{gap}|{pitch}|{sid}|{speed}|{text}'.encode()).hexdigest()
        path = self.cache / (key + '.wav')
        if cached_pcm(path):
            return path
        if not self.ready(sid):
            self.load(sid)
        start = perf_counter()
        a = self.tts.generate(text, sid=self.row(sid), speed=speed/2**(pitch/12))
        samples = master(shift(a.samples, pitch), a.sample_rate, 10**(level/20), gap)
        self.cost = .7*self.cost + .3*(perf_counter()-start)/max(.3, len(samples)/a.sample_rate)
        fd, temp = tempfile.mkstemp(dir=self.cache, suffix='.part')
        os.close(fd)
        try:
            with wave.open(temp, 'wb') as w:
                w.setparams((1, 2, a.sample_rate, 0, 'NONE', ''))
                w.writeframes((samples * 32767).astype('<i2').tobytes())
            os.replace(temp, path)
        finally:
            Path(temp).unlink(missing_ok=True)
        self.writes += 1
        if self.writes % 64 == 0:
            self.trim()
        return path

    def trim(self, limit=512 * 1024**2):
        files = []
        for p in self.cache.glob('*.wav'):
            try:
                st = p.stat()
                files.append((st.st_mtime_ns, p, st.st_size))
            except OSError:
                pass
        size = sum(f[2] for f in files)
        for _, p, n in sorted(files):
            if size <= limit:
                break
            try:
                p.unlink()
                size -= n
            except OSError:
                pass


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
