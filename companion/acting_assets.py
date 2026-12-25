"""Pinned, local-only Qwen3-TTS CustomVoice model assets."""
import hashlib
from pathlib import Path
import sys
import time
import urllib.request

MODEL = 'Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice'
REVISION = '0c0e3051f131929182e2c023b9537f8b1c68adfe'
FILES = {
    'config.json': (4908, '95d74b20b7485f5dfa09d05988d6c606ec226811'),
    'generation_config.json': (245, '1872b16d4535564abf2db5d6debe6cddd82b7f2e'),
    'merges.txt': (1671839, '20024bfe7c83998e9aeaf98a0cd6a2ce6306c2f0'),
    'model.safetensors': (3833402552, '38b1d5971bdbd982b561cccec982669a53b0537c3cf5e9bd4778ed07bb2f5137'),
    'preprocessor_config.json': (127, '0525dd953bb9241912f7147666f0d535165d5d4f'),
    'speech_tokenizer/config.json': (2336, '06cc8dc4c5ec8a1929086b71b98c313020d9268b'),
    'speech_tokenizer/configuration.json': (76, 'ab58e2eaf53cd14a1a2a7527d9261ceea93a24cd'),
    'speech_tokenizer/model.safetensors': (682293092, '836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258'),
    'speech_tokenizer/preprocessor_config.json': (234, 'ba40914f4f49ab98a8ca545d4892ef7291a39592'),
    'tokenizer_config.json': (7344, '6ff9fd60cc623bb54bbd603cbd418c97a11528d7'),
    'vocab.json': (2776833, '4783fe10ac3adce15ac8f358ef5462739852c569'),
}


def verify(path, size, expected):
    if not path.is_file() or path.stat().st_size != size:
        return False
    digest = hashlib.sha256() if len(expected)==64 else hashlib.sha1(f'blob {size}\0'.encode())
    with path.open('rb') as f:
        while chunk := f.read(2**20):
            digest.update(chunk)
    return digest.hexdigest()==expected


def install(folder):
    for name, (size, expected) in sorted(FILES.items(), key=lambda item:-item[1][0]):
        path = folder/name
        path.parent.mkdir(exist_ok=True,parents=True)
        if verify(path,size,expected):
            continue
        tmp = path.with_suffix(path.suffix+'.part')
        for attempt in range(4):
            try:
                offset = tmp.stat().st_size if tmp.exists() else 0
                if offset >= size:
                    if verify(tmp,size,expected):
                        tmp.replace(path)
                        break
                    tmp.unlink()
                    offset = 0
                print('Downloading',name,offset,'of',size,flush=True)
                url = f'https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}'
                req = urllib.request.Request(url, headers={'Range':f'bytes={offset}-'} if offset else {})
                with urllib.request.urlopen(req,timeout=120) as src:
                    if src.status==206 and not src.headers.get('Content-Range','').startswith(f'bytes {offset}-'):
                        raise ValueError('Incorrect download offset')
                    with tmp.open('ab' if src.status==206 else 'wb') as out:
                        while chunk := src.read(1024*1024):
                            out.write(chunk)
                            if out.tell()>size:
                                raise ValueError('Unexpected model size')
                            if out.tell()//(1024*1024)%128==0:
                                print(name,out.tell()//(1024*1024),'MiB',flush=True)
                if not verify(tmp,size,expected):
                    raise OSError('Incomplete file or checksum mismatch')
                tmp.replace(path)
                break
            except OSError as exc:
                print(name,str(exc)[:140],flush=True)
                if attempt==3:
                    raise
                time.sleep(2**attempt)


if __name__=='__main__':
    install(Path(sys.argv[1]))
