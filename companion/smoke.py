"""Run the real app end to end against a drawn quest window. Nothing is captured.

On Windows this uses the actual text reader, voices, shortcuts and interface. It
downloads the voices when they are missing, then reports how long a player waits.
"""
import asyncio
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

import app
import quest_index
import screen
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


class Device:
    """Plays in real time into nothing, and remembers when sound began."""
    def __init__(self, log):
        self.log, self.start, self.sent = log, time.perf_counter(), 0.

    def write(self, pcm):
        if any(pcm):
            self.log.append((time.perf_counter(), len(pcm)/48000))
        self.sent += len(pcm)/48000
        ahead = self.start+self.sent-.2-time.perf_counter()
        if ahead > 0:
            time.sleep(ahead)
        elif ahead < -.2:
            self.start = time.perf_counter()-self.sent

    def close(self):
        pass


def face(size, bold=False):
    for name in ('arialbd.ttf' if bold else 'arial.ttf', 'DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def quest(name, text, framed=False):
    """The landmarks of a quest offer, drawn from scratch. Framed adds the standard window."""
    image = Image.new('RGBA', (1600, 1000), '#605540' if framed else '#161e27')
    draw = ImageDraw.Draw(image)
    font = face(21)
    lines, line = [], ''
    for word in text.split():
        if draw.textlength(line+' '+word, font=font) > 400:
            lines.append(line)
            line = word
        else:
            line = (line+' '+word).strip()
    lines.append(line)
    if framed:
        for left, top, right, bottom, colour in (
                (60, 80, 1060, 805, '#aaaaaa'), (63, 83, 1057, 802, '#091525'), (180, 70, 910, 82, '#171795'),
                (76, 124, 1040, 126, '#343434'), (716, 126, 717, 762, '#343434'), (728, 126, 729, 762, '#343434'),
                (516, 774, 604, 786, '#1717aa')):
            draw.rectangle((left, top, right, bottom), fill=colour)
        for i, row in enumerate(lines):
            draw.text((120, 170+30*i), row, font=font, fill='#c8c8c8')
        return image
    for i, row in enumerate(lines):
        draw.text((270, 193+30*i), row, font=font, fill='white')
    for x, y, words in ((270, 120, 'Quest Level: 12'), (270, 155, 'NPC: '+name), (730, 185, 'Next Objective'),
                        (730, 234, 'Find the old watchtower'), (730, 320, 'Rewards'), (540, 700, 'Accept'),
                        (730, 700, 'Decline')):
        draw.text((x, y), words, font=font, fill='white')
    return image


def reader():
    """The Windows text reader on a line of plain text and on a framed quest body."""
    import quest_panel
    image = Image.new('RGBA', (1100, 160), 'white')
    ImageDraw.Draw(image).text((30, 35), 'The road is clear ahead.', fill='black', font=face(56))
    assert 'road' in asyncio.run(screen.recognize(image)).lower()
    card = Image.new('RGBA', (900, 450), '#0b1823')
    draw = ImageDraw.Draw(card)
    draw.text((38, 60), 'Take the northern road.', font=face(26), fill='#c0c0c0')
    draw.text((38, 120), 'Quest notice', font=face(26), fill='yellow')
    panel = quest_panel.Panel((26, 35, 700, 380), (420, 405, 480, 434), 1)
    page = quest_panel.prepare(card, panel)
    scene, reason = quest_panel.extract(asyncio.run(screen.recognize(page, True)), card.size, panel, page.size)
    assert scene and scene.category == 'quest' and 'road' in scene.text.lower(), reason
    assert 'notice' not in scene.text.lower()
    print('Text reader passed')


def launch():
    """Start the program as a person would, twice. The second copy must step aside."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = dict(os.environ, LOCALAPPDATA=folder, XDG_DATA_HOME=folder)
        root = Path(folder)/'LOTRO Voice Next'
        root.mkdir()
        # Reuse the voices, so this does not download them again.
        shutil.copytree(ROOT/voice.PACK, root/voice.PACK)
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


def main():
    shutil.rmtree(ROOT/'audio', ignore_errors=True)
    for leftover in ('settings.json', 'learning'):
        path = ROOT/leftover
        shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
    qt = app.application(['check'])
    if screen.WINDOWS:
        reader()
    log, notes = [], []
    companion, window = app.build(ROOT, lambda: Device(log))
    window.show()

    def pump(until, seconds, what):
        end = time.monotonic()+seconds
        while not until():
            qt.processEvents()
            time.sleep(.003)
            assert time.monotonic() < end, (what, companion.status(), companion.watcher.detail, companion.watcher.problem)

    shots = HERE/'shots'
    shots.mkdir(exist_ok=True)
    def shot(name):
        pump(lambda end=time.monotonic()+.3: time.monotonic() > end, 2, name)
        window.grab().save(str(shots/(name+'.png')))

    target = ['']
    game, view = (1, 0, 0, 1600, 1000), [Image.new('RGBA', (1600, 1000), '#161e27')]
    with patch.object(screen, 'game', lambda: game), patch.object(screen, 'frame', lambda _: view[0].copy()), \
            patch.object(screen, 'npc', lambda: target[0]):
        start = time.perf_counter()
        companion.start()
        keys = Hotkeys(companion.prefs['shortcuts'], lambda kind, value: notes.append((kind, value))).start()
        pump(lambda: companion.step, 5, 'setup')
        shot('1-setup')
        pump(lambda: companion.voices_ready, 420, 'voices')
        print(f'Ready without any input after {time.perf_counter()-start:.1f} s')
        pump(lambda: quest_index.complete(companion.watcher.db) and companion.step is None, 240, 'quest library')
        print(f'Quest library added after {time.perf_counter()-start:.1f} s')
        pump(lambda: companion.status()[0] == 'listening', 10, 'listening')
        shot('2-listening')
        waits = []
        for i, (name, text) in enumerate(QUESTS):
            log.clear()
            # The last one is framed. There the add-on supplies the name.
            view[0], target[0] = quest(name, text, i == 2), name if i == 2 else ''
            opened = time.perf_counter()
            pump(lambda: log and companion.current, 30, 'speech')
            waits.append(log[0][0]-opened)
            if companion.current.name != name:
                print('The reader saw:', *vision.rows(asyncio.run(screen.recognize(view[0], True))), sep='\n  ')
                raise AssertionError(f'Expected {name}, heard {companion.current}')
            assert companion.current.text.split()[:4] == text.split()[:4], companion.current.text
            if i == 0:
                pump(lambda: len(log) > 20, 10, 'speaking')
                shot('3-speaking')
            pump(lambda: not companion.current, 60, 'the end of the line')
            sound = [(a, length) for a, length in log]
            gaps = [b[0]-a[0]-a[1] for a, b in zip(sound, sound[1:])]
            print(f'{name}: first word after {waits[-1]:.2f} s, longest silence {max(gaps):.2f} s')
            assert max(gaps) < 2
            view[0] = Image.new('RGBA', (1600, 1000), '#161e27')
            pump(lambda end=time.monotonic()+1.5: time.monotonic() > end, 3, 'the quest closing')
        print(f'Median wait from quest to voice {statistics.median(waits):.2f} s')
        assert companion.character('Mirabel')['sid'] == [r for r in companion.history if r.name == 'Mirabel'][-1].sid
        window.open_character('Old Fennick')
        shot('4-characters')
        window.go(2)
        shot('5-settings')
        if screen.WINDOWS:
            assert notes and notes[0][0] == 'keys'
            print('Shortcuts registered. Already taken on this computer:', notes[0][1] or 'none')
        keys.close()
    window.leaving = True
    window.close()
    companion.close()
    print('Interface passed')
    launch()
    voice.audition(ROOT, HERE/'auditions')
    print('Voices passed')


if __name__ == '__main__':
    main()
