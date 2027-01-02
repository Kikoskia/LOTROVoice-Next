"""Run the real app end to end against a stand-in game. Nothing of the real game is involved.

On Windows a separate program with a real, moving window plays the game, and the
app reads it off the screen as usual. Elsewhere the window and the text reader are
stood in for as well. It downloads the voices and the quest library when they are
missing and reports how long a player waits for the first word.

    python smoke.py            the whole check
    python smoke.py soak 120   two minutes of hectic play, looking for anything that wears out
"""
from contextlib import suppress
import ctypes
import faulthandler
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

import app
import quest_index
import screen
import stage
import troupe
import vision
import voice
from hotkeys import Hotkeys

HERE = Path(__file__).resolve().parent
ROOT = HERE/'check'
QUESTS = [
    ('Mirabel', 'We should take the long road home. The short one is watched, and I have no wish to meet whoever is watching it.'),
    ('Old Fennick', 'You have come at last! I had almost given up hope. Will you carry this letter to my sister?'),
    ('Mirabel', 'Keep your lantern by the window tonight. If I see it burning, I shall know that you are safe.'),
]
# A hobbit, an elf and an orc, to be listened to.
AUDITIONS = [('Old Nan', 'Come in, come in! The kettle is on, and there is seed cake if my grandsons have left any.'),
             ('Snow Queen + Morwenna', 'The stars were brighter when I was young. Walk softly here, for these trees remember.'),
             ('Azgorath', 'Who goes there? Speak, maggot, or we will see how well you run!')]


class Device:
    """Plays in real time into nothing, and remembers when sound began."""
    def __init__(self, log):
        self.log, self.depth = log, 11
        self.start, self.sent = time.perf_counter(), 0.

    def write(self, pcm):
        now = time.perf_counter()
        if now > self.start+self.sent:      # It ran empty. Silence was heard until now.
            self.start, self.sent = now, 0.
        if any(pcm):
            self.log.append((self.start+self.sent, len(pcm)/48000))     # When this block is heard.
        self.sent += len(pcm)/48000
        ahead = self.start+self.sent-self.depth*.02-time.perf_counter()
        if ahead > 0:
            time.sleep(ahead)

    def close(self):
        pass


class Window:
    """The stand-in game as a program of its own, under the name the app looks for."""
    def __init__(self):
        base = Path(sys._base_executable)
        self.program = base.with_name('lotroclient64.exe')
        shutil.copyfile(base, self.program)
        paths = [p for p in sys.path if p and Path(p).is_dir()]
        self.child = subprocess.Popen([str(self.program), '-u', str(HERE/'fake_game.py')], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, text=True, env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)))
        self.npc = ''
        for _ in range(40):
            screen.user.AllowSetForegroundWindow(0xffffffff)
            self.send(do='front')
            if screen.game():
                break
            time.sleep(.25)
        print('Stand-in game in front:', screen.game())
        assert screen.game(), 'The stand-in game did not come to the front'

    def send(self, **order):
        self.child.stdin.write(json.dumps(order)+'\n')
        self.child.stdin.flush()
        return json.loads(self.child.stdout.readline())['at']

    def quest(self, text, size=17):
        return self.send(do='quest', text=text, size=size)

    def plain(self, name, text):
        return self.send(do='plain', name=name, text=text)

    def clear(self):
        return self.send(do='clear')

    def close(self):
        with suppress(OSError):
            self.child.stdin.close()
        self.child.wait(10)
        with suppress(OSError):
            self.program.unlink()


class Drawing:
    """The same without Windows."""
    def __init__(self):
        from test_watcher import Camera, Reader, Stage
        self.view = Stage()
        self.npc, self.shift = '', 0
        screen.game = lambda: self.view.window
        screen.Camera, screen.Reader = lambda: Camera(self.view), lambda: Reader(self.view)

    def quest(self, text, size=21):
        self.view.quest(text, 'moving', size=size)
        return time.perf_counter()

    def plain(self, name, text):
        image = stage.scenery(self.view.size, 'moving')
        rows = stage.plain(image, name, text)
        self.view.show(image, [], rows)
        return time.perf_counter()

    def clear(self):
        self.shift += 7
        self.view.clear('moving', self.shift)
        return time.perf_counter()

    def close(self):
        pass


