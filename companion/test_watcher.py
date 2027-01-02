"""The watcher in front of a drawn game: what it reads, what it leaves alone and how it recovers."""
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

try:
    import numpy as np
    import PIL  # noqa: F401
except ImportError:
    np = None
import screen
from test_audio import wait

FIRST = 'We should take the long road home. The short one is watched, and I have no wish to meet whoever is watching it.'
SECOND = 'Bring these letters to the miller before the sun goes down. He will know what they mean and what is to be done.'
LONG = ('The river rose in the night and took the lower bridge with it. Nobody was hurt, but the carts from the south '
        'cannot reach us now, and our stores will last another week at most. I have sent riders to every farm on this '
        'side of the water. They came back with more questions than flour. So I must ask you to go the long way round, '
        'past the old mill and over the ridge, and to tell my cousin that we need whatever can be spared.')


class Stage:
    """The screen. Changing `image` is what the game would do."""
    size = 1600, 1000

    def __init__(self):
        import stage
        self.stage = stage
        self.window = (7, 0, 0, *self.size)
        self.looks = self.reads = self.whole = 0
        self.hang = None
        self.clear()

    def clear(self, kind='plain', shift=0):
        self.show(self.stage.scenery(self.size, kind, shift), [])

    def show(self, image, lines, rows=()):
        self.pixels, self.lines, self.rows = self.stage.pixels(image), lines, rows

    def quest(self, text, kind='plain', cover=None, **options):
        image = self.stage.scenery(self.size, kind)
        lines = self.stage.quest(image, text, **options)
        if cover:
            self.stage.tooltip(image, *cover)
        self.show(image, lines)


class Camera:
    def __init__(self, view):
        self.view = view

    def grab(self, x, y, width, height):
        if self.view.hang:
            self.view.hang.wait(20)
        self.view.looks += 1
        return self.view.pixels[y:y+height, x:x+width].copy()


class Reader:
    """Returns the drawn words at the places where the page really has lettering."""
    def __init__(self, view):
        self.view = view

    def words(self, page, parts=1):
        from quest_panel import runs
        self.view.reads += 1
        if page.shape == self.view.size[::-1]:
            self.view.whole += 1
            found = [(x, y, 24, words) for x, y, words in self.view.rows]
        else:
            found = [(12, a, b-a, words) for (a, b), words in
                     zip(runs((page < 128).any(axis=1), 5), self.view.lines)]
        boxes = []
        for x, y, height, words in found:
            for word in words.split():
                boxes.append((word, x, y, x+11*len(word), y+height))
                x += 11*len(word)+6
        return boxes


