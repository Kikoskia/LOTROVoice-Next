"""Temporary: where the time goes on Windows. Removed after measuring."""
import asyncio, ctypes as c, os, statistics as st, sys, tempfile, time, subprocess
from ctypes import wintypes as w
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageGrab
T = time.perf_counter
def ms(name, f, n=12, skip=2):
    a = []
    for _ in range(n+skip):
        t = T(); f(); a.append(1000*(T()-t))
    a = a[skip:]; print(f'{name:58s} median {st.median(a):7.2f}  worst {max(a):7.2f} ms', flush=True)
user = c.WinDLL('user32'); gdi = c.WinDLL('gdi32'); mm = c.WinDLL('winmm')
user.SetProcessDpiAwarenessContext(c.c_void_p(-4))
print('cpus', os.cpu_count(), 'screen', user.GetSystemMetrics(0), user.GetSystemMetrics(1), 'sound devices', mm.waveOutGetNumDevs())
W, H = user.GetSystemMetrics(0), user.GetSystemMetrics(1)
for f in ('GetDC',): getattr(user, f).restype = c.c_void_p
for f in ('CreateCompatibleDC', 'CreateDIBSection', 'SelectObject'): getattr(gdi, f).restype = c.c_void_p
class BI(c.Structure):
    _fields_ = [('size', w.DWORD), ('w', w.LONG), ('h', w.LONG), ('planes', w.WORD), ('bits', w.WORD), ('comp', w.DWORD), ('img', w.DWORD), ('x', w.LONG), ('y', w.LONG), ('used', w.DWORD), ('imp', w.DWORD)]
class Cam:
    def __init__(s, wd, ht):
        s.dc = c.c_void_p(user.GetDC(None)); s.mem = c.c_void_p(gdi.CreateCompatibleDC(s.dc))
        bi = BI(c.sizeof(BI), wd, -ht, 1, 32, 0, 0, 0, 0, 0, 0); p = c.c_void_p()
        s.bmp = c.c_void_p(gdi.CreateDIBSection(s.mem, c.byref(bi), 0, c.byref(p), None, 0)); gdi.SelectObject(s.mem, s.bmp)
        s.view = np.ctypeslib.as_array((c.c_ubyte*(wd*ht*4)).from_address(p.value)).reshape(ht, wd, 4); s.w, s.h = wd, ht
    def grab(s, x=0, y=0):
        ok = gdi.BitBlt(s.mem, 0, 0, s.w, s.h, s.dc, x, y, 0x00CC0020); gdi.GdiFlush(); assert ok; return s.view
print('--- capture')
ms('PIL ImageGrab full screen', lambda: ImageGrab.grab())
full = Cam(W, H); ms(f'BitBlt {W}x{H}', full.grab)
part = Cam(700, 560); ms('BitBlt 700x560', part.grab)
ms('copy 700x560', lambda: part.view.copy())
import screen, smoke, quest_panel, vision, zlib, quest_index
print('--- quest image', )
img = smoke.quest(*smoke.QUESTS[0], True); panel = quest_panel.locate(img)
big = img.resize((2560, 1600)); ms('locate 1600x1000', lambda: quest_panel.locate(img)); ms('locate 2560x1600', lambda: quest_panel.locate(big))
ms('thumbnail 3840x2160 -> 2880x1800', lambda: Image.new('RGB', (3840, 2160)).thumbnail((2880, 1800)), 5)
ms('convert RGBA 2560x1440', lambda: Image.new('RGB', (2560, 1440)).convert('RGBA'))
ms('prepare', lambda: quest_panel.prepare(img, panel))
page = quest_panel.prepare(img, panel)
print('--- OCR')
def rec(im): return asyncio.run(screen.recognize(im, True))
ms('asyncio.run empty', lambda: asyncio.run(asyncio.sleep(0)))
ms(f'recognize panel page {page.size}', lambda: rec(page))
ms('recognize whole window 1600x1000', lambda: rec(img))
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
from winrt.windows.storage.streams import DataWriter
import winrt.windows.foundation, winrt.windows.foundation.collections
ms('create OCR engine', lambda: OcrEngine.try_create_from_language(Language('en-US')))
eng = OcrEngine.try_create_from_language(Language('en-US')); print('max dimension', OcrEngine.max_image_dimension)
runner = asyncio.Runner()
def bitmap(a, gray=False):
    wr = DataWriter(); wr.write_bytes(a.tobytes())
    return SoftwareBitmap.create_copy_from_buffer(wr.detach_buffer(), BitmapPixelFormat.GRAY8 if gray else BitmapPixelFormat.BGRA8, a.shape[1], a.shape[0])