def reader():
    """The Windows text reader on a framed quest body."""
    import quest_panel
    from PIL import Image, ImageDraw
    card = Image.new('RGB', (900, 450), '#0b1823')
    draw = ImageDraw.Draw(card)
    draw.text((38, 60), 'Take the northern road.', font=stage.face(26), fill='#c0c0c0')
    draw.text((38, 120), 'Quest notice', font=stage.face(26), fill='yellow')
    panel = quest_panel.Panel((26, 35, 700, 380), (420, 405, 480, 434), 1)
    page = quest_panel.prepare(stage.pixels(card)[35:380, 26:700])
    words = [page.box(panel.body, word) for word in screen.Reader().words(page.pixels)]
    scene, reason = quest_panel.extract(words, card.size, panel)
    assert scene and scene.text == 'Take the northern road.', (scene, reason)
    print('Text reader passed')


def launch():
    """Start the program as a person would, twice. The second copy must step aside."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = dict(os.environ, LOCALAPPDATA=folder)
        root = Path(folder)/'LOTRO Voice Next'
        root.mkdir()
        # Reuse the downloads, so this does not fetch them again.
        shutil.copytree(ROOT/troupe.FOLDER, root/troupe.FOLDER)
        shutil.copyfile(ROOT/quest_index.NAME, root/quest_index.NAME)
        (root/'settings.json').write_text('{"admin": false}')
        first = subprocess.Popen([sys.executable, str(HERE/'app.py')], env=env)
        try:
            time.sleep(7)
            assert first.poll() is None, 'The app closed by itself'
            second = subprocess.run([sys.executable, str(HERE/'app.py')], env=env, timeout=30)
            assert second.returncode == 0 and first.poll() is None
        finally:
            first.terminate()
            first.wait(10)
        log = root/'companion.log'
        assert not log.exists() or not log.read_text('utf-8'), log.read_text('utf-8')
    print('Launch and single instance passed')


def chain(library, steps=3, seed=5):
    """Consecutive lines of one quest from the downloaded library."""
    join = 'FROM steps JOIN lines ON lines.id=steps.line'
    rows = library.ask(f"SELECT quest {join} WHERE npc<>'' AND length(lines.line) BETWEEN 60 AND 420 "
                       'GROUP BY quest HAVING count(*)>=?', (steps,))
    random.Random(seed).shuffle(rows)
    for quest, in rows:
        # Some quests repeat a line word for word. The app says that only once.
        found = list(dict.fromkeys(library.ask(f'SELECT lines.line,npc {join} WHERE quest=? ORDER BY pos', (quest,))))
        good = [(text, npc) for text, npc in found if text.isascii() and '$' not in text and 60 <= len(text) <= 420]
        if len(good) == len(found) >= steps and all(library.match(text).line for text, _ in good[:steps]):
            return good[:steps]
    raise AssertionError('The quest library has no such quest')


def audition():
    """A few characters as files, for whoever wants to hear what this copy makes."""
    from ensemble import NAMES
    from performance import perform, speakable
    engine, folder = voice.Engine(ROOT), HERE/'auditions'
    folder.mkdir(exist_ok=True)
    for name, text in AUDITIONS:
        sid = NAMES.index(name)
        engine.warm(sid)
        line = perform(text)[0][0]
        pcm = engine.speech(speakable(line.text), sid, line.tempo, line.level, line.energy, line.rest)
        assert 1 < len(pcm)/48000 < 20, (name, len(pcm)/48000)
        voice.write_pcm(folder/f'{name}.wav', pcm)
    engine.shelf.flush()
    print('Voices passed')


def threads_and_memory():
    if not screen.WINDOWS:
        import resource
        return threading.active_count(), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024, time.process_time()

    class Counters(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_uint32), ('faults', ctypes.c_uint32), *[(f'n{i}', ctypes.c_size_t) for i in range(9)]]
    c = Counters(ctypes.sizeof(Counters))
    k = ctypes.WinDLL('kernel32')
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.K32GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(c), c.cb)
    return threading.active_count(), c.n8 >> 20 or c.n1 >> 20, time.process_time()


class Play:
    """The app and the stand-in game, side by side."""
    def __init__(self, folder=ROOT, sink=None):
        self.qt = app.application(['check'])
        self.log, self.notes = [], []
        self.core, self.window = app.build(folder, sink or (lambda: Device(self.log)))
        self.window.show()
        self.game = None
        self.begun = {}         # Request, and how much had been written to the device when it began.
        tell = self.core.narrator.notify

        def notify(kind, value=None):
            if kind == 'line':
                self.begun.setdefault(value[0].id, (len(self.log), time.perf_counter()))
            tell(kind, value)
        self.core.narrator.notify = notify

    def pump(self, until, seconds, what):
        end = time.monotonic()+seconds
        faulthandler.dump_traceback_later(seconds+40, exit=True)        # Should anything ever block, show where.
        while not until():
            self.qt.processEvents()
            time.sleep(.002)
            watcher = self.core.watcher
            assert time.monotonic() < end, (what, self.core.status(), watcher.detail, watcher.problem, screen.game())
        faulthandler.dump_traceback_later(60, exit=True)

    def rest(self, seconds):
        self.pump(lambda end=time.monotonic()+seconds: time.monotonic() > end, seconds+2, 'a moment')

    def start(self, game):
        self.game = game
        patch.object(screen, 'npc', lambda: self.game.npc).start()

    def hear(self, opened, text, seconds=30):
        """Wait for the first sound of this text. Returns how long it took since it was on screen."""
        core = self.core
        self.pump(lambda: (now := core.current) and now.text[:30] == text[:30] and self.begun[now.id][1] > opened,
                  seconds, 'speech')
        first = self.begun[core.current.id][0]
        self.pump(lambda: len(self.log) > first, 5, 'sound')
        return self.log[first][0]-opened

    def silence(self):
        self.pump(lambda: not self.core.current and not self.core.narrator.busy, 90, 'the end of the line')

    def close(self):
        if self.game:
            self.game.close()
        self.window.leaving = True
        self.window.close()
        self.core.close()
        patch.stopall()


def press_button(play):
    """The button on the quest window: at its place, works with the mouse, and the game keeps the keyboard."""
    core, button = play.core, play.window.overlay
    play.silence()
    core.set('ask', True)                   # Nothing is read by itself, so everything depends on the button.
    play.game.quest(QUESTS[0][1])
    play.pump(button.isVisible, 5, 'the button')
    play.rest(.6)
    left, top, right, bottom = core.quest
    if screen.WINDOWS:
        rect = (ctypes.c_long*4)()
        assert screen.user.GetWindowRect(ctypes.c_void_p(int(button.winId())), ctypes.byref(rect))
        place = tuple(rect)
    else:
        place = button.x(), button.y(), button.x()+button.width(), button.y()+button.height()
    assert left < place[0] and place[2] < left+.1*(right-left) and top < place[1] < place[3] < bottom, (place, core.quest)
    game = screen.game()
    assert game, 'The button took the game from the front'

    camera = screen.Camera() if screen.WINDOWS else None     # Its pictures live only as long as it does.

    def visible():
        """Its gold is really on the screen. That a window exists and reacts does not say so."""
        view = camera.grab(place[0], place[1], place[2]-place[0], place[3]-place[1]).astype(int)
        return ((view[:, :, 2] > 170) & (view[:, :, 1] > 130) & (view[:, :, 0] < 170) & (view[:, :, 2]-view[:, :, 0] > 50)).mean()
    if screen.WINDOWS:
        assert visible() > .03, f'The button cannot be seen: {button.describe()}'
        print('The button is on the screen:', button.describe())
        screen.user.SetWindowPos(ctypes.c_void_p(game[0]), ctypes.c_void_p(-1), 0, 0, 0, 0, 0x13)   # The game pushes itself in front.
        play.pump(lambda: visible() > .03, 4, 'the button to come back on top')
        print('And after the game went in front of it:', button.describe())
        screen.user.SetWindowPos(ctypes.c_void_p(game[0]), ctypes.c_void_p(-2), 0, 0, 0, 0, 0x13)

    def click():
        if screen.WINDOWS:
            screen.user.SetCursorPos((place[0]+place[2])//2, (place[1]+place[3])//2)
            play.rest(.15)
            screen.user.mouse_event(2, 0, 0, 0, 0)
            screen.user.mouse_event(4, 0, 0, 0, 0)
        else:
            button.press()
    pressed = time.perf_counter()
    click()
    print(f'From the button to the voice: {1000*play.hear(pressed, QUESTS[0][1], 15):.0f} ms')
    play.rest(.4)
    click()
    play.pump(lambda: not core.current and not core.narrator.busy, 5, 'quiet after the button')
    assert screen.game() == game, 'The button took the game from the front'
    play.game.clear()
    play.pump(lambda: not button.isVisible(), 5, 'the button to leave')
    core.set('ask', False)
    print('Button on the quest window passed')


def head_start(play):
    """How a quest begins is settled while it waits for the button. Every other one without that, to see what it is worth."""
    core, engine = play.core, play.core.engine
    play.silence()
    core.set('ask', True)
    prepare, opening, used, waits = core.narrator.prepare, engine.opening, [], {True: [], False: []}

    def watched(key, *what):
        used.append(bool(engine.early) and engine.early[0] == key)
        return opening(key, *what)
    engine.opening = watched
    for n, (text, _) in enumerate(line for seed in (11, 12) for line in chain(core.library, seed=seed)):
        ahead = n % 2 == 0
        core.narrator.prepare = prepare if ahead else lambda request: None
        used.clear()
        play.game.quest(text)
        play.pump(lambda: core.pending and core.pending[0].text[:30] == text[:30], 6, 'the quest to wait')
        play.rest(1.)
        pressed = time.perf_counter()
        core.press()
        waits[ahead].append(play.hear(pressed, text))
        assert used[0] == ahead, (text, used)
        core.stop()
        play.game.clear()
        play.rest(.7)
    core.narrator.prepare, engine.opening = prepare, opening
    core.set('ask', False)
    for ahead, found in waits.items():
        print(f'From the button to the voice, {"prepared" if ahead else "not prepared"}: {" ".join(f"{1000*w:.0f}" for w in found)} ms, '
              f'median {1000*statistics.median(found):.0f} ms')
    assert statistics.median(waits[True]) < min(.25, statistics.median(waits[False]))


def check():
    for leftover in ('speech', 'settings.json', 'learning'):
        path = ROOT/leftover
        shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
    play = Play()
    core, pump = play.core, play.pump
    if screen.WINDOWS:
        reader()
    shots = HERE/'shots'
    shots.mkdir(exist_ok=True)

    def shot(name):
        play.rest(.3)
        play.window.grab().save(str(shots/(name+'.png')))

    start = time.perf_counter()
    core.start()
    keys = Hotkeys(core.prefs['shortcuts'], lambda kind, value: play.notes.append((kind, value))).start()
    pump(lambda: core.step, 5, 'setup')
    shot('1-setup')
    pump(lambda: core.voices_ready, 420, 'voices')
    print(f'Ready without any input after {time.perf_counter()-start:.1f} s')
    pump(lambda: core.library.ready and core.step is None, 240, 'quest library')
    print(f'Quest library added after {time.perf_counter()-start:.1f} s')
    play.start(Window() if screen.WINDOWS else Drawing())
    pump(lambda: core.status()[0] == 'listening', 10, 'listening')
    shot('2-listening')

    def listen(text, opened):
        wait = play.hear(opened, text)
        assert core.current.text == text or core.current.text.split()[:6] == text.split()[:6], core.current.text
        return wait
    waits = {}
    for i, (name, text) in enumerate(QUESTS):
        play.silence()
        play.log.clear()
        play.begun.clear()
        play.game.npc = name
        opened = play.game.plain(name, text) if i == 1 else play.game.quest(text, 17+2*i)
        wait = listen(text, opened)
        assert core.current.name == name, core.current
        waits.setdefault('another skin' if i == 1 else 'an unknown line', []).append(wait)
        if i == 0:
            pump(lambda: len(play.log) > 20, 10, 'speaking')
            shot('3-speaking')
        play.silence()
        gaps = [b[0]-a[0]-a[1] for a, b in zip(play.log, play.log[1:])]
        print(f'{name}: first word after {wait:.3f} s, longest silence {max(gaps):.2f} s')
        assert max(gaps) < 2
        play.game.clear()
        play.rest(.8)
    # The last one once more. It is finished by now, so it only has to be played.
    play.rest(1.2)          # Any sooner, and it would count as the same window that was hidden for a moment.
    waits['a quest heard before'] = [listen(text, play.game.quest(text, 17+2*i))]
    core.stop()
    play.game.clear()
    play.rest(.8)
    press_button(play)
    head_start(play)
    # Lines of real quests, one after the other, as in play.
    play.game.npc = ''
    for n, (text, npc) in enumerate(line for seed in (5, 6, 7) for line in chain(core.library, seed=seed)):
        wait = listen(text, play.game.quest(text))
        assert core.current.name == npc, (core.current.name, npc)
        waits.setdefault('interrupting another' if n % 3 == 1 else 'a line of a real quest', []).append(wait)
        if n % 3:
            core.stop()
        play.rest(.3)
        play.game.clear()
        play.rest(.4)
    core.stop()
    for kind, found in waits.items():
        print(f'From window to voice, {kind}: {" ".join(f"{1000*w:.0f}" for w in found)} ms, median {1000*statistics.median(found):.0f} ms')
    assert waits['a quest heard before'][0] < .5
    assert statistics.median(waits['a line of a real quest']) < 1.5
    print('Last look:', core.watcher.detail)
    play.window.open_character('Old Fennick')
    shot('4-characters')
    play.window.go(2)
    shot('5-settings')
    if screen.WINDOWS:
        assert play.notes and play.notes[0][0] == 'keys'
        print('Shortcuts registered. Already taken on this computer:', play.notes[0][1] or 'none')
    keys.close()
    play.close()
    print('Interface passed')
    faulthandler.cancel_dump_traceback_later()
    launch()
    audition()


def soak(seconds):
    """Quests opening, closing and following each other faster than anyone could listen."""
    play = Play()
    core = play.core
    core.start()
    play.pump(lambda: core.voices_ready and core.library.ready and core.step is None, 400, 'setup')
    play.start(Window() if screen.WINDOWS else Drawing())
    play.pump(lambda: core.status()[0] == 'listening', 10, 'listening')
    picker = random.Random(3)
    texts = [t for t, in core.library.ask("SELECT line FROM lines WHERE length(line) BETWEEN 60 AND 380 AND line NOT LIKE '%$%' "
                                          "ORDER BY id LIMIT 4000") if t.isascii()]
    picker.shuffle(texts)
    play.rest(3)
    before, began, shown, slow = threads_and_memory(), time.monotonic(), 0, []
    while time.monotonic()-began < seconds:
        text = texts[shown]
        shown += 1
        opened = play.game.quest(text)
        newest = core.history[0].id if core.history else 0
        play.pump(lambda: core.history and core.history[0].id != newest, 6, f'quest {shown}')
        slow.append(time.perf_counter()-opened)
        seen = core.history[0].text
        assert vision.echoes(seen, text) or quest_index.words(text)[-3:] == quest_index.words(seen)[-3:], (seen, text)
        play.rest(picker.choice((.05, .2, .6, 1.5)))
        if picker.random() < .4:
            play.game.clear()
            play.rest(picker.choice((.1, .7)))
        if picker.random() < .1:
            core.stop()
        if picker.random() < .1:
            core.hold()
    after = threads_and_memory()
    took = time.monotonic()-began
    print(f'{shown} quests in {took:.0f} s, none missed. Recognised after a median of {1000*statistics.median(slow):.0f} ms, '
          f'at worst {1000*max(slow):.0f} ms')
    print(f'Threads {before[0]} -> {after[0]}, memory {before[1]} -> {after[1]} MB, '
          f'{100*(after[2]-before[2])/took:.0f}% of one core while speaking all the time')
    play.game.clear()
    core.stop()
    play.pump(lambda: not core.narrator.busy, 20, 'the voice to fall silent')
    idle = time.process_time(), time.monotonic()
    play.rest(6)
    print(f'{100*(time.process_time()-idle[0])/(time.monotonic()-idle[1]):.0f}% of one core while watching')
    assert after[0] <= before[0]+3
    play.close()
    faulthandler.cancel_dump_traceback_later()


if __name__ == '__main__':
    soak(int(sys.argv[2]) if len(sys.argv) > 2 else 60) if 'soak' in sys.argv else check()
