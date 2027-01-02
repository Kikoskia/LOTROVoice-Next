"""The Windows side of playback: devices, and a blocking 24 kHz PCM writer."""
import collections
import ctypes as c
import queue
import time
import wave


class Stream:
    def __init__(self):
        self.blocks = queue.Queue()

    def put(self, pcm):
        self.blocks.put(pcm)

    def finish(self):
        self.blocks.put(None)


class Format(c.Structure):
    _pack_ = 1
    _fields_ = [('tag',c.c_uint16),('channels',c.c_uint16),('rate',c.c_uint32),
                ('byte_rate',c.c_uint32),('align',c.c_uint16),('bits',c.c_uint16),
                ('extra',c.c_uint16)]


class Header(c.Structure):
    _fields_ = [('data',c.c_void_p),('length',c.c_uint32),('recorded',c.c_uint32),
                ('user',c.c_size_t),('flags',c.c_uint32),('loops',c.c_uint32),
                ('next',c.c_void_p),('reserved',c.c_size_t)]


def check(code):
    if code:
        raise OSError(f'Windows audio error {code}. Check your playback device.')


def devices():
    """Names and numbers of the outputs.

    The entry for the Windows default (-1) is missing where that route is broken, which
    happens on some computers. Asking with WAVE_FORMAT_QUERY finds out without a sound.
    """
    mm = c.WinDLL('winmm')
    fmt = Format(1,1,24000,48000,2,16,0)
    result = {}
    if not mm.waveOutOpen(None,-1,c.byref(fmt),0,0,1):
        result['Windows default'] = -1
    for i in range(mm.waveOutGetNumDevs()):
        caps = c.create_string_buffer(84)  # WAVEOUTCAPSW
        if not mm.waveOutGetDevCapsW(c.c_size_t(i),caps,84):
            name = caps.raw[8:72].decode('utf-16-le','replace').split('\0')[0]
            result[f'{i+1} · {name}'] = i
    return result


def route(name, found, preferred):
    """Which outputs to try, best first: the chosen one, what Windows prefers, then any other."""
    plain = (name or '').split(' · ',1)[-1]
    chosen = [i for label,i in found.items() if name and label.split(' · ',1)[-1]==plain]
    default = [i for i in (-1,preferred) if i in found.values()]
    return list(dict.fromkeys([*chosen,*default,*found.values()]))


def open_output(name):
    """Open the saved device by name, because Windows renumbers devices. If it fails, open one that works."""
    found = devices()
    failure = OSError('Windows offers no sound output to this app.')
    for device in route(name,found,signature(c.WinDLL('winmm'))[1]):
        try:
            return Output(device)
        except OSError as exc:
            failure = exc
    raise failure


def from_wav(path):
    stream = Stream()
    with wave.open(str(path),'rb') as w:
        if w.getparams()[:3]!=(1,2,24000):
            raise ValueError('Unexpected Studio cache format')
        while block := w.readframes(12000):
            stream.put(block)
    stream.finish()
    return stream


class Output:
    """A Windows PCM device. write() blocks while enough sound is already waiting.

    Windows signals every finished block, so waiting costs nothing and ends on time.
    """
    DONE = 1

    def __init__(self, device=-1, depth=11):
        self.mm = mm = c.WinDLL('winmm')
        self.kernel = kernel = c.WinDLL('kernel32')
        kernel.CreateEventW.restype = c.c_void_p
        kernel.WaitForSingleObject.argtypes = [c.c_void_p, c.c_uint32]
        kernel.CloseHandle.argtypes = [c.c_void_p]
        mm.waveOutOpen.argtypes = [c.c_void_p, c.c_uint32, c.c_void_p, c.c_size_t, c.c_size_t, c.c_uint32]
        for name in ('waveOutPrepareHeader', 'waveOutUnprepareHeader', 'waveOutWrite'):
            getattr(mm, name).argtypes = [c.c_void_p, c.c_void_p, c.c_uint32]
        mm.waveOutReset.argtypes = mm.waveOutClose.argtypes = [c.c_void_p]
        self.device = device
        self.depth = depth          # Blocks that may wait. Fewer react sooner, more survive a busy game.
        self.pending = collections.deque()
        self.handle = c.c_void_p()
        self.event = kernel.CreateEventW(None, False, False, None)
        self.devices = signature(mm)
        fmt = Format(1,1,24000,48000,2,16,0)
        try:
            check(mm.waveOutOpen(c.byref(self.handle),device & 0xffffffff,c.byref(fmt),self.event or 0,0,
                                 0x50000 if self.event else 0))
        except OSError:
            self.release()
            raise

    def collect(self):
        while self.pending and self.pending[0][0].flags & self.DONE:
            header,_ = self.pending.popleft()
            check(self.mm.waveOutUnprepareHeader(self.handle,c.byref(header),c.sizeof(Header)))

    def write(self, pcm):
        # Buffers stay pinned here until Windows has finished with them.
        deadline = time.monotonic()+2
        self.collect()
        while len(self.pending) >= self.depth:
            if time.monotonic() > deadline:
                raise OSError('Windows audio stopped responding')
            if self.event:
                self.kernel.WaitForSingleObject(self.event,100)
            else:
                time.sleep(.005)
            self.collect()
        data = c.create_string_buffer(pcm,len(pcm))
        header = Header(c.addressof(data),len(pcm))
        check(self.mm.waveOutPrepareHeader(self.handle,c.byref(header),c.sizeof(Header)))
        self.pending.append((header,data))
        check(self.mm.waveOutWrite(self.handle,c.byref(header),c.sizeof(Header)))

    def moved(self):
        """Devices came or went, or another one became the default."""
        return signature(self.mm) != self.devices

    def release(self):
        if self.event:
            self.kernel.CloseHandle(self.event)
            self.event = None

    def close(self):
        """Stop at once. Returns the blocks that nobody heard."""
        unheard = [data.raw for header,data in self.pending if not header.flags & self.DONE]
        self.mm.waveOutReset(self.handle)
        for header,_ in self.pending:
            self.mm.waveOutUnprepareHeader(self.handle,c.byref(header),c.sizeof(Header))
        self.pending.clear()
        self.mm.waveOutClose(self.handle)
        self.release()
        return unheard


def signature(mm):
    """How many outputs there are and which one Windows prefers."""
    chosen,flags = c.c_uint32(),c.c_uint32()
    mm.waveOutMessage(c.c_void_p(-1),0x2015,c.byref(chosen),c.byref(flags))     # DRVM_MAPPER_PREFERRED_GET
    return mm.waveOutGetNumDevs(),chosen.value


def prioritise():
    """Keep sound steady while the game is busy. Applies to the calling thread."""
    task = c.c_uint32()
    enroll = c.WinDLL('avrt').AvSetMmThreadCharacteristicsW
    enroll.restype = c.c_void_p
    if not enroll('Audio',c.byref(task)):       # The service that looks after media threads may be off.
        kernel = c.WinDLL('kernel32')
        kernel.GetCurrentThread.restype = c.c_void_p
        kernel.SetThreadPriority(c.c_void_p(kernel.GetCurrentThread()),2)

