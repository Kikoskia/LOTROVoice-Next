"""The voices: designed characters, and new ones blended from them.

Phonon 31M by Gradium makes the speech on the processor, many times faster than it is
heard. A voice is a small table of numbers. The mean of two tables is a third person who
sounds like a relative of both, which is how a dozen designed characters fill a world.
"""
import hashlib
import json
import struct
import threading
from typing import NamedTuple

from health import workspace

FOLDER = 'troupe-1'
MODEL = 'https://huggingface.co/gradium/phonon-31m-en/resolve/{}/'
VOICES = 'https://huggingface.co/gradium/phonon-voices/resolve/{}/voices/'


# The exact files this was made with.
MODEL_AT = 'a924866d9e6e2ad91fc3c797d3ef28587f021026'
VOICES_AT = '6eb682034a8b7ddf8b0cc14664975b93f1bcb403'
FILES = {
    'config.json': (4634, 'b5d0f88353638370d94035b7d73d7d6577c0554d78f8d7ecfd40490aae39ae85'),
    'tokenizer.json': (277967, '691a00068fa7b989f2f3e5ae5daa2d1a5bb319f2d5360deafcfb19a8bb6e7936'),
    'default-voice.safetensors': (256136, 'dc537478eaadc1a5257fcda2e3501ab81e14c111a5d95a5838f350db2afd0f1a'),
    'model.q8.gguf': (64512352, 'a7d9aad2cd6dc66473f24a08bc6d2939030ef4d751ef82349361fbef3272dbae'),
}
SOURCES = {
    'Aldric': ('gSgG5Tor0GPEnqzC', 'a83430cc022b85c83753f859f9e44f406651646dab994fced8ef7a9a88005971'),
    'Bramwell': ('y2eiKxtQo2B67deU', 'b3cea6789aeb58822af16ba08c4e5105d7febb840dcb67b47f426c19d1a8f209'),
    'Silas': ('xPDpsV3F592srkjA', 'a09f615b0084980ebc4076d71550bf73ccd8d4df076bbbee4a9beb523a1379d9'),
    'Grub': ('cYtsRSxV5q9IMehn', 'b30fa847686ec1eb6be8c5bea4b6a5c5076ea66c3ff053cf98210a155d8aad1e'),
    'Mortlake': ('lX3LavMNdlIbgEHH', 'd3f9429205e5906dcd3c78edaf7c9d5148c7e389e34c82c86f72f154adb5d923'),
    'Queen': ('NIWoEurJHMJjyUTe', 'bc8a8fcb95bb4f32d2d4376aa69d81b186b3ba2f8e9b6cb6a403b2b194590e85'),
    'Godmother': ('QXNr0SvkukLB4wPq', 'f390c09f5e279c0f2171995a534b92f5ca5c83443906879da68fc27445f89d89'),
    'Thing': ('GXaSqMEmOg12OIYb', 'bfa37bac98aefbb9de80f792c47d01a0f9e3b94e73776169040c249c8b722759'),
    'Morwenna': ('nOykTmcH9ydsGGIc', '2ff2db91e70648623df8d42c0dcd7c336b2f14cb4362d602a20f292a4d862154'),
    'Vyrmathrax': ('xO8xQo3BrB8FuI6J', '63ab4b15427844a804480a1603774262e8903dee33cb279e2749860dbfaedd10'),
    'Azgorath': ('dGyGDKo2osj7h3s7', '83900e020c14946426614c6553c5a138ba6277e1aaa69832223bd0f0f8b73893'),
    'Fennick': ('cXoIXJ2llS8S0WOW', 'a05944e4c69d61d10d66f689175ba0b081930df2d77b22f04d00ac40d3d69ecb'),
    'Hugh': ('YyKcxPG7iIgS3jsK', '3169d74b47a54d1eb15e4c243f56393abe9fe90c7e1c308ecf96ee67618b152a'),
    'Bryony': ('gfP44RlHwr2kEwk7', 'bcc207a73b7885e45b49ab633d3377a10158292e3a7cef9cd6764ad107f1cb9b'),
    'Teddy': ('Zn7g6NxLqXlJb7Qi', 'baea0ea9506f3237a5ebfc61afb7c72dbd189c5603b199ef42fbb00dbda379e0'),
    'Spencer': ('JOW0vchyswkQUMDS', 'cc9ac1107b0ffce282374a19beb7bfa95847724e6b7afbac991b4ae4277d5e6d'),
    'Reuben': ('CF0NgaMwHMMrHZn0', 'dc537478eaadc1a5257fcda2e3501ab81e14c111a5d95a5838f350db2afd0f1a'),
    'Imogen': ('gDT1nz7Ie36ZhL-C', '1980ab3c35fa98a25b5f3b5e643fd852e14ca8a12a4a26b06aaf1abf2a8c68b1'),
    'Toby': ('dME3IWyZBvmh1n1q', '09ab315c7f4b72b4d71e66cb756184cedfb1f14d222d096e115bf95bfe7b29dc'),
    'Maeve': ('6PWnV0Nq4wu7RVBT', '56494ee67d533ad227ff0dfd0b1c13ff5aa91f1ad6e596e66c2986ba3005e844'),
    'Lottie': ('m9MxpY6IUGXtWp76', 'a906ebf17e43fded12b3d6bd077abb2df33bc86eff51c1beeb82e5d416527db3'),
    'Alfie': ('X6NceqF285Gr04gb', '4de75497fff3030168e8aa6dca23ffeb332b1bc8c25d0bf3507ceadac953ae9c'),
    'Trevor': ('0zLApsZfVLLNaEGl', 'dc1341c8937af5534e6bbcc5c0fc5e7c10312229b59061228074f93683fe2261'),
    'Everly': ('vjFyp2BcCyTlUmYb', '958ea94da14f46dd48c7f64adac11ed2ad2aa45f7ccd165dfebab5272664402e'),
    'Pippa': ('uem82D50GRv2Dwma', 'd41a8f01d6e33450f1ce062d332914da10beee99e585dab531750706f187c48a'),
}


