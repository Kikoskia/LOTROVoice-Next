"""Read a foreground LOTRO client on Windows. Elsewhere it reports that no game is open."""
import asyncio
import ctypes as c
from ctypes import wintypes as w
import functools
from pathlib import Path
from statistics import median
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
    user.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, c.c_int]
    user.IsWindowVisible.argtypes = [w.HWND]
    user.GetShellWindow.restype = w.HWND
    user.SetProcessDpiAwarenessContext(c.c_void_p(-4))
else:
    user = kernel = None


CLIENTS = {'lotroclient64.exe', 'lotroclient.exe', 'lotroclient_awesomium.exe'}
owners = {}     # Window and process id, and whether that is the game.


def program(pid):
    """The file name of a running program, or nothing when Windows does not tell."""
    proc = kernel.OpenProcess(0x1000, False, pid)
    if not proc:
        return ''
    try:
        buf, size = c.create_unicode_buffer(32768), w.DWORD(32768)
        return Path(buf.value).name.lower() if kernel.QueryFullProcessImageNameW(proc, 0, buf, c.byref(size)) else ''
    finally:
        kernel.CloseHandle(proc)


def caption(hwnd):
    buf = c.create_unicode_buffer(200)
    user.GetWindowTextW(hwnd, buf, 200)
    return buf.value


def is_game(hwnd):
    pid = w.DWORD()
    user.GetWindowThreadProcessId(hwnd, c.byref(pid))
    key = hwnd, pid.value
    if key not in owners:
        name = program(pid.value)
        if not name:        # Some games hide from other programs. Then the title has to do.
            return caption(hwnd).startswith('The Lord of the Rings Online')
        if len(owners) > 500:
            owners.clear()
        owners[key] = name in CLIENTS
    return owners[key]


def running():
    """True while LOTRO has a window anywhere, in front or not."""
    if user is None:
        return False
    found = []

    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def look(hwnd, _):
        if user.IsWindowVisible(hwnd) and is_game(hwnd):
            found.append(hwnd)
        return not found
    user.EnumWindows(look, 0)
    return bool(found)


def facts():
    """What this app can see of Windows and the game, for the report in Settings."""
    if user is None:
        return {'Windows': 'no'}
    def owner(hwnd):
        pid = w.DWORD()
        user.GetWindowThreadProcessId(hwnd, c.byref(pid))
        return program(pid.value) or 'hidden from this app'
    front = user.GetForegroundWindow()
    return {'LOTRO has a window': running(), 'LOTRO is in front': bool(game()), 'program in front': owner(front) if front else 'none',
            'sees the Windows desktop': owner(user.GetShellWindow()), 'started as administrator': bool(c.windll.shell32.IsUserAnAdmin()),
            'screen': f'{user.GetSystemMetrics(0)} x {user.GetSystemMetrics(1)}'}


def game():
    """(window, left, top, width, height) while LOTRO is in front."""
    if user is None:
        return None
    hwnd = user.GetForegroundWindow()
    if not hwnd or user.IsIconic(hwnd) or not is_game(hwnd):
        return None
    pt, rect = w.POINT(), w.RECT()
    if user.ClientToScreen(hwnd, c.byref(pt)) and user.GetClientRect(hwnd, c.byref(rect)):
        if rect.right > 0 and rect.bottom > 0:
            return hwnd, pt.x, pt.y, rect.right, rect.bottom


class Bitmap(c.Structure):
    _fields_ = [('size', w.DWORD), ('width', w.LONG), ('height', w.LONG), ('planes', w.WORD), ('bits', w.WORD),
                ('compression', w.DWORD), ('image', w.DWORD), ('x', w.LONG), ('y', w.LONG),
                ('used', w.DWORD), ('important', w.DWORD)]


