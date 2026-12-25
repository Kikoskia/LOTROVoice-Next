"""FIFO for one 24 kHz utterance and native, gapless Windows PCM playback."""
import ctypes as c
import queue
import wave
import time
import threading
from contextlib import contextmanager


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


class Output:
    """One exclusive Windows output, released after an idle gap or a device change."""
    def __init__(self):
        self.lock = threading.Lock()
        self.handle = self.timer = self.output = None
        self.closed = False

    def _release(self):
        if self.handle is not None:
            self.mm.waveOutClose(self.handle)
            self.handle = None

    def _expire(self):
        with self.lock:
            if self.timer is threading.current_thread():
                self._release()
                self.timer = None

    def close(self):
        self.closed = True
        # An active writer owns the handle and will release it on exit.
        if self.lock.acquire(False):
            try:
                if self.timer:
                    self.timer.cancel()
                self._release()
            finally:
                self.lock.release()

    @contextmanager
    def use(self, output):
        with self.lock:
            if self.closed:
                raise InterruptedError('Audio output closed')
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if output!=self.output:
                self._release()
            if self.handle is None:
                self.mm = c.WinDLL('winmm')
                device = c.c_void_p()
                fmt = Format(1,1,24000,48000,2,16,0)
                check(self.mm.waveOutOpen(c.byref(device),output,c.byref(fmt),0,0,0))
                self.handle,self.output = device,output
            try:
                yield self.mm,self.handle
            except BaseException:
                self._release()
                raise
            finally:
                if self.closed:
                    self._release()
                elif self.handle is not None:
                    self.timer = threading.Timer(10,self._expire)
                    self.timer.daemon = True
                    self.timer.start()

    def prepare(self,output):
        if self.closed or self.lock.locked() or self.handle is not None:
            return
        def warm():
            try:
                with self.use(output):
                    pass
            except OSError:
                pass  # The consumer retries and reports failures.
        threading.Thread(target=warm,daemon=True).start()


def play(stream, volume, cancelled, paused, output=-1, on_play=None, device_pool=None):
    pool = device_pool or Output()
    try:
        with pool.use(output) as (mm,device):
            _write(mm,device,stream,volume,cancelled,paused,on_play)
    finally:
        if device_pool is None:
            pool.close()


def _write(mm, device, stream, volume, cancelled, paused, on_play):
    """Keep buffers pinned until WHDR_DONE and stop dead streams without timing out pauses."""
    import numpy as np
    progress = time.monotonic()
    pending = []
    size = c.sizeof(Header)
    eof = held = False
    try:
        while not cancelled():
            now = time.monotonic()
            if held:
                progress = now
            elif now-progress > (15 if pending else 45):
                raise TimeoutError('Windows audio or Studio stream stalled')
            if paused.is_set()!=held:
                held = not held
                check((mm.waveOutPause if held else mm.waveOutRestart)(device))
            while pending and pending[0][0].flags & 1:
                check(mm.waveOutUnprepareHeader(device,c.byref(pending[0][0]),size))
                pending.pop(0)
                progress = now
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
            if cancelled():
                break
            if not pcm:
                continue
            scaled = (np.frombuffer(pcm,'<i2')*(volume()/100.)).astype('<i2')
            h = Header(scaled.ctypes.data,scaled.nbytes)
            check(mm.waveOutPrepareHeader(device,c.byref(h),size))
            pending.append((h,scaled))
            if cancelled():
                break
            check(mm.waveOutWrite(device,c.byref(h),size))
            progress = time.monotonic()
            if on_play and not cancelled():
                on_play()
                on_play = None
    finally:
        mm.waveOutReset(device)
        for h,_ in pending:
            mm.waveOutUnprepareHeader(device,c.byref(h),size)