class Role(NamedTuple):
    name: str
    first: str          # The designed character, and who was blended in, if anybody.
    second: str
    share: float        # Of the first.
    gender: str
    peoples: str
    manner: str
    level: float        # Measured loudness in decibels, and the usual pitch in semitones above 100 Hz.
    pitch: float


# Append only. Their places are stored in settings.
ROLES = [Role(*row) for row in [
    ('Aldric', 'Aldric', '', 1, 'Male', 'Wizard Narrator Human', 'Weathered', -17.7, 5.6),
    ('Bramwell', 'Bramwell', '', 1, 'Male', 'Human Rider', 'Commanding', -20.7, 3.4),
    ('Silas', 'Silas', '', 1, 'Male', 'Dwarf Human', 'Weathered', -23.2, 0.7),
    ('Grub', 'Grub', '', 1, 'Male', 'Dwarf Orc', 'Bright', -21.2, 7.8),
    ('Mortlake', 'Mortlake', '', 1, 'Male', 'Human Ranger', 'Grave', -17.9, -2.0),
    ('Snow Queen', 'Queen', '', 1, 'Female', 'Elf Human', 'Commanding', -19.3, 10.5),
    ('Old Nan', 'Godmother', '', 1, 'Female', 'Hobbit Human', 'Gentle', -21.4, 8.8),
    ('Morwenna', 'Morwenna', '', 1, 'Female', 'Human Elf', 'Gentle', -18.5, 7.5),
    ('Lurker', 'Thing', '', 1, 'Male', 'Orc', 'Grave', -21.3, -2.5),
    ('Vyrmathrax', 'Vyrmathrax', '', 1, 'Male', 'Ent', 'Grave', -25.7, -2.2),
    ('Azgorath', 'Azgorath', '', 1, 'Male', 'Orc', 'Commanding', -17.6, -2.0),
    ('Fennick', 'Fennick', '', 1, 'Male', 'Child Hobbit', 'Bright', -21.4, 5.4),
    ('Aldric + Hugh', 'Aldric', 'Hugh', 0.5, 'Male', 'Elf', 'Gentle', -17.9, 5.7),
    ('Snow Queen + Aldric', 'Queen', 'Aldric', 0.4, 'Male', 'Elf', 'Grave', -19.0, 7.8),
    ('Bramwell + Spencer', 'Bramwell', 'Spencer', 0.5, 'Male', 'Elf Human', 'Commanding', -20.1, 4.1),
    ('Aldric + Spencer', 'Aldric', 'Spencer', 0.55, 'Male', 'Elf Ranger', 'Grave', -18.6, 4.1),
    ('Snow Queen + Morwenna', 'Queen', 'Morwenna', 0.5, 'Female', 'Elf', 'Gentle', -20.2, 10.0),
    ('Snow Queen + Godmother', 'Queen', 'Godmother', 0.5, 'Female', 'Elf Human', 'Grave', -19.8, 11.4),
    ('Snow Queen + Maeve', 'Queen', 'Maeve', 0.6, 'Female', 'Elf Ranger', 'Bright', -19.0, 11.2),
    ('Silas + Aldric', 'Silas', 'Aldric', 0.5, 'Male', 'Dwarf', 'Weathered', -19.6, 2.6),
    ('Bramwell + Grub', 'Bramwell', 'Grub', 0.5, 'Male', 'Dwarf', 'Commanding', -22.2, 5.6),
    ('Silas + Bramwell', 'Silas', 'Bramwell', 0.5, 'Male', 'Dwarf Rider', 'Commanding', -23.1, 2.3),
    ('Grub + Aldric', 'Grub', 'Aldric', 0.5, 'Male', 'Dwarf', 'Balanced', -19.0, 6.6),
    ('Silas + Mortlake', 'Silas', 'Mortlake', 0.5, 'Male', 'Dwarf Human', 'Grave', -17.7, 0.0),
    ('Mortlake + Bramwell', 'Mortlake', 'Bramwell', 0.55, 'Male', 'Ranger', 'Grave', -20.3, -0.3),
    ('Aldric + Mortlake', 'Aldric', 'Mortlake', 0.5, 'Male', 'Ranger Human', 'Weathered', -20.3, 1.3),
    ('Mortlake + Hugh', 'Mortlake', 'Hugh', 0.55, 'Male', 'Ranger', 'Gentle', -19.0, 0.8),
    ('Bramwell + Fennick', 'Bramwell', 'Fennick', 0.6, 'Male', 'Ranger Rider', 'Commanding', -22.3, 4.1),
    ('Morwenna + Maeve', 'Morwenna', 'Maeve', 0.5, 'Female', 'Ranger Human', 'Balanced', -18.5, 9.4),
    ('Snow Queen + Bryony', 'Queen', 'Bryony', 0.5, 'Female', 'Rider Human', 'Commanding', -18.6, 11.6),
    ('Old Nan + Bryony', 'Godmother', 'Bryony', 0.5, 'Female', 'Rider Human', 'Gentle', -18.9, 10.7),
    ('Silas + Reuben', 'Silas', 'Reuben', 0.5, 'Male', 'Rider Human', 'Bright', -20.3, 2.2),
    ('Bramwell + Reuben', 'Bramwell', 'Reuben', 0.55, 'Male', 'Rider Human', 'Balanced', -20.5, 3.9),
    ('Teddy + Bramwell', 'Teddy', 'Bramwell', 0.6, 'Male', 'Hobbit', 'Bright', -20.9, 6.1),
    ('Fennick + Teddy', 'Fennick', 'Teddy', 0.5, 'Male', 'Hobbit Child', 'Bright', -19.7, 5.9),
    ('Toby + Grub', 'Toby', 'Grub', 0.5, 'Male', 'Hobbit', 'Balanced', -20.5, 6.8),
    ('Alfie + Silas', 'Alfie', 'Silas', 0.5, 'Male', 'Hobbit Human', 'Weathered', -19.3, 4.7),
    ('Aldric + Teddy', 'Aldric', 'Teddy', 0.5, 'Male', 'Hobbit', 'Gentle', -18.9, 6.2),
    ('Old Nan + Imogen', 'Godmother', 'Imogen', 0.5, 'Female', 'Hobbit', 'Bright', -19.4, 11.6),
    ('Old Nan + Morwenna', 'Godmother', 'Morwenna', 0.6, 'Female', 'Hobbit', 'Balanced', -19.9, 9.2),
    ('Old Nan + Lottie', 'Godmother', 'Lottie', 0.6, 'Female', 'Hobbit Human', 'Commanding', -19.8, 12.1),
    ('Old Nan + Mortlake', 'Godmother', 'Mortlake', 0.6, 'Female', 'Human Hobbit', 'Weathered', -18.3, 8.2),
    ('Aldric + Toby', 'Aldric', 'Toby', 0.5, 'Male', 'Human', 'Balanced', -19.6, 6.9),
    ('Bramwell + Trevor', 'Bramwell', 'Trevor', 0.5, 'Male', 'Human', 'Gentle', -19.9, 4.7),
    ('Silas + Grub', 'Silas', 'Grub', 0.55, 'Male', 'Human', 'Commanding', -21.5, 2.4),
    ('Morwenna + Everly', 'Morwenna', 'Everly', 0.5, 'Female', 'Human', 'Gentle', -19.0, 9.4),
    ('Snow Queen + Pippa', 'Queen', 'Pippa', 0.5, 'Female', 'Human Rider', 'Bright', -20.0, 12.4),
    ('Lurker + Grub', 'Thing', 'Grub', 0.5, 'Male', 'Orc', 'Balanced', -19.6, 0.7),
    ('Lurker + Silas', 'Thing', 'Silas', 0.5, 'Male', 'Orc', 'Weathered', -21.2, -1.6),
    ('Vyrmathrax + Aldric', 'Vyrmathrax', 'Aldric', 0.6, 'Male', 'Ent Wizard', 'Weathered', -20.4, 0.9),
    ('Aldric + Bramwell', 'Aldric', 'Bramwell', 0.6, 'Male', 'Wizard Human', 'Commanding', -18.4, 4.7),
]]


