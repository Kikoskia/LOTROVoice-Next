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
from ensemble import NAMES, PAIRS

# The model expects its original number of rows. Keep all 28 English rows
# available in every bank, and use remaining slots for local interpolations.
def voice_bank(folder, sid):
    source = folder / 'voices.bin'
    rows, remainder = divmod(source.stat().st_size, 510 * 256 * 4)
    if remainder or not 29 <= rows <= 128:
        raise ValueError('Unexpected Kokoro style table. Reinstall the pinned model.')
    return (max(0, sid - 28) // (rows - 28), rows)


def render_bank(folder, bank, rows, target):
    import numpy as np
    table = np.fromfile(folder / 'voices.bin', dtype='<f4').reshape(rows,510,256)
    start = 28 + bank * (rows - 28)
    for row, (a,b) in enumerate(PAIRS[start:start+rows-28], 28):
        table[row] = .5 * (table[a] + table[b])
    if not np.isfinite(table).all():
        raise ValueError('Invalid model voice data.')
    table.tofile(target)


def master(samples, rate, emphasis=1., gap=0):
    """Level active speech conservatively. Preserve internal pauses and transients."""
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
    x *= min(2.4, .152*emphasis/max(rms,.0001))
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


def install(root, report=print):
    if installed(root):
        return
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as d:
        tmp = Path(d)
        archive = tmp / 'model.tar.bz2'
        h = hashlib.sha256()
        with urllib.request.urlopen(URL, timeout=60) as inp, archive.open('wb') as out:
            while block := inp.read(1024 * 1024):
                h.update(block)
                out.write(block)
                if out.tell() > 400_000_000:
                    raise ValueError('Unexpected model size')
                if out.tell() % (8 * 1024**2) == 0:
                    report(f'Downloading voices  {out.tell() // 1_000_000} MB')
        report('SHA256 ' + h.hexdigest())
        if h.hexdigest() != DIGEST:
            raise ValueError('Model checksum mismatch. Check for a newer release.')
        report('Preparing the voice library...')
        with tarfile.open(archive) as tar:
            for m in tar:
                if m.isfile() and m.name.startswith(PACK + '/'):
                    tar.extract(m, tmp, filter='data')
        if not installed(tmp):
            raise RuntimeError('Incomplete speech model')
        if (root / PACK).exists():
            raise RuntimeError('Incomplete local model. Rename the damaged model folder and retry.')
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


class Engine:
    def __init__(self, root):
        self.root = root
        self.tts = None
        self.cache = root / 'audio'
        self.cache.mkdir(parents=True, exist_ok=True)

    def load(self, sid=0):
        import sherpa_onnx as so
        if not installed(self.root):
            raise RuntimeError('Select Download voices first.')
        folder = self.root / PACK
        def path(name):
            return str(folder / name)
        self.bank, self.rows = voice_bank(folder, sid)
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            data = Path(tmp) / 'voices.bin'
            render_bank(folder, self.bank, self.rows, data)
            model = so.OfflineTtsKokoroModelConfig(
                model=path('model.onnx'), voices=str(data),
                tokens=path('tokens.txt'), data_dir=path('espeak-ng-data'),
                lexicon=path('lexicon-us-en.txt'))
            cfg = so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
                kokoro=model, num_threads=3, provider='cpu'), max_num_sentences=1)
            if not cfg.validate():
                raise RuntimeError('The model could not be opened.')
            self.tts = so.OfflineTts(cfg)

    def make(self, text, sid, speed=1.0, emphasis=1., gap=0):
        import numpy as np
        if not text.strip() or not 0 <= sid < len(NAMES) or not .75 <= speed <= 1.30:
            raise ValueError('Check the voice, speed and text.')
        key = hashlib.sha256(f'{DIGEST}|4|{emphasis}|{gap}|{sid}|{speed}|{text}'.encode()).hexdigest()
        path = self.cache / (key + '.wav')
        if cached_pcm(path):
            return path
        if self.tts is None or (sid >= 28 and voice_bank(self.root / PACK, sid)[0] != self.bank):
            self.tts = None
            self.load(sid)
        row = sid if sid < 28 else 28 + (sid - 28) % (self.rows - 28)
        a = self.tts.generate(text, sid=row, speed=speed)
        samples = master(a.samples, a.sample_rate, emphasis, gap)
        fd, temp = tempfile.mkstemp(dir=self.cache, suffix='.part')
        os.close(fd)
        try:
            with wave.open(temp, 'wb') as w:
                w.setparams((1, 2, a.sample_rate, 0, 'NONE', ''))
                w.writeframes((samples * 32767).astype('<i2').tobytes())
            os.replace(temp, path)
        finally:
            Path(temp).unlink(missing_ok=True)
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
