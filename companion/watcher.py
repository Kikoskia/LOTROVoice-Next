"""Watches the game for quest dialogue. No interface code and no speech code here.

One thread looks at the screen many times a second. Nearly every look costs a few
milliseconds and ends with 'nothing new'. When a quest window appears it is read
once, and a second picture proves that the text had settled. It reports three
things: a dialogue that looks likely (sighted), a confirmed one (dialogue), and
its own state for the status line.
"""
from collections import deque
from dataclasses import dataclass
import threading
import time
from zlib import crc32

from dialogue import clean, speaker_name
from health import Monitor
import quest_index
import quest_panel
import screen
import vision

STALL = 12          # Seconds after which a look at the screen counts as stuck.
AGAIN = 1.5         # Seconds after which a quest window that comes back was opened anew.
MARGIN = 24         # Pixels around the place where the last quest window was.
RETURN = 10         # Seconds the game may take to draw everything again when somebody comes back to it.
KEPT = 8            # Readings that are remembered for a report.


@dataclass(eq=False)
class Reading:
    """What was seen at one moment and what came of it. Kept in memory only, unless the user saves it."""
    at: float
    what: str           # The decision.
    read: str           # The words as they were recognised.
    text: str           # What they mean for the voice, or nothing.
    npc: str
    line: int
    place: tuple        # The quest window inside the game window, or None when none was found.
    size: tuple         # Of the game window.
    picture: object     # The pane in colour, or the whole window in grey, or None.


@dataclass(eq=False)
class Told:
    """What the quest window that is open now has said."""
    title: object       # A picture of its title, see quest_panel.heading.
    letters: float
    text: str
    words: set


