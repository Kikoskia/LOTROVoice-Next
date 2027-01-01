"""Temporary: the real Windows output, recorded back through a virtual cable."""
import sys, threading, time
import numpy as np, sounddevice as sd
import core, live_audio
from player import Clip, Player, RATE, BLOCK
print('outputs', live_audio.devices()); print(sd.query_devices())
name = next(n for n in live_audio.devices() if 'CABLE' in n.upper())
back = next(i for i, d in enumerate(sd.query_devices()) if 'CABLE Output' in d['name'] and d['max_input_channels'] and 'WASAPI' in sd.query_hostapis(d['hostapi'])['name'])
rate = int(sd.query_devices(back)['default_samplerate'])
chunks = []; stream = sd.InputStream(device=back, channels=1, samplerate=rate, blocksize=rate//100, callback=lambda d, *_: chunks.append((time.perf_counter(), d[:, 0].copy()))); stream.start()
def tone(seconds, f=440, level=9000): t = np.arange(round(seconds*RATE)); return (level*np.sin(2*np.pi*f*t/RATE)).astype('<i2').tobytes()
notes = []; p = Player(lambda: core.open_output(name.split(' · ')[-1]), lambda *e: notes.append(e)); p.volume = 100; p.start()
def recorded(): return np.concatenate([c for _, c in chunks])
def onset(since):
    for t, c in chunks:
        if t > since and np.abs(c).max() > .02: return t-len(c)/rate+np.flatnonzero(np.abs(c) > .02)[0]/rate
# A busy computer: several threads that hog the interpreter, as image work does.
stop = []; 
def hog():
    a = np.random.rand(700, 700)
    while not stop: a @ a; sum(range(20000)); time.sleep(.002)
p.keep_ready(True); time.sleep(1.5)
for busy in (False, True):
    if busy: [threading.Thread(target=hog, daemon=True).start() for _ in range(3)]
    lat = []
    for _ in range(8):
        time.sleep(.5); t = time.perf_counter(); p.add(Clip(tone(.25))); time.sleep(.5); o = onset(t); lat.append(round(1000*(o-t)) if o else None)
    print('busy' if busy else 'quiet', 'computer: request to sound in the recording, ms', lat, flush=True)
    chunks.clear(); p.add(Clip(tone(8))); time.sleep(9); x = recorded(); on = np.flatnonzero(np.abs(x) > .02); x = x[on[0]:on[-1]]
    env = np.abs(x[:len(x)//(rate//200)*(rate//200)].reshape(-1, rate//200)).max(1); holes = int((env < .05).sum()); where = (np.flatnonzero(env < .05)*5).tolist()
    print('   8 s tone: heard for', round(len(x)/rate, 2), 's, holes of 5 ms:', holes, 'at ms', where, 'of', round(1000*len(x)/rate), flush=True)
stop.append(1)
# The floor: the same cable driven through WASAPI at its lowest shared latency.
front = next(i for i, d in enumerate(sd.query_devices()) if d['max_output_channels'] and 'CABLE Input' in d['name'] and 'WASAPI' in sd.query_hostapis(d['hostapi'])['name']) if any('CABLE Input' in d['name'] for d in sd.query_devices()) else next(i for i, d in enumerate(sd.query_devices()) if d['max_output_channels'] and 'WASAPI' in sd.query_hostapis(d['hostapi'])['name'])
fire = []; ph = [0]
def out(buf, n, *_):
    buf[:] = 0
    if fire and time.perf_counter() > fire[0]:
        t = ph[0]+np.arange(n); ph[0] += n; buf[:] = (.3*np.sin(2*np.pi*440*t/fr))[:, None]
        if ph[0] > fr//4: fire.clear(); ph[0] = 0
fr = int(sd.query_devices(front)['default_samplerate'])
with sd.OutputStream(device=front, channels=2, samplerate=fr, latency='low', callback=out) as w:
    print('WASAPI says its latency is', round(1000*w.latency), 'ms'); lat = []
    time.sleep(1)
    for _ in range(8):
        time.sleep(.5); t = time.perf_counter(); fire.append(t); time.sleep(.6); o = onset(t); lat.append(round(1000*(o-t)) if o else None)
    print('WASAPI: request to sound in the recording, ms', lat, flush=True)
p.keep_ready(False); print('notes', notes); before = threading.active_count()
t = time.time()
for _ in range(60):
    o = core.open_output(None); o.write(tone(.02)); assert not o.moved(); o.close()
print('60 times opened and closed in', round(time.time()-t, 1), 's; threads', before, threading.active_count())
o = core.open_output(None); [o.write(tone(.02)) for _ in range(9)]; left = o.close(); print('unheard blocks handed back on a switch:', len(left), 'of 9'); p.close(); time.sleep(.3)
print('sound check finished')
