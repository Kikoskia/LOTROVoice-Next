"""Keeps the openings of quests nearby ready to be spoken.

The first words of an unknown quest take a few seconds to make. The quest library
knows which quests belong to the area and the level of those read lately. So their
first words are made while nobody is waiting, and kept on disk with the rest.
"""
import json
import threading

from ensemble import valid

STANDARD, EXPRESSIVE = 800, 300     # Openings to have at hand. Expressive ones are longer and need the graphics card.
REMEMBER = 3000                     # Voices chosen ahead of a first meeting.


class Stock:
    def __init__(self, core):
        self.core = core
        self.path = core.root/'planned.json'
        self.lock = threading.Lock()
        self.rows = []              # Still to do, the most likely last.
        self.level = self.total = self.ready = 0
        self.stale = True           # The list has to be drawn up again.
        self.planned = {}           # Who will get which voice. It stays the same until they are met.
        self.changed = False
        try:
            data = json.loads(self.path.read_text('utf-8'))
            self.planned = {k: v for k, v in data.items() if valid(v)}
        except (OSError, ValueError, AttributeError):
            pass

    def restart(self):
        """Somewhere new, or the voices sound different now."""
        self.stale = True
        with self.core.narrator.wake:
            self.core.narrator.wake.notify_all()

    @property
    def on(self):
        core = self.core
        return bool(core.prefs['prepare'] and core.voices_ready and core.library.complete and core.prefs.get('trail'))

    @property
    def waiting(self):
        """There is something left to do, though perhaps not right now."""
        return self.on and (self.stale or bool(self.rows))

    def allowed(self, alone=False):
        return self.waiting and self.quiet(alone)

    def quiet(self, alone=False):
        """Nobody is speaking or about to. alone: without a second engine a real line might have to wait."""
        core = self.core
        if not self.on or core.narrator.busy or core.narrator.hints:
            return False
        playing = core.player.ready
        if core.expressive:
            return core.studio.ready and not playing    # The graphics card belongs to the game.
        return not (alone and playing)

    def next(self):
        """The next opening that is not there yet, or None."""
        core = self.core
        if self.stale:
            self.stale = False
            self.level, rows = core.library.around(core.prefs.get('trail', []), EXPRESSIVE if core.expressive else STANDARD)
            self.rows, self.total, self.ready = rows[::-1], len(rows), 0
        while self.rows and not self.stale:
            row = self.rows.pop()
            _, text, name = row
            if '${' in text[:170 if core.expressive else 90]:       # It holds something only the game knows.
                self.total -= 1
                continue
            request = core.rehearsal(text, name)
            self.ready += 1
            if not core.narrator.prepared(request):
                self.row = row
                return request
        self.save()
        return None

    def back(self):
        """The last one was interrupted. It comes first the next time."""
        if not self.stale:
            self.rows.append(self.row)
            self.ready -= 1

    def plan(self, key, sid):
        if self.planned.get(key) != sid:
            self.planned.pop(key, None)
            self.planned[key] = sid
            self.changed = True
            while len(self.planned) > REMEMBER:
                self.planned.pop(next(iter(self.planned)))

    def save(self):
        with self.lock:
            if self.changed:
                self.changed = False
                try:
                    temp = self.path.with_suffix('.tmp')
                    temp.write_text(json.dumps(self.planned, ensure_ascii=False), encoding='utf-8')
                    temp.replace(self.path)
                except OSError:
                    pass        # Then they are chosen again next time.

    def describe(self):
        core = self.core
        if not core.prefs['prepare']:
            return 'Off. New quests start once their voice has been made.'
        if not core.library.complete:
            return 'Starts when the quest library is complete.'
        if not core.prefs.get('trail'):
            return 'Starts with the first quest you open, because then it knows where you are.'
        where = f' around level {self.level}' if self.level > 0 else ' in this area'
        if core.expressive and core.player.ready:
            return 'Waits while you play, because your graphics card is busy with the game. Continues when another window is in front.'
        if self.stale:
            return 'Looking for quests near you.'
        if not self.rows:
            return f'{self.ready} quests{where} are ready to start at once.'
        when = ' Only while the game is not in front, because your graphics card is busy with it otherwise.' if core.expressive else ''
        return f'{max(0, self.ready-1)} of {self.total} quests{where} are ready.{when}'
