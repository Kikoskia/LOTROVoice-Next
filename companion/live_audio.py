"""FIFO for one 24 kHz utterance and native, gapless Windows PCM playback."""
import ctypes as c
import queue
import wave
import time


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
    """Use WAVE_FORMAT_QUERY to avoid selecting a broken Windows mapper."""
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
    return result or {'Windows default':-1}


def from_wav(path):
    stream = Stream()
    with wave.open(str(path),'rb') as w:
        if w.getparams()[:3]!=(1,2,24000):
            raise ValueError('Unexpected Studio cache format')
        while block := w.readframes(12000):
            stream.put(block)
    stream.finish()
    return stream


def play(stream, volume, cancelled, paused, output=-1, on_play=None):
    """Keep every buffer pinned until waveOut signals WHDR_DONE, including on Stop."""
    import numpy as np
    mm = c.WinDLL('winmm')
    device = c.c_void_p()
    fmt = Format(1,1,24000,48000,2,16,0)
    check(mm.waveOutOpen(c.byref(device),output,c.byref(fmt),0,0,0))
    pending = []
    size = c.sizeof(Header)
    eof = held = False
    try:
        while not cancelled():
            if paused.is_set()!=held:
                held = not held
                check((mm.waveOutPause if held else mm.waveOutRestart)(device))
            while pending and pending[0][0].flags & 1:
                check(mm.waveOutUnprepareHeader(device,c.byref(pending[0][0]),size))
                pending.pop(0)
            if eof and not pending:
                break
            if eof or held or len(pending)>=4:
                time.sleep(.012)
                continue
            try:
                pcm = stream.blocks.get(timeout=.025)
            except queue.Empty:
                continue
            if pcm is None:
                eof = True
                continue
            scaled = (np.frombuffer(pcm,'<i2')*(volume()/100.)).astype('<i2')
            h = Header(scaled.ctypes.data,scaled.nbytes)
            check(mm.waveOutPrepareHeader(device,c.byref(h),size))
            pending.append((h,scaled))
            check(mm.waveOutWrite(device,c.byref(h),size))
            if on_play:
                on_play()
                on_play = None
    finally:
        mm.waveOutReset(device)
        for h,_ in pending:
            mm.waveOutUnprepareHeader(device,c.byref(h),size)
        mm.waveOutClose(device)