class Base(unittest.TestCase):
    def setUp(self):
        import quest_index
        import watcher
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.view, self.events, self.times = Stage(), [], []
        for name, value in (('game', lambda: self.view.window), ('npc', lambda: self.npc),
                            ('Camera', lambda: Camera(self.view)), ('Reader', lambda: Reader(self.view))):
            p = patch.object(screen, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.npc = 'Mirabel'
        self.watcher = watcher.Watcher(Path(temp.name), self.hear, quest_index.Library(Path(temp.name)))
        self.addCleanup(self.watcher.close)
        self.watcher.start()
        self.watcher.set_active(True)

    def hear(self, kind, value):
        self.events.append((kind, value))
        self.times.append(time.monotonic())

    @property
    def said(self):
        return [value[0] for kind, value in self.events if kind == 'dialogue']

    def expect(self, count, seconds=2):
        self.assertTrue(wait(lambda: len(self.said) >= count, seconds), (self.said, self.watcher.detail))
        time.sleep(.25)
        self.assertEqual(len(self.said), count, self.said)


@unittest.skipUnless(np, 'Run with the app dependencies')
class Quests(Base):
    def test_a_quest_is_read_once_and_quickly(self):
        wait(lambda: self.view.looks > 3)
        opened = time.monotonic()
        self.view.quest(FIRST)
        self.expect(1)
        self.assertEqual(self.said, [FIRST])
        spoken = self.times[[k for k, _ in self.events].index('dialogue')]
        self.assertLess(spoken-opened, .35)
        kinds = [k for k, _ in self.events]
        self.assertLess(kinds.index('sighted'), kinds.index('dialogue'))
        reads = self.view.reads
        time.sleep(.5)
        self.assertEqual(self.view.reads, reads)        # An open quest costs no further reading.

    def test_the_place_of_the_window_is_reported(self):
        places = lambda: [value for kind, value in self.events if kind == 'quest']
        self.view.quest(FIRST)
        self.expect(1)
        self.assertEqual(len(places()), 1)
        for a, b in zip(places()[0], (60, 69, 1060, 791)):
            self.assertAlmostEqual(a, b, delta=8)
        self.view.quest(FIRST, at=(300, 120))
        self.assertTrue(wait(lambda: places()[-1] and abs(places()[-1][0]-300) < 5, .3))      # Dragged elsewhere.
        self.view.clear()
        self.assertTrue(wait(lambda: places()[-1] is None))
        self.view.quest(FIRST)
        self.assertTrue(wait(lambda: places()[-1]))
        self.view.window = None             # Another program comes to the front.
        self.assertTrue(wait(lambda: places()[-1] is None))

    def test_the_next_quest_follows_at_once(self):
        self.view.quest(FIRST)
        self.expect(1)
        self.view.quest(SECOND)
        self.expect(2)
        self.assertEqual(self.said[1], SECOND)
        self.assertLessEqual(self.view.whole, 1)        # Only the look around at the start.

    def test_blue_sky_behind_the_window(self):
        self.view.clear('sky')
        time.sleep(.2)
        self.view.quest(FIRST, 'sky', at=(300, 120))
        self.expect(1)
        self.assertEqual(self.said, [FIRST])
        self.assertIn('Single button', self.watcher.detail)

    def test_hovering_over_things_never_repeats_a_quest(self):
        self.view.quest(FIRST)
        self.expect(1)
        with patch.object(self.watcher.heard, 'KEEP', 1.):
            # Over the lower lines, then over the frame so that it is not recognised at all.
            self.view.quest(FIRST, cover=(140, 222, 560, 400))
            time.sleep(1.2)
            self.view.quest(FIRST, cover=(20, 40, 700, 320))
            time.sleep(.5)
            self.view.quest(FIRST)
            self.expect(1)

    def test_two_quests_may_begin_with_the_same_words(self):
        same = 'The captain of the watch has sent word that every able hand is needed at the gate. '
        self.view.quest(same+'Bring rope and as many lanterns as you are able to carry, for the night will be a long one.')
        self.expect(1)
        self.view.quest(same+'The bridge is down! Find the mason who lives by the well, and do not let him tell you that it can wait.')
        self.expect(2)

    def test_the_same_greeting_from_two_people(self):
        self.npc = 'Tom Reed'
        self.view.quest(FIRST)
        self.expect(1)
        self.npc = 'Somebody Else'          # Another target, while the quest stays open.
        self.view.quest(FIRST, cover=(140, 222, 560, 400))
        time.sleep(.2)
        self.view.quest(FIRST)
        self.expect(1)
        self.npc = 'Tom Reed'
        self.view.clear()
        time.sleep(.9)
        self.view.quest(FIRST)              # The same person again.
        self.expect(1)
        self.view.clear()
        time.sleep(.9)
        self.npc = 'Aldith Greenway'
        self.view.quest(FIRST)
        self.expect(2)

    def test_opening_it_once_more_reads_it_again(self):
        self.view.quest(FIRST)
        self.expect(1)
        for count in (2, 3):                # However soon and however often.
            self.view.clear()
            time.sleep(2)
            self.view.quest(FIRST)
            self.expect(count)
        self.view.quest(FIRST, cover=(20, 120, 700, 320))       # Something large lies over it for a while.
        time.sleep(2)
        self.view.quest(FIRST)
        self.expect(3)
        game, self.view.window = self.view.window, None         # Away from the game and back.
        time.sleep(2)
        self.view.window = game
        self.expect(3)

    def test_closing_and_opening_again_much_later(self):
        self.view.quest(FIRST)
        self.expect(1)
        with patch.object(self.watcher.heard, 'KEEP', .6):
            self.view.clear()
            time.sleep(1)
            self.view.quest(FIRST)
            self.expect(2)

    def test_scrolling_reads_on_without_repeating(self):
        self.npc = ''
        self.view.quest(LONG, rows=6)
        self.expect(1)
        self.view.quest(LONG, skip=3, rows=6)
        self.expect(2)
        self.view.quest(LONG, skip=5, rows=9)
        self.expect(2)
        self.view.quest(LONG, rows=6)           # And back up again.
        self.expect(2)
        self.assertEqual(' '.join(self.said), LONG)

    def test_half_drawn_text_is_not_spoken(self):
        settled = quest_settles(self)
        self.assertEqual(settled, [FIRST])

    def test_a_request_reads_again(self):
        self.view.quest(FIRST)
        self.expect(1)
        self.watcher.ask('read')
        self.expect(2)

    def test_another_skin_is_found_by_its_words(self):
        image = self.view.stage.scenery(self.view.size)
        rows = self.view.stage.plain(image, 'Old Fennick', FIRST)
        self.view.show(image, [], rows)
        self.expect(1)
        self.assertEqual(self.said, [FIRST])
        self.assertEqual(self.events[-1][1][1], 'Old Fennick')


def quest_settles(case):
    """The text appears while it is being read. Only the whole of it may be spoken."""
    import watcher as module
    view, real = case.view, module.quest_panel.extract
    view.quest(FIRST, rows=1)

    def extract(*args, **options):
        found = real(*args, **options)
        view.quest(FIRST)
        return found
    with patch.object(module.quest_panel, 'extract', extract):
        case.expect(1)
    return case.said


@unittest.skipUnless(np, 'Run with the app dependencies')
class Endurance(Base):
    def test_running_around_costs_little(self):
        self.view.clear('moving')
        world = self.view.pixels
        time.sleep(.3)
        self.view.whole, frames, start = 0, 0, time.monotonic()
        while time.monotonic()-start < 2.2:
            frames += 1
            self.view.pixels = np.roll(world, 7*frames, axis=1)
            time.sleep(.008)
        self.assertLessEqual(self.view.whole, 2)        # Not several times a second.
        self.view.quest(FIRST, 'moving')
        self.expect(1)

    def test_a_stuck_look_is_replaced_every_time(self):
        import watcher as module
        with patch.object(module, 'STALL', .05):
            for n in range(6):
                hang = self.view.hang = threading.Event()
                time.sleep(.2)
                self.view.hang = None
                self.watcher.check()
                self.addCleanup(hang.set)
        self.assertEqual(self.watcher.serial, 7)
        self.view.quest(FIRST)
        self.expect(1)

    def test_errors_pass(self):
        with patch.object(screen, 'mask', side_effect=OSError('driver restarted')):
            self.assertTrue(wait(lambda: self.watcher.state == 'problem', 4))
        self.view.quest(FIRST)
        self.expect(1, 4)
        self.assertEqual(self.watcher.state, 'watching')

    def test_looking_away_and_back(self):
        self.view.quest(FIRST)
        self.expect(1)
        self.view.window = None
        self.assertTrue(wait(lambda: self.watcher.state == 'waiting'))
        self.view.window = (7, 300, 80, 1200, 900)
        self.assertTrue(wait(lambda: self.watcher.state == 'watching'))
        self.view.window = (7, 0, 0, 1600, 1000)
        self.expect(1)

    def test_a_black_picture_is_explained(self):
        import watcher as module
        clock = [time.monotonic()]
        with patch.object(module.time, 'monotonic', lambda: clock[0]):
            self.view.pixels[:] = 0
            for _ in range(20):
                clock[0] += 1
                self.watcher.beat = clock[0]
                time.sleep(.03)
            self.assertEqual(self.watcher.state, 'problem')
            self.assertIn('windowed', self.watcher.detail)

    def test_a_marked_area_is_read_only_when_it_changes(self):
        self.watcher.region = [.05, .15, .5, .75]
        self.view.quest(FIRST)
        self.expect(1)
        reads = self.view.reads
        time.sleep(.5)
        self.assertEqual(self.view.reads, reads)
        self.view.quest(SECOND)
        self.expect(2)


if __name__ == '__main__':
    unittest.main()
