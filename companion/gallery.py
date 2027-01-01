"""Render, validate and index original auditions using the same path as playback."""
import json
import hashlib
import sys
import wave
from pathlib import Path
from ensemble import NAMES, FEMALE
from performance import direct
from scenes import COMMON, SCENES
from voice import install, Engine

MOODS = ('Natural','Warm','Urgent','Hushed','Sorrowful','Resolute','Joyful','Curious','Ominous')
DEST = Path('gallery')
ROOT = Path('check')


def catalogue():
    for sid in range(len(NAMES)):
        yield sid, 'Original' if sid < 28 else 'Blend', 'Natural', COMMON
        if sid < 28:
            yield sid, *SCENES[sid]
            if sid == 26:
                for mood in MOODS:
                    yield sid, 'Same voice', mood, 'I thought we had lost you. Come inside.'


def metadata():
    for idx, (sid, role, mood, line) in enumerate(catalogue()):
        yield dict(sid=sid, name=NAMES[sid], role=role, mood=mood, line=line,
                   style='Female' if sid in FEMALE else 'Male',
                   file=f'{idx+1:03d}-{NAMES[sid].replace(" + ","-")}-{mood}.wav')


def render(shard, total):
    import numpy as np
    DEST.mkdir(exist_ok=True)
    install(ROOT)
    engine = Engine(ROOT)
    for item in metadata():
        sid = item['sid']
        if sid % total != shard:
            continue
        clips = []
        for line in direct(item['line'], mode=item['mood']):
            path = engine.make(line.text, sid, line.tempo, line.level, line.pause, line.pitch)
            with wave.open(str(path)) as w:
                assert (w.getnchannels(),w.getframerate(),w.getsampwidth()) == (1,24000,2)
                clips.append(w.readframes(w.getnframes()))
        audio = b''.join(clips)
        x = np.frombuffer(audio, '<i2').astype(float) / 32768
        rms, peak, duration = float(np.mean(x**2)**.5), abs(x).max(), len(x)/24000
        print(item['file'], round(duration,2), round(rms,4), round(peak,4), flush=True)
        if not (.7 < duration < 24 and .008 < rms < .4 and peak < .96):
            raise ValueError('Review signal for ' + item['file'])
        with wave.open(str(DEST/item['file']), 'wb') as out:
            out.setparams((1,2,24000,0,'NONE',''))
            out.writeframes(audio)


def assemble():
    rows = list(metadata())
    hashes = set()
    for item in rows:
        raw = (DEST/item['file']).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in hashes:
            raise ValueError('Duplicate waveform ' + item['file'])
        hashes.add(digest)
    assert len(rows) == len(hashes) == len(list(DEST.glob('*.wav'))) == 248
    page = Path('listening.html').read_text('utf8').replace('/*CATALOGUE*/[]', json.dumps(rows))
    assert '/*CATALOGUE*/' not in page and rows[-1]['file'] in page
    (DEST/'Listen.html').write_text(page, 'utf8')
    print('Verified', len(hashes), 'distinct PCM files across', len(NAMES), 'profiles')


if __name__ == '__main__':
    if sys.argv[1] == 'assemble':
        assemble()
    else:
        render(int(sys.argv[1]), int(sys.argv[2]))