def files(root):
    """Every file the voices consist of, and its digest."""
    yield from ((root/FOLDER/name, digest) for name, (_, digest) in FILES.items())
    yield from ((root/FOLDER/'sources'/(name+'.safetensors'), digest) for name, (_, digest) in SOURCES.items())


def installed(root):
    return all(path.is_file() for path, _ in files(root))


def mend(root):
    """Throw away what was damaged, by a power cut for example, so that it is fetched again. Says whether there was anything."""
    found = False
    for path, digest in files(root):
        if path.is_file():
            with path.open('rb') as file:
                good = hashlib.file_digest(file, 'sha256').hexdigest() == digest
            if not good:
                path.unlink()
                found = True
    return found


def install(root, report=lambda text, fraction=None: None):
    """Fetch the model and the designed characters, 72 MB together. Every file is checked."""
    from voice import download
    folder = root/FOLDER
    (folder/'sources').mkdir(parents=True, exist_ok=True)
    wanted = [(folder/name, MODEL.format(MODEL_AT)+name, digest) for name, (_, digest) in FILES.items()]
    wanted += [(folder/'sources'/(name+'.safetensors'), VOICES.format(VOICES_AT)+key+'.safetensors', digest)
               for name, (key, digest) in SOURCES.items()]
    sizes = {folder/name: size for name, (size, _) in FILES.items()}
    total = sum(sizes.get(path, 256136) for path, *_ in wanted)
    done = 0
    for path, url, digest in wanted:
        size = sizes.get(path, 256136)
        if not path.is_file():
            part = path.with_suffix(path.suffix+'.part')
            download(url, part, size+1_000_000, lambda fraction: report('Downloading voices', (done+size*min(1, fraction))/total))
            with part.open('rb') as file:
                if hashlib.file_digest(file, 'sha256').hexdigest() != digest:
                    part.unlink()
                    raise ValueError('Model checksum mismatch. Check for a newer release.')
            part.replace(path)
        done += size
        report('Downloading voices', done/total)


