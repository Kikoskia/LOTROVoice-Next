"""Developer-only intelligibility check. Processes only gallery ZIP entries."""
from collections import defaultdict
import hashlib
import io
from pathlib import Path
import re
import tarfile
import tempfile
import urllib.request
import wave
import zipfile

from gallery import metadata

PACK = 'sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8'
URL = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/' + PACK + '.tar.bz2'
SHA = '17f945007b52ccd8b7200ffc7c5652e9e8e961dfdf479cefcabd06cf5703630b'


def words(line):
    return re.findall('[a-z]+',line.lower().replace("'",''))


def edits(ref, got):
    row = list(range(len(got)+1))
    for i,a in enumerate(ref):
        prev, row = row, [i+1]
        for j,b in enumerate(got):
            row.append(min(row[-1]+1,prev[j+1]+1,prev[j]+(a!=b)))
    return row[-1]


def evaluate(model, archive):
    import numpy as np
    groups = defaultdict(lambda:[0,0,0,0])
    for item in metadata():
        data = io.BytesIO(archive.read(item['file']))
        with wave.open(data) as clip:
            samples = np.frombuffer(clip.readframes(clip.getnframes()),'<i2').astype('float32')/32768
            stream = model.create_stream()
            stream.accept_waveform(clip.getframerate(),samples)
        model.decode_stream(stream)
        ref,got = words(item['line']),words(stream.result.text)
        diff = edits(ref,got)
        category = item['role'] if item['role'] in ('Original','Blend','Same voice') else 'Scene'
        if diff:
            print('REVIEW',item['file'],diff,' '.join(ref),'->',' '.join(got),flush=True)
        for group in (category,'Overall'):
            totals = groups[group]
            totals[0] += 1
            totals[1] += int(not diff)
            totals[2] += diff
            totals[3] += len(ref)
    for group,(count,exact,errors,n) in groups.items():
        print(f'SCORE {group} exact={exact}/{count} word_edits={errors}/{n} WER={errors/n:.2%}')
    return groups['Overall']


def run():
    import sherpa_onnx
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        path = root/'asr.tar.bz2'
        urllib.request.urlretrieve(URL,path)
        if hashlib.sha256(path.read_bytes()).hexdigest()!=SHA:
            raise ValueError('Unexpected recognizer checksum')
        with tarfile.open(path) as tf:
            for member in tf:
                if member.isfile() and member.name.endswith(('.onnx','tokens.txt')):
                    print('Recognizer file', member.name, flush=True)
                    tf.extract(member, root, filter='data')
        models = list(root.rglob('*.onnx'))
        token_files = list(root.rglob('tokens.txt'))
        if len(models)!=1 or len(token_files)!=1:
            raise ValueError('Expected one CTC model and one vocabulary.')
        model = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=str(models[0]),tokens=str(token_files[0]),num_threads=2)
        with zipfile.ZipFile('LOTROVoice-Listening-Room.zip') as z:
            count,exact,errors,n = evaluate(model,z)
            if count != 248 or errors/n > .08:
                raise ValueError('Review audition text alignment before publishing.')


if __name__ == '__main__':
    run()