class Watcher:
    def __init__(self, root, notify, library):
        self.notify, self.library = notify, library
        self.path = root/'learning'/'layouts-v2.json'
        self.monitor = Monitor(self.path.parent)
        self.learning = True
        self.region = self.name_region = None
        self.active = False
        self.closed = False
        self.state = ''
        self.detail = 'No scan yet'
        self.problem = ''
        self.window = None
        self.running = False        # LOTRO has a window, though perhaps not in front.
        self.search_next = 0.
        self.recent = deque(maxlen=KEPT)    # The last readings, for a report.
        self.spot = None            # Where quest windows open and their title bar, as parts of the game window.
        self.asked = deque()
        self.wake = threading.Condition()
        self.serial = 0
        self.mine = threading.local()       # What belongs to one thread: its number, camera and reader.
        self.beat = time.monotonic()
        self.heard = vision.Heard()
        self.away = self.back = 0.  # Since when the game is not in front, and when it came back with a quest still open.
        self.reset()
        self.load()

    def load(self):
        self.memory = None
        try:
            previous = self.path.with_name('layouts-v1.json')
            if not self.path.exists() and previous.is_file():
                migrated = vision.Memory(previous)
                migrated.path = self.path
                migrated.commit(migrated.items)
            self.memory = vision.Memory(self.path)
        except (OSError, ValueError, RecursionError):
            self.problem = 'Saved layouts could not be opened. Clear them in Settings to start fresh.'

    def reset(self):
        """The game window is new or has moved. What was read stays remembered."""
        self.motion = vision.Motion()
        self.page = self.read = None    # The quest page seen last, and the one read last.
        self.quest = None               # What that page said.
        self.title = None               # Of the quest that was read last, a picture as well.
        self.told = None                # Of the window that is open: its title, the height of its letters, and the text so far.
        self.glance = self.last = None  # The last look, and the last reading outside of quest windows.
        self.open = False               # A quest window is in view now.
        self.visible = 0.               # When one was last in view.
        self.framed = False             # The last dialogue stood in the usual window, so that closing it is noticed.
        self.shown = None               # Where it stands on screen, as last reported.
        self.missing = 0.               # Since when the game has shown none, while it was in front.
        self.foot = None                # Where the buttons of the last quest window were, inside the game window.
        self.reopened = False           # It was closed for a moment, so whoever opens it wants to hear it.
        self.opened = False             # It was closed before, so that someone else may be speaking now.
        self.whole = self.reading = 0.  # When the whole window is due for a look, and for reading.
        self.spoke = False              # The last reading of the whole window held dialogue.
        self.last_save = 0.
        self.dark = None
        self.delay = .05

    # Called from any thread.
    def start(self):
        self.serial += 1
        self.beat = time.monotonic()
        threading.Thread(target=self.run, args=(self.serial,), name='watcher', daemon=True).start()

    def set_active(self, active):
        with self.wake:
            self.active = active
            if active and not self.monitor.active and self.memory is not None:
                self.monitor.start(len(self.memory.items))
            self.wake.notify_all()
        if not active and self.shown:       # Nobody watches it any more. It is reported anew later.
            self.shown = None
            self.notify('quest', None)

    def ask(self, kind):
        """kind: 'read' for one immediate pass, or a 'quest' / 'ignore' correction."""
        with self.wake:
            self.asked.append(kind)
            self.wake.notify_all()

    def check(self):
        """Replace a thread that is stuck inside a Windows call, however often that happens."""
        if self.active and not self.closed and time.monotonic()-self.beat > STALL:
            self.detail = 'Capture stopped responding and was restarted'
            self.start()

    def clear(self):
        self.recent = deque(maxlen=KEPT)
        with self.wake:
            self.monitor.finish()
            for path in (self.path, self.path.with_name('layouts-v1.json'), self.monitor.path):
                path.unlink(missing_ok=True)
            self.memory = vision.Memory(self.path)
            self.problem = ''
            if self.active:
                self.monitor.start(0)

    def close(self):
        with self.wake:
            self.closed = True
            self.monitor.finish()
            self.wake.notify_all()

    # Watcher thread only.
    def run(self, serial):
        self.mine.serial, self.mine.camera, self.mine.reader = serial, None, None
        again = None
        while not self.closed and serial == self.serial:
            with self.wake:
                kind = self.asked.popleft() if self.asked else None
            self.beat = time.monotonic()
            self.delay = .05
            try:
                if kind or self.active:
                    self.step(kind)
                    again = None
                    self.monitor.flush()
            except Exception as exc:
                if serial != self.serial:
                    return
                self.detail = 'Scan failed. '+str(exc)[:140]
                self.page = self.glance = self.last = None
                # Screen modes change and drivers restart. Begin again with fresh handles.
                self.mine.camera = self.mine.reader = None
                self.monitor.observed('error', 0, 0)
                if kind and kind != again:      # Somebody has asked for this, so it gets a second chance.
                    again = kind
                    self.asked.appendleft(kind)
                self.delay = .3
                if self.monitor.errors >= 3:
                    self.delay = 1.5
                    self.report('problem')
            with self.wake:
                if not self.asked and not self.closed:
                    self.wake.wait(self.delay if self.active else None)

    def report(self, state):
        if state != self.state:
            self.state = state
            self.notify('watch', state)

    def step(self, kind):
        window = screen.game()
        self.monitor.set_state('scanning' if window else 'waiting')
        if not window:
            # Away from the game. Speech continues and nothing is forgotten.
            self.delay = .2
            self.report('waiting')
            now = time.monotonic()
            if not self.away:
                # Whatever is open now will be open when somebody comes back.
                self.away, self.back = now, -1. if self.open or self.back or now-self.visible < 1 else 0.
            self.visible = 0
            if self.back:
                self.missing = 0
            self.frame(None, now)
            if now > self.search_next:
                self.search_next = now+2
                found = screen.running()
                self.detail = ('LOTRO is running, but another window is in front.' if found else
                               'No window of LOTRO was found.')
                if found != self.running:
                    self.running = found
                    self.notify('watch', 'waiting')
            return
        self.running = True
        if self.away:
            now = time.monotonic()
            self.heard.rest(now-self.away)
            self.away, self.back = 0., now if self.back else 0.
        if window != self.window:
            self.window = window
            self.reset()
        mine = self.mine
        if getattr(mine, 'camera', None) is None:
            mine.camera = screen.Camera()
        if getattr(mine, 'reader', None) is None:
            mine.reader = screen.Reader()
        if self.state != 'problem':     # A lasting problem clears only after a good scan.
            self.report('watching')
        if self.region and kind not in ('quest', 'ignore'):
            good = self.read_region(window, kind == 'read')
        else:
            good = self.look(window, kind)
        if good is not False:
            self.report('watching')

    def gone(self, window):
        """The game left the front, or this thread was replaced, while it was busy."""
        return screen.game() != window or getattr(self.mine, 'serial', self.serial) != self.serial

    def frame(self, place, now):
        """Report where the quest window is, when it has moved and when it has gone."""
        if place is None and now-self.visible < .4:
            return      # It may only be hidden for a moment, by a tooltip for example.
        if place and self.shown and max(abs(a-b) for a, b in zip(place, self.shown)) < 3:
            return
        if place != self.shown:
            self.shown = place
            self.notify('quest', place)

    def gone_missing(self, now, title):
        """The game is in front and shows no quest window. title: but its title bar, so something lies over the rest."""
        self.open = False
        if self.back and now-self.back < RETURN:
            return self.frame(None, now)
        self.back = 0.
        if title:
            self.heard.still(now)
        if not title:
            self.missing = self.missing or now
        elif now-self.missing < AGAIN:      # Closed for longer than that, it is being opened just now.
            self.missing = 0.
        self.frame(None, now)

    def footed(self, view, x, y):
        """The buttons of the last quest window are still there, so its title is only covered."""
        if not self.foot:
            return False
        l, t, r, b = self.foot
        strip = view[max(0, t-y):max(0, b-y), max(0, l-x):max(0, r-x)]
        return bool(strip.size and quest_panel.deep_blue(strip).mean() > .25)

    def look(self, window, kind):
        """One look: at the place where quests open, or at the whole game window."""
        now = time.monotonic()
        _, x, y, width, height = window
        if width < 600 or height < 400:
            raise RuntimeError('The game window is too small to read.')
        spot = self.spot and [round(v*n) for v, n in zip(self.spot, (width, height)*4)]
        if spot and not kind and now < self.whole:
            # A grab ends with the next refresh of the screen, so this looks at every second or third one.
            self.delay = .012
            left, top, right, bottom = spot[:4]
            view = self.mine.camera.grab(x+left, y+top, right-left, bottom-top)
            # Only a sliver is inspected, where the title bar was the last time.
            l, t, r, b = spot[4:]
            if not quest_panel.capped(view[t-top:max(t+1, b)-top, l-left:r-left]):
                if self.open:
                    self.whole = 0      # Closed or moved? The next look takes in everything.
                self.glance = None
                return self.gone_missing(now, self.footed(view, left, top))
            edge = 2*MARGIN     # Without the world around the window.
            mark = crc32(view[edge:-edge:5, edge:-edge:5].tobytes())
            if mark == self.glance and self.open:
                self.visible = now
                self.heard.still(now)
                self.delay = .06
                return
            panel = quest_panel.locate(view)
            self.glance, self.open = mark, bool(panel)
            if panel:
                self.panel(window, panel.moved(left, top), view[panel.body[1]:panel.body[3], panel.body[0]:panel.body[2]],
                           kind, now, lambda: quest_panel.heading(view, panel))
            else:
                self.gone_missing(now, True)
            return
        view = self.mine.camera.grab(x, y, width, height)
        self.whole = now+(.35 if spot else 0)
        self.delay = .012 if spot else .08
        panel = quest_panel.locate(view)
        self.open = bool(panel)
        if panel:
            self.glance = None
            self.panel(window, panel, view[panel.body[1]:panel.body[3], panel.body[0]:panel.body[2]], kind, now,
                       lambda: quest_panel.heading(view, panel))
            return
        l, t, r, b = spot[4:] if spot else (0, 0, 0, 0)
        self.gone_missing(now, r > l and quest_panel.capped(view[t:max(t+1, b), l:r]) or self.footed(view, 0, 0))
        return self.search(window, view, kind, now)

    def lookup(self, kind):
        """Asked for by hand, a quest with something lying over it is read all the same."""
        return (lambda text: self.library.match(text)._replace(mixed=False)) if kind else self.library.match

    # The standard quest window.
    def panel(self, window, panel, body, kind, now, title=lambda: None):
        _, x, y, width, height = window
        if now-self.visible > .6:
            self.page = self.read = None    # It was closed in the meantime.
            self.opened = True              # Until it has been read.
            if not self.back and (self.missing or now-self.visible > vision.Heard.KEEP):    # Not if it was only covered.
                self.told = None
        if self.back:       # Drawing everything again took the game a while.
            self.heard.rest(now-self.back)
        self.visible, self.back = now, 0.
        if self.missing and now-self.missing > AGAIN:
            self.reopened = True
        self.missing = 0
        self.whole = now+1.
        self.foot = panel.footer
        l, t, r, b = panel.outer
        self.frame((x+l, y+t, x+r, y+b), now)
        self.spot = [max(0, l-MARGIN)/width, max(0, t-MARGIN)/height,
                     min(width, r+MARGIN)/width, min(height, b+MARGIN)/height,
                     *(v/n for v, n in zip(panel.cap, (width, height)*2))]
        page = quest_panel.prepare(body)
        if not kind and page.same(self.page):
            self.heard.still(now)
            self.delay = .06        # The world shines through, so the picture never rests. The words do.
            self.monitor.observed('unchanged', time.monotonic()-now, 0)
            return
        # Its title says whether it is another quest than the last one. It takes a moment, and the next grab overwrites it.
        title = title()
        other = title is not None and self.title is not None and not quest_panel.alike(title, self.title)
        partly = not kind and not other and page.altered(self.read)
        self.page = page
        seen = body[:, :, 2::-1].copy()     # As the game shows it, because the next grab overwrites it.
        words = self.mine.reader.words(page.pixels, 1+page.lines//6) if page.pixels is not None else []
        if self.gone(window):
            self.page = None
            return
        def understand():
            return quest_panel.extract([page.box(panel.body, word) for word in words], (width, height), panel, screen.npc(), self.lookup(kind))
        scene, reason = understand()
        if scene and not scene.line and any(vision.odd(word[0], self.library.knows) for word in words):
            # Nothing can put misread words right here. So read it once more in another size, and take what makes more sense.
            factor = 1.35 if page.scale < 2 else .75
            words = vision.mend(words, self.mine.reader.words(quest_panel.bigger(page.pixels, factor), 1+page.lines//6), factor, self.library.knows)
            scene, reason = understand()
        told = self.told if self.told and quest_panel.alike(title, self.told.title) else None
        whole = scene.text if scene else ''
        if told and not kind:
            # The same quest is still open. How well its letters can be read must not matter here.
            size = page.letters/told.letters if page.letters and told.letters else 0
            new = self.news(scene, told, size)
            if new == '':
                resized = size and abs(size-1) > .08
                told.letters, self.read, self.opened = page.letters, page, False
                self.detail = 'Only the size of the letters changed' if resized else f'{reason} · {len(words)} words · Already read'
                self.keep(seen, words, scene, (width, height), panel.outer)
                self.heard.still(now)
                self.delay = .2         # What moves behind the window is no reason to read without a rest.
                return
            if new:
                scene.more, scene.text = new != whole, new
        if panel.covered and not kind and not (scene and scene.line):
            # Something blue seems to lie over it. Only words that the library knows are certain to be the quest's own.
            self.detail = 'Another window covers the quest. Close it to continue.'
            self.keep(seen, words, None, (width, height), panel.outer)
            self.heard.still(now)
            return
        if partly and self.quest and (not scene or scene.line and scene.line == self.quest.line
                                      or not scene.line and vision.shared(scene.text, self.quest.text) > .4):
            self.detail = 'Something lies over the quest text'
            self.keep(seen, words, scene, (width, height), panel.outer)
            self.heard.still(now)
            return

        def settled():
            left, top, right, bottom = panel.body
            return page.same(quest_panel.prepare(self.mine.camera.grab(x+left, y+top, right-left, bottom-top)))
        self.framed = True
        # Opened once more, or after another quest had its turn. Either way somebody wants to hear it.
        turned = scene and scene.text and self.quest and (
            other and scene.line and self.quest.line and scene.line != self.quest.line      # Tasks on a board are nearly alike.
            or (self.opened or other) and not (vision.echoes(scene.text, self.quest.text) or vision.echoes(self.quest.text, scene.text)))
        if (self.reopened or turned) and scene and scene.text:
            self.heard.forget(scene.text, now)
        good = self.decide(scene, reason, now, len(words), kind, settled, self.opened, other)
        self.keep(seen, words, scene, (width, height), panel.outer)
        if good:
            self.read, self.quest, self.opened = page, scene, False
            if scene and scene.text:
                known = told.words if told else set()
                self.title = title
                self.told = Told(title, page.letters, whole, known | set(quest_index.words(whole)))
            self.reopened = self.reopened and not (scene and scene.text)    # The text may come a moment after the window.
            if self.detail.endswith('Already read'):
                self.delay = .2         # The picture changes, but not the words. No need to hurry.
        else:
            self.page = self.glance = None
            self.delay = 0

    def sensible(self, text):
        """Real words, and not what becomes of letters that are too small to read."""
        bag = [w for w in quest_index.words(text) if len(w) > 3]
        return sum(map(self.library.knows, bag)) > .6*len(bag)

    def news(self, scene, told, size):
        """What a page under the same title has to say that was not in view before.

        size: of the letters, compared with the last time, or 0 when a line or two are too few to tell. Returns '' when
        there is nothing new, which is so in most cases, and None when only a comparison of the words can tell.
        """
        same = not size or abs(size-1) <= .08
        if not scene or not scene.text:
            return None if same else ''
        if not size and len(scene.text.split()) < 5:
            return None
        if scene.line and self.quest and self.quest.line and scene.line != self.quest.line:
            return scene.text if vision.overlap(scene.text, told.words) < .3 else None if same else ''
        if vision.overlap(scene.text, told.words) < .3 and self.sensible(scene.text):
            return None         # Something else altogether.
        if size > 1.08:         # Larger letters cannot bring anything into view.
            return ''
        rest = vision.continuation(told.text, scene.text)
        if rest == scene.text:
            return None if same and vision.overlap(scene.text, told.words) < .75 and (size or self.sensible(scene.text)) else ''
        if same:
            # A word or two at the end of an unmoved page were only missed the first time. After scrolling they are new.
            first, now = (vision.shapes(t)[:7] for t in (told.text, scene.text))
            return None if len(rest.split()) > 2 or not vision.near(first, now) and first != now else ''
        # Smaller ones can: the rest of a long text.
        return rest if len(rest.split()) > 3 and vision.overlap(rest, told.words) < .7 else ''

    # Everything else that may hold dialogue.
    def search(self, window, view, kind, now):
        if int(view[::16, ::16, :3].max()) < 10:
            self.dark = self.dark or now
            if now-self.dark > 8:
                self.detail = ('The picture of the game is black. Set LOTRO to windowed or full screen (windowed) '
                               'in its graphics options.')
                self.report('problem')
                return False
            return
        self.dark = None
        screen.mask(view)       # No chat in what is read from the whole window.
        settled = self.motion.settled(view)
        if not (kind or self.reading < 0 or now > self.reading and self.motion.changed()
                or settled and now > self.reading-2.6):
            if self.spoke:          # Nothing has changed, so it is still there.
                self.heard.still(now)
            return
        self.motion.done()
        self.reading = now+3        # What moves all the time is read this often, and what comes to rest at once.
        _, x, y, width, height = window
        page = screen.grey(view)
        words = self.mine.reader.words(page)
        if self.gone(window):
            return
        scene = vision.detect(words, (width, height), screen.npc(), self.lookup(kind))
        # What may be private is not kept for a report, see keep().
        private = not scene and any(vision.PRIVATE.search(r.text) or vision.CHAT.search(r.text) for r in vision.rows(words))
        reason = 'Text layout' if scene else 'No quest, and private text on screen' if private else 'No quest on screen'

        def settled():
            if self.last and scene.text and vision.echoes(scene.text, self.last.text):
                return True
            rows = scene.layout['rows']
            box = [f(v[i] for v in rows) for i, f in enumerate((min, min, max, max))]
            left, top, right, bottom = (max(0, min(n, round(v*n/1000))) for v, n in zip(box, (width, height, width, height)))
            if right-left < 20 or bottom-top < 8:
                return False
            again = screen.grey(self.mine.camera.grab(x+left, y+top, right-left, bottom-top)).astype('int16')
            return float((abs(again-page[top:bottom, left:right]) > 40).mean()) < .01
        self.framed = self.framed and not scene
        good = self.decide(scene, reason, now, len(words), kind, settled, bool(scene and scene.named))
        self.spoke = bool(good and scene and scene.text)
        self.keep(page if words else None, words, scene, (width, height))
        if not good:
            self.last = scene
            self.reading = -1       # Read again at the next look.
        else:
            self.last = None

    def keep(self, picture, words, scene, size, place=None):
        """Remember a reading and the decision about it. Called after the dialogue is on its way."""
        recent = self.recent    # Clearing puts a new one in its place, from another thread.
        what = ' · '.join(p for p in self.detail.split(' · ') if not p.endswith((' ms', ' words')))
        if 'private' in what:       # Chat and the like. That it was there is all a report needs to say.
            picture, words, scene = None, (), None
        read = ' '.join(w[0] for w in words)
        text, npc, line = (scene.text, scene.npc, scene.line) if scene else ('', '', 0)
        if recent and recent[-1].what == what and (recent[-1].text or recent[-1].read) == (text or read):
            recent.pop()
        if not place:
            # The whole window is read every few seconds. That must not push out the quests.
            others = [r for r in recent if not r.place]
            if len(others) >= KEPT//2:
                recent.remove(others[0])
            picture = None if picture is None else screen.smaller(picture)
        recent.append(Reading(time.monotonic(), what, read, text, npc, line, place, size, picture))

    def lately(self):
        """The last decisions, newest first, without any words of the game."""
        now = time.monotonic()
        return '; '.join(f'{r.what} ({now-r.at:.0f} s ago)' for r in reversed(self.recent.copy()))

    def decide(self, scene, reason, started, words, kind, settled, certain, apart=False):
        """Decide what a reading means. False asks for another look at once.

        certain: the speaker can be trusted to tell two identical greetings apart.
        apart: this is another quest than the last one, so it does not go on from there, however alike they begin.
        """
        manual = kind is not None
        label = kind if kind in ('quest', 'ignore') else None
        now = time.monotonic()
        self.monitor.observed(scene.source if scene else 'empty', now-started, words)
        self.detail = f'{reason} · {words} words · {round(1000*(now-started))} ms'
        if not scene:
            return True
        known = self.heard.find(scene.text, now, scene.npc if certain else '') if scene.text else None
        allowed = self.memory.decide(scene) if self.memory else scene.category == 'quest'
        if not manual and allowed and scene.text and not known:
            self.notify('sighted', (scene.text, scene.npc))     # Speech can begin to prepare.
            if not settled():
                return False
        if label == 'quest' and (scene.layout['veto'] or not scene.text or not any(scene.layout['cues'])
                                 and scene.source not in ('reference', 'quotation')):
            self.detail += ' · This does not look like dialogue, so nothing was changed'
            return True
        if label:
            self.learn(scene, label)
            allowed = self.memory.decide(scene) if self.memory else label == 'quest'
        if kind == 'read' and scene.category == 'quest' and not scene.layout['veto']:
            allowed = True      # Whoever presses the button wants to hear it, whatever was learned about the place.
        self.detail += ' · '+('Another window' if scene.layout['veto'] else 'Not a quest' if not allowed else
                              'Already read' if known and not manual else 'Dialogue')
        if allowed and scene.text and label != 'ignore' and (manual or not known):
            text = self.heard.fresh(scene.text, scene.npc, now, apart)
            if manual:
                text = scene.text
            if text:
                self.monitor.counts['queued'] += 1
                more = not manual and (scene.more or text != scene.text)
                self.notify('dialogue', (text, scene.npc, manual, started, scene.line)+(True,)*more)
        # Remembering the layout can wait until the dialogue is on its way.
        if self.learning and not label and self.memory and (not known or now-self.last_save > 30):
            self.learn(scene, None)
        return True

    @property
    def showing(self):
        """The quest that was read last has not been closed since, as far as can be told."""
        return self.open or not self.framed

    def learn(self, scene, label):
        if not self.memory:
            return
        try:
            if self.memory.add(scene, label):
                self.monitor.counts['writes'] += 1
                self.monitor.saved = len(self.memory.items)
            else:
                self.monitor.counts['duplicates'] += 1
            self.last_save = time.monotonic()
        except (ValueError, OSError):
            self.learning = False
            self.monitor.failed = True
            self.problem = 'New layouts cannot be saved. Reading continues without learning.'

    # The area marked by hand.
    def read_region(self, window, manual):
        now = time.monotonic()

        def page(part):
            _, x, y, width, height = window
            l, t, r, b = part
            return screen.contrast(self.mine.camera.grab(x+round(width*l), y+round(height*t),
                                                    max(8, round(width*(r-l))), max(8, round(height*(b-t)))))
        sheet = page(self.region)
        mark = crc32(sheet.tobytes())
        self.delay = .06
        if mark == self.glance and not manual:
            self.heard.still(now)
            return
        rows = vision.rows(self.mine.reader.words(sheet, 2))
        if self.gone(window):
            return
        self.delay = .3
        raw = '\n'.join(a.text for a in rows)
        text = clean(raw)
        hit = self.lookup(manual)(text)
        if hit.mixed or quest_panel.unsafe(raw) and not hit.pure:
            self.glance = mark
            self.detail = 'Private text or another window covers the reading area'
            return
        self.detail = f'Reading area · {len(text.split())} words · {round(1000*(time.monotonic()-now))} ms'
        if crc32(page(self.region).tobytes()) != mark:
            if self.last is None or not vision.echoes(text, self.last):     # Still moving, unless two readings agree.
                self.last = text
                self.delay = .04
                return
        self.last, self.glance = None, mark
        if len(text.split()) < 3:
            return
        speaker = ''
        if self.name_region:
            speaker = speaker_name('\n'.join(a.text for a in vision.rows(self.mine.reader.words(page(self.name_region)))))
        speaker = speaker or speaker_name(hit.npc)
        if not manual and self.heard.find(hit.text, now, speaker):
            return
        speaker = speaker or speaker_name(screen.npc())
        rest = self.heard.fresh(hit.text, speaker, now)
        self.framed = False
        if rest or manual:
            self.notify('dialogue', (hit.text if manual else rest, speaker, manual, now, hit.line))