def table(path):
    """The numbers of a voice file, which has a short description in front of them."""
    import numpy as np
    raw = path.read_bytes()
    size, = struct.unpack('<Q', raw[:8])
    begin, end = json.loads(raw[8:8+size])['speaker_wavs']['data_offsets']
    return np.frombuffer(raw[8+size+begin:8+size+end], '<f4')


def write_table(path, values):
    head = json.dumps({'__metadata__': {'sig': 'ba7a5a45', 'epoch': '300'},
                       'speaker_wavs': {'dtype': 'F32', 'shape': [1, 512, 125], 'data_offsets': [0, 4*values.size]}}).encode()
    head += b' '*(-len(head) % 8)
    path.write_bytes(struct.pack('<Q', len(head))+head+values.astype('<f4').tobytes())


def able():
    """The engine ends the whole program on a processor that lacks AVX2, so ask first."""
    import sys
    if sys.platform != 'win32' or sys.getwindowsversion().build < 19041:
        return True         # Earlier versions of Windows cannot tell.
    import ctypes
    return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))


class Troupe:
    """Opens in a tenth of a second and stays open. One passage is made at a time."""
    def __init__(self, root, cores=4):
        self.root, self.folder, self.cores = root, root/FOLDER, max(1, min(3, cores))      # A fourth core makes it no faster.
        self.stage = None
        self.known = set()
        self.turn = threading.Lock()

    @property
    def ready(self):
        return self.stage is not None

    def load(self):
        if self.stage:
            return
        if not able():
            raise RuntimeError('The voices need a processor with AVX2, which this one does not have. Most made since 2015 do.')
        import ptts
        ptts.set_num_threads(self.cores)
        self.stage = ptts.TTS(str(self.folder), lang='en', quant='q8')

    def enter(self, number):
        """Have this character ready, blended if need be."""
        name = f'role-{number}'
        if name not in self.known:
            role = ROLES[number]
            source = self.folder/'sources'/(role.first+'.safetensors')
            try:
                if role.second:
                    values = role.share*table(source)+(1-role.share)*table(self.folder/'sources'/(role.second+'.safetensors'))
                    with workspace(self.folder) as folder:
                        write_table(folder/'voice.safetensors', values)
                        self.stage.add_voice(name, str(folder/'voice.safetensors'))
                else:
                    self.stage.add_voice(name, str(source))
            except OSError:     # The disk is full, for example. One of the two is better than silence, and next time it is tried again.
                self.stage.add_voice(name, str(source))
                return name
            self.known.add(name)
        return name

    def begin(self, text, number, tempo=1., take=0, freedom=.7):
        """A take as an open stream of pieces of 80 ms. One that nobody reads rests, and close() ends it."""
        with self.turn:
            name = self.enter(number)
            # Measured: 0.3 makes a passage a sixth longer, -0.3 a fifth shorter. Beyond that it does not go.
            self.stage.set_conditions({'duration_delta': f'{max(-.3, min(.35, 1.6*(1/tempo-1))):.3f}'})
            return self.stage.stream(text, voice=name, temperature=freedom, seed=1000+take)

    def flow(self, *what, **how):
        """The sound of one take as it is made."""
        sound = self.begin(*what, **how)
        try:
            yield from sound
        finally:
            sound.close()

    def take(self, *what, cancelled=lambda: False, **how):
        import numpy as np
        parts, flow = [], self.flow(*what, **how)
        for x in flow:
            parts.append(x)
            if cancelled():
                flow.close()
                break
        return np.concatenate(parts) if parts else np.zeros(0, np.float32)
