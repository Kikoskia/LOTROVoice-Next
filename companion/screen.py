"""Read a foreground LOTRO client on Windows. Elsewhere it reports that no game is open."""
import asyncio
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import sys
import time

WINDOWS = sys.platform == 'win32'
if WINDOWS:
    user = c.WinDLL('user32', use_last_error=True)
    kernel = c.WinDLL('kernel32', use_last_error=True)
    user.GetForegroundWindow.restype = w.HWND
    user.IsIconic.argtypes = [w.HWND]
    user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    user.ClientToScreen.argtypes = [w.HWND, c.POINTER(w.POINT)]
    user.GetClientRect.argtypes = [w.HWND, c.POINTER(w.RECT)]
    kernel.OpenProcess.restype = w.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    user.SetProcessDpiAwarenessContext(c.c_void_p(-4))
else:
    user = kernel = None


def game():
    if user is None:
        return None
    hwnd = user.GetForegroundWindow()
    if not hwnd or user.IsIconic(hwnd):
        return None
    pid = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, c.byref(pid))
    proc = kernel.OpenProcess(0x1000, False, pid.value)
    if not proc:
        return None
    try:
        buf, size = c.create_unicode_buffer(32768), w.DWORD(32768)
        if not kernel.QueryFullProcessImageNameW(proc, 0, buf, c.byref(size)):
            return None
        if Path(buf.value).name.lower() not in {'lotroclient64.exe', 'lotroclient.exe', 'lotroclient_awesomium.exe'}:
            return None
    finally:
        kernel.CloseHandle(proc)
    pt, rect = w.POINT(), w.RECT()
    if user.ClientToScreen(hwnd, c.byref(pt)) and user.GetClientRect(hwnd, c.byref(rect)):
        if rect.right > 0 and rect.bottom > 0:
            return hwnd, pt.x, pt.y, rect.right, rect.bottom


def cursor(g):
    p = w.POINT()
    user.GetCursorPos(c.byref(p))
    if g[1] <= p.x < g[1]+g[3] and g[2] <= p.y < g[2]+g[4]:
        return [(p.x-g[1])/g[3], (p.y-g[2])/g[4]]
    raise ValueError('Place the pointer inside the game window.')


def spans_displays(box,width,height):
    l,t,r,b = box
    return not (0<=l<r<=width and 0<=t<b<=height)


def grab(box):
    from PIL import ImageGrab
    all_screens = spans_displays(box,user.GetSystemMetrics(0),user.GetSystemMetrics(1))
    return ImageGrab.grab(bbox=box, all_screens=all_screens)


def capture(region):
    from PIL import ImageOps
    g = game()
    if not g or not region:
        return None
    _, x, y, width, height = g
    l, t, r, b = region
    if not (0 <= l < r <= 1 and 0 <= t < b <= 1):
        raise ValueError('Select the quest text area again.')
    box = (x+round(width*l), y+round(height*t), x+round(width*r), y+round(height*b))
    image = grab(box)
    if game() != g:
        return None
    gray = ImageOps.autocontrast(image.convert('L'), cutoff=1)
    if gray.resize((1,1)).getpixel((0,0)) < 126:
        gray = ImageOps.invert(gray)
    scale = min(2, 2400/max(gray.size))
    return gray.resize(tuple(round(n*scale) for n in gray.size)).convert('RGBA')


def frame(g):
    if not g or g != game():
        return
    _, x, y, width, height = g
    if width<600 or height<400:
        return
    image = grab((x,y,x+width,y+height))
    if game()!=g:
        return
    # Suppress default chat and hotbar before OCR. Custom layouts may move chat.
    image.paste(0,(0,int(.72*height),int(.37*width),height))
    image.paste(0,(0,int(.93*height),width,height))
    image.thumbnail((2880,1800))
    return image.convert('RGBA')


async def recognize(image, positioned=False, pixels=None):
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
    from winrt.windows.storage.streams import DataWriter
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    import winrt.windows.foundation.collections
    reader = OcrEngine.try_create_from_language(Language('en-US'))
    if reader is None:
        raise RuntimeError('Enable English OCR in Windows language settings, then reopen the app.')
    writer = DataWriter()
    writer.write_bytes(pixels if pixels is not None else image.tobytes('raw', 'BGRA'))
    bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8,
        image.width, image.height)
    try:
        operation = reader.recognize_async(bitmap)
        try:
            result = await asyncio.wait_for(operation,timeout=6)
        except TimeoutError:
            operation.cancel()
            raise TimeoutError('Windows OCR timed out') from None
        if positioned:
            from statistics import median
            boxes = []
            for line in result.lines:
                parts = [(word.text,word.bounding_rect) for word in line.words]
                if not parts:
                    continue
                # WinRT sometimes reports tilted baselines even on a flat game window.
                y = median(b.y+b.height/2 for _,b in parts)
                half = median(b.height for _,b in parts)/2
                for text,box in parts:
                    boxes.append((text, round(box.x), round(y-half),
                                  round(box.x+box.width), round(y+half)))
            return boxes
        return '\n'.join(line.text for line in result.lines)
    finally:
        bitmap.close()
        writer.close()


def documents():
    if user is None:
        raise OSError('Only available on Windows.')
    buf = c.create_unicode_buffer(32768)
    if c.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) != 0:
        raise OSError('Windows Documents folder is unavailable.')
    return Path(buf.value) / 'The Lord of the Rings Online'


def npc():
    file = documents() / 'Script.log'
    try:
        if time.time() - file.stat().st_mtime > 240:
            return ''
        with file.open('rb') as f:
            f.seek(max(0, file.stat().st_size-8192))
            data = f.read(8192)
        for line in reversed(data.decode('utf-8', 'replace').splitlines()):
            if '[LVNext]' in line:
                return line.split('[LVNext]', 1)[1].strip()[:100]
    except OSError:
        pass
    return ''


def install_plugin():
    folder = documents() / 'Plugins' / 'VoiceNext'
    src = Path(__file__).resolve().parent / 'plugin'
    if not documents().is_dir():
        raise FileNotFoundError('Run LOTRO once to create its Documents folder.')
    for rel in ('VoiceNext.plugin', 'Reader/Main.lua'):
        dest = folder / rel
        if dest.exists() and dest.read_bytes() != (src / rel).read_bytes():
            raise FileExistsError('A different VoiceNext plugin exists. It was left untouched.')
    for rel in ('VoiceNext.plugin', 'Reader/Main.lua'):
        dest = folder / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            with dest.open('xb') as out:
                out.write((src / rel).read_bytes())