class Camera:
    """Copies any part of the screen into memory that is kept and reused.

    Pixels arrive as rows of blue, green, red and an unused byte. They are valid
    until the next grab. Each camera belongs to one thread.
    """
    def __init__(self):
        self.gdi = gdi = c.WinDLL('gdi32', use_last_error=True)
        for name in ('CreateCompatibleDC', 'CreateDIBSection', 'SelectObject'):
            getattr(gdi, name).restype = c.c_void_p
        gdi.BitBlt.argtypes = [c.c_void_p, *[c.c_int]*4, c.c_void_p, c.c_int, c.c_int, w.DWORD]
        gdi.DeleteObject.argtypes = gdi.DeleteDC.argtypes = [c.c_void_p]
        gdi.SelectObject.argtypes = [c.c_void_p, c.c_void_p]
        user.GetDC.restype = c.c_void_p
        user.GetDC.argtypes = [c.c_void_p]
        user.ReleaseDC.argtypes = [c.c_void_p, c.c_void_p]
        self.memory = self.sheet = self.former = self.pixels = None
        self.width = self.height = 0

    def fit(self, width, height):
        import numpy as np
        if width <= self.width and height <= self.height:
            return
        self.close()
        width, height = max(width, self.width), max(height, self.height)
        gdi, bits = self.gdi, c.c_void_p()
        self.memory = gdi.CreateCompatibleDC(None)
        info = Bitmap(c.sizeof(Bitmap), width, -height, 1, 32)
        self.sheet = gdi.CreateDIBSection(c.c_void_p(self.memory), c.byref(info), 0, c.byref(bits), None, 0)
        if not self.sheet or not bits:
            self.close()
            raise OSError('The screen could not be read.')
        self.former = gdi.SelectObject(self.memory, self.sheet)
        block = (c.c_ubyte*(width*height*4)).from_address(bits.value)
        self.pixels = np.ctypeslib.as_array(block).reshape(height, width, 4)
        self.width, self.height = width, height

    def grab(self, x, y, width, height):
        self.fit(width, height)
        source = user.GetDC(None)
        try:
            if not self.gdi.BitBlt(self.memory, 0, 0, width, height, source, x, y, 0x00CC0020):
                raise OSError('The screen could not be read.')
            self.gdi.GdiFlush()
        finally:
            user.ReleaseDC(None, source)
        return self.pixels[:height, :width]

    def close(self):
        self.pixels = None
        if self.memory:
            if self.former:
                self.gdi.SelectObject(self.memory, self.former)
            if self.sheet:
                self.gdi.DeleteObject(self.sheet)
            self.gdi.DeleteDC(self.memory)
        self.memory = self.sheet = self.former = None
        self.width = self.height = 0

    def __del__(self):
        self.close()


def mask(view):
    """Hide the default places of the chat and the hotbars. Moved chat may still show."""
    height, width = view.shape[:2]
    view[int(.72*height):, :int(.37*width)] = 0
    view[int(.93*height):] = 0


def grey(view):
    import numpy as np
    from PIL import Image
    height, width = view.shape[:2]
    image = Image.frombuffer('RGB', (width, height), np.ascontiguousarray(view).data, 'raw', 'BGRX', 0, 1)
    return np.asarray(image.convert('L'))


def smaller(page, width=1600):
    """A grey picture of the whole window, small enough to be kept for a while."""
    import numpy as np
    from PIL import Image
    if page.shape[1] <= width:
        return page
    return np.asarray(Image.fromarray(page).resize((width, round(page.shape[0]*width/page.shape[1])), Image.Resampling.BILINEAR))


def contrast(view):
    """Any text on any plain background, as dark letters on white at a good size."""
    import numpy as np
    from PIL import Image, ImageOps
    page = ImageOps.autocontrast(Image.fromarray(grey(view)), cutoff=1)
    if np.asarray(page).mean() < 126:
        page = ImageOps.invert(page)
    scale = min(1.75, 2400/max(page.size))
    return np.asarray(page.resize(tuple(round(n*scale) for n in page.size), Image.Resampling.BICUBIC))


def frame(g):
    """A still picture of the game for marking an area by hand."""
    from PIL import Image
    if not g or g != game() or g[3] < 600 or g[4] < 400:
        return None
    camera = Camera()
    try:
        view = camera.grab(*g[1:])
        if game() != g:
            return None
        mask(view)
        return Image.frombytes('RGB', g[3:], view.tobytes(), 'raw', 'BGRX')
    finally:
        camera.close()