async def go(b): return await eng.recognize_async(b)
def words(a, gray=False):
    r = runner.run(go(bitmap(a, gray))); return ' '.join(x.text for l in r.lines for x in l.words)
g = np.asarray(page.convert('L')); rgba = np.asarray(page)
ms('bitmap BGRA', lambda: bitmap(rgba)); ms('bitmap GRAY8', lambda: bitmap(g, True))
ms('engine reused, BGRA page', lambda: words(rgba)); ms('engine reused, GRAY8 page', lambda: words(g, True))
ink = np.argwhere(g < 140); y0, x0 = ink.min(0); y1, x1 = ink.max(0)+1
crop = g[max(0, y0-16):y1+16, max(0, x0-16):x1+16].copy(); ms(f'GRAY8 cropped to text {crop.shape[::-1]}', lambda: words(crop, True)); print('   ', words(crop, True))
for k in (1., 1.25, 1.5, 1.75):
    im = np.asarray(Image.fromarray(crop).resize((round(crop.shape[1]*k/2), round(crop.shape[0]*k/2)))); im = np.pad(im, 12, constant_values=255)
    ms(f'GRAY8 cropped scale {k}', lambda: words(im, True)); print('   ', words(im, True))
long = ' '.join(t for _, t in smoke.QUESTS*3); L = smoke.quest('x', long, True); P = quest_panel.locate(L); G = np.asarray(quest_panel.prepare(L, P).convert('L'))
ms(f'long quest {G.shape[::-1]}', lambda: words(G, True)); print('   ', len(words(G, True).split()), 'words of', len(long.split()))
ink = np.argwhere(G < 140); y0, x0 = ink.min(0); y1, x1 = ink.max(0)+1; C = G[max(0, y0-16):y1+16, max(0, x0-16):x1+16].copy(); ms(f'long quest cropped {C.shape[::-1]}', lambda: words(C, True))
half = np.pad(np.asarray(Image.fromarray(C).resize((C.shape[1]*5//8, C.shape[0]*5//8))), 12, constant_values=255); ms(f'long quest cropped scale 1.25', lambda: words(half, True)); print('   ', words(half, True))
def cut(a, n):
    """Split between text lines."""
    blank = np.flatnonzero((a > 200).all(1)); out = [0]
    for i in range(1, n): out.append(int(blank[np.abs(blank-a.shape[0]*i/n).argmin()]))
    return [a[i:j].copy() for i, j in zip(out, out[1:]+[a.shape[0]])]
engines = [OcrEngine.try_create_from_language(Language('en-US')) for _ in range(4)]
async def many(parts):
    async def one(e, x): return await e.recognize_async(bitmap(np.pad(x, 8, constant_values=255), True))
    return await asyncio.gather(*[one(e, x) for e, x in zip(engines, parts)])
for n in (1, 2, 3, 4):
    parts = cut(half, n); ms(f'long quest scale 1.25 in {n} parallel strips', lambda: runner.run(many(parts)))
    print('   ', sum(len(l.words) for r in runner.run(many(parts)) for l in r.lines), 'words')
print('--- accuracy: word errors by font, pixel size and scaling rule')
from PIL import ImageFont
from difflib import SequenceMatcher
TEXT = "'Well met, Halbarad! I'd not thought to see a friendly face on this road, not after what happened at Oatbarton. The wolves came down from the hills three nights ago, and they were not hunting for food. Will you carry 12 letters to Éogar of Bree-town? If you find him, tell him that I kept my promise...'"
def draw(font, size, width=520):
    f = ImageFont.truetype(font, size); im = Image.new('L', (width, 900), 255); d = ImageDraw.Draw(im); y, line = 14, ''
    for word in TEXT.split()+['']:
        if not word or d.textlength(line+' '+word, font=f) > width-30: d.text((14, y), line, font=f, fill=25); y += round(size*1.3); line = word
        else: line = (line+' '+word).strip()
    return np.asarray(im.crop((0, 0, width, y+14)))
def height(a):
    r = (a < 140).any(1); e = np.flatnonzero(np.diff(np.r_[False, r, False])).reshape(-1, 2); return float(np.median(e[:, 1]-e[:, 0]))
def errors(t):
    x, y = TEXT.split(), t.split(); return max(len(x), len(y))-sum(b.size for b in SequenceMatcher(None, x, y, autojunk=False).get_matching_blocks())
total = {}
for font in ('arial.ttf', 'verdana.ttf', 'georgia.ttf', 'times.ttf', 'trebuc.ttf', 'pala.ttf'):
    for size in (11, 12, 13, 14, 16, 18, 21, 26):
        a = draw(font, size); h = height(a); row = []
        for rule in (1, 1.5, 2, 'h22', 'h26', 'h30'):
            k = rule if not isinstance(rule, str) else min(3., max(1., int(rule[1:])/h))
            x = np.asarray(Image.fromarray(a).resize((round(a.shape[1]*k), round(a.shape[0]*k)), Image.Resampling.BICUBIC)) if k != 1 else a
            t = T(); got = words(x, True); cost = 1000*(T()-t); e = errors(got); row.append(f'{rule}:{e}'); q = total.setdefault(str(rule), [0, 0.]); q[0] += e; q[1] += cost
            if rule == 'h26' and e: miss = [w for w in got.split() if w not in TEXT.split()][:6]
        print(f'{font:12s}{size:3d}px row height {h:4.0f}', *row, flush=True)
print({k: (v[0], round(v[1]/48, 1)) for k, v in total.items()}, 'total errors, mean ms')
print('--- index')
db = Path('check/reference.db')
if db.exists():
    text = 'The road is long and I have not seen my brother since the harvest ended last year.'; ms('match', lambda: quest_index.match(db, text)); ms('gender', lambda: quest_index.gender(db, 'Halbarad'))
print('--- files')
import wave
d = Path(tempfile.mkdtemp())
def wav():
    p = d/f'{T()}.part'; 
    with wave.open(str(p), 'wb') as o: o.setparams((1, 2, 24000, 0, 'NONE', '')); o.writeframes(bytes(96000))
    q = p.with_suffix('.wav'); os.replace(p, q); 
    with wave.open(str(q)) as i: i.readframes(99999)
ms('write, rename and read back a 2 s clip', wav)
from health import replace_json
ms('replace_json verified', lambda: replace_json(d/'x.json', [dict(a=1)]*100, True))
import json
ms('settings save', lambda: ((d/'s.tmp').write_text(json.dumps(dict(a=[1]*3000))), (d/'s.tmp').replace(d/'s.json')))
ms('screen.npc', screen.npc); ms('screen.game', screen.game)
print('--- voice')
root = Path('check')
if voice_ok := (root/'kokoro-multi-lang-v1_0').exists():
    import voice
    t = T(); import sherpa_onnx; print('import sherpa', round(1000*(T()-t)))
    for n in (2, 3, 4):
        voice.threads = lambda n=n: n
        e = voice.Engine(root); t = T(); e.load(); a = 1000*(T()-t); e.tts.generate('Ready.', sid=26, speed=1.); b = 1000*(T()-t)
        out = []
        for s in ('Well met!', 'Will you help us, traveller?', 'I had not thought to see a friendly face on this road after what happened at the old mill.'):
            t = T(); e.tts.generate(s, sid=26, speed=1.); out.append(round(1000*(T()-t)))
        print(f'{n} threads: load {a:.0f} ms, warm {b:.0f} ms, speak {out}', flush=True)
print('--- start-up')
py = sys.executable
for code in ('pass', 'import numpy', 'import PySide6.QtWidgets', 'import PySide6.QtWidgets, PySide6.QtSvg, PySide6.QtNetwork', 'import sherpa_onnx', 'import app', 'import app; from ui.window import Window'):
    a = []
    for _ in range(4): t = T(); subprocess.run([py, '-c', code], check=True); a.append(1000*(T()-t))
    print(f'{code:70s} first {a[0]:.0f}  then {min(a[1:]):.0f} ms', flush=True)
