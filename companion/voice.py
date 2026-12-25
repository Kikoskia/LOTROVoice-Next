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
DIGEST = '60703707bc05ccd48d60e1eb723f38b07d6e474795a0b6a588d7220400e0f7a4'
NAMES = ('Alloy Aoede Bella Heart Jessica Kore Nicole Nova River Sarah Sky '
         'Adam Echo Eric Fenrir Liam Michael Onyx Puck Santa '
         'Alice Emma Isabella Lily Daniel Fable George Lewis').split()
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


class Engine:
    def __init__(self, root):
        self.root = root
        self.tts = None
        self.cache = root / 'audio'
        self.cache.mkdir(parents=True, exist_ok=True)

    def load(self):
        import sherpa_onnx as so
        if not installed(self.root):
            raise RuntimeError('Select Download voices first.')
        folder = self.root / PACK
        def path(name):
            return str(folder / name)
        model = so.OfflineTtsKokoroModelConfig(
            model=path('model.onnx'), voices=path('voices.bin'),
            tokens=path('tokens.txt'), data_dir=path('espeak-ng-data'),
            lexicon=path('lexicon-us-en.txt'))
        cfg = so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(
            kokoro=model, num_threads=3, provider='cpu'), max_num_sentences=1)
        if not cfg.validate():
            raise RuntimeError('The model could not be opened.')
        self.tts = so.OfflineTts(cfg)

    def make(self, text, sid, speed=1.0):
        import numpy as np
        if not text.strip() or not 0 <= sid < len(NAMES) or not .75 <= speed <= 1.30:
            raise ValueError('Check the voice, speed and text.')
        key = hashlib.sha256(f'{DIGEST}|2|{sid}|{speed}|{text}'.encode()).hexdigest()
        path = self.cache / (key + '.wav')
        if path.is_file():
            try:
                with wave.open(str(path)) as w:
                    if w.getnframes() > 0 and path.stat().st_size >= w.getnframes()*2 + 44:
                        os.utime(path)
                        return path
            except (OSError, wave.Error, EOFError):
                pass
        if self.tts is None:
            self.load()
        a = self.tts.generate(text, sid=sid, speed=speed)
        samples = np.asarray(a.samples, dtype=np.float32)
        if samples.size < 1000 or not np.isfinite(samples).all() or np.abs(samples).max() < .0001:
            raise ValueError('No usable speech was generated.')
        samples = samples * min(1.7, .93 / np.abs(samples).max())
        fade = min(len(samples)//2, int(a.sample_rate * .006))
        samples[:fade] *= np.linspace(0, 1, fade)
        samples[-fade:] *= np.linspace(1, 0, fade)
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