def lanes(page, count):
    """Cut a tall page between two lines of text, so that several readers can share it."""
    import numpy as np
    blank = np.flatnonzero((page > 170).all(axis=1))
    cuts = [0]
    for i in range(1, count):
        aim = page.shape[0]*i//count
        if blank.size:
            at = int(blank[np.abs(blank-aim).argmin()])
            if at > cuts[-1]+40 and page.shape[0]-at > 40:
                cuts.append(at)
    return list(zip(cuts, [*cuts[1:], page.shape[0]]))


class Reader:
    """The text reader that is part of Windows. Each reader belongs to one thread."""
    LANES = 3

    def __init__(self):
        from winrt.windows.globalization import Language
        from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter
        import winrt.windows.foundation  # noqa: F401
        import winrt.windows.foundation.collections  # noqa: F401
        self.engines = [OcrEngine.try_create_from_language(Language('en-US')) for _ in range(self.LANES)]
        if None in self.engines:
            raise RuntimeError('Enable English OCR in Windows language settings, then reopen the app.')
        self.bitmap, self.format, self.writer = SoftwareBitmap, BitmapPixelFormat.GRAY8, DataWriter
        self.loop = asyncio.Runner()

    async def scan(self, engine, page):
        import numpy as np
        writer = self.writer()
        writer.write_bytes(np.ascontiguousarray(page).tobytes())
        bitmap = self.bitmap.create_copy_from_buffer(writer.detach_buffer(), self.format, page.shape[1], page.shape[0])
        operation = engine.recognize_async(bitmap)
        try:
            return await asyncio.wait_for(operation, timeout=6)
        except TimeoutError:
            operation.cancel()
            raise TimeoutError('Windows OCR timed out') from None
        finally:
            bitmap.close()
            writer.close()

    def words(self, page, parts=1):
        """Read a grey page with dark text. Returns (word, left, top, right, bottom) rows."""
        import numpy as np
        spans = lanes(page, min(parts, self.LANES)) if parts > 1 else [(0, page.shape[0])]
        edge = 10 if len(spans) > 1 else 0      # The reader misses letters that touch the rim.

        async def read():
            return await asyncio.gather(*[self.scan(engine, np.pad(page[a:b], ((edge, edge), (0, 0)), constant_values=255))
                                          for engine, (a, b) in zip(self.engines, spans)])
        boxes = []
        for result, (top, _) in zip(self.loop.run(read()), spans):
            for line in result.lines:
                parts = [(word.text, word.bounding_rect) for word in line.words]
                if not parts:
                    continue
                # Baselines are sometimes reported as tilted, even on a flat window.
                middle = median(r.y+r.height/2 for _, r in parts)+top-edge
                half = median(r.height for _, r in parts)/2
                boxes += [(text, round(r.x), round(middle-half), round(r.x+r.width), round(middle+half)) for text, r in parts]
        return boxes


@functools.cache
def documents():
    if user is None:
        raise OSError('Only available on Windows.')
    buf = c.create_unicode_buffer(32768)
    if c.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) != 0:
        raise OSError('Windows Documents folder is unavailable.')
    return Path(buf.value) / 'The Lord of the Rings Online'


selected = (None, '')       # The state of the log when it was last read, and the name in it.


def npc():
    """The character selected most recently, if the add-on reports it."""
    global selected
    try:
        file = documents() / 'Script.log'
        state = file.stat()
        if time.time()-state.st_mtime > 240:
            return ''
        mark = state.st_mtime_ns, state.st_size
        if selected[0] != mark:
            name = ''
            with file.open('rb') as f:
                f.seek(max(0, state.st_size-8192))
                data = f.read(8192)
            for line in reversed(data.decode('utf-8', 'replace').splitlines()):
                if '[LVNext]' in line:
                    name = line.split('[LVNext]', 1)[1].strip()[:100]
                    break
            selected = mark, name
        return selected[1]
    except OSError:
        return ''


def addon():
    """How the add-on is doing: missing, silent, or the seconds since it wrote last."""
    try:
        if not (documents()/'Plugins'/'VoiceNext'/'VoiceNext.plugin').is_file():
            return 'missing'
        file = documents()/'Script.log'
        state = file.stat()
        with file.open('rb') as f:
            f.seek(max(0, state.st_size-8192))
            return max(0, round(time.time()-state.st_mtime)) if b'[LVNext]' in f.read(8192) else 'silent'
    except OSError:
        return 'silent'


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
