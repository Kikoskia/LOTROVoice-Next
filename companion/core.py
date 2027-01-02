"""The companion itself, without any interface.

start() is the whole setup: it fetches what is missing, opens the voices,
prepares the GPU voice when there is one and begins listening for quests.
"""
from collections import deque
import functools
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import zipfile

import access
import controls
import direction
import ensemble
from ensemble import CASTING, cast, key_for, remember, suggest, valid
import live_audio
from narration import Narrator, Request
from player import RATE, Clip, Player
from stock import Stock
import quest_index
import runtime_state
import screen
import studio
import vision
import voice
from watcher import Watcher

DEFAULTS = dict(volume=85, speed=1., intensity=85, quality='Automatic', policy='switch', listen=True,
                learning=True, tray=True, use_region=False, lore=True, narrator=26, prepare=True,
                wait=0., ask=False, button=True, admin=True)
REST = 1800     # Seconds without the game after which the GPU voice is unloaded.
FOLDERS = re.compile(r'(?:\b[A-Za-z]:|(?<![\w.\\/]))[\\/]+(?! )(?:[^\\/:*?"<>|\n]+[\\/]+)+')    # Of a path, up to the file name.
GREETING = 'Well met, traveller. The road is long, but you need not walk it in silence.'


def chime():
    """Two soft notes, as 16-bit samples."""
    import numpy as np
    t = np.arange(RATE*9//20)/RATE
    notes = [np.sin(2*np.pi*f*t)*np.minimum(1, t/.01)*np.exp(-t*6) for f in (523.25, 783.99)]
    return (np.concatenate(notes)*11000).astype('<i2').tobytes()


def graphics():
    """The NVIDIA card and its memory in MB, or None."""
    tool = shutil.which('nvidia-smi')
    if not tool:
        return None
    try:
        out = subprocess.run([tool, '--query-gpu=name,memory.total', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=8,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
        name, memory = out.splitlines()[0].rsplit(',', 1)
        return name.strip(), int(memory)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def locked(method):
    """Settings are read by the detector and changed by the interface."""
    @functools.wraps(method)
    def call(self, *args, **options):
        with self.lock:
            return method(self, *args, **options)
    return call


class Companion:
    def __init__(self, root, notify=lambda kind, value=None: None, sink=None):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.path = root/'settings.json'
        self.tell = notify
        self.prefs, self.recovered = runtime_state.read_settings(self.path)
        self.saved = None
        self.lock = threading.RLock()
        for key, value in DEFAULTS.items():
            self.prefs.setdefault(key, value)
        if not controls.valid(self.prefs.get('shortcuts')):
            self.prefs['shortcuts'] = controls.DEFAULT.copy()
        self.engine = voice.Engine(root)
        self.studio = studio.Studio(self.engine, lambda text: self.tell('studio', text))
        self.player = Player(sink or (lambda: live_audio.open_output(self.prefs.get('studio_device'))), self.event)
        self.player.volume = self.prefs['volume']
        self.narrator = Narrator(self.engine, self.player, self.event, self.studio)
        self.narrator.rules = self.prefs.get('words', {})
        self.library = quest_index.Library(root)
        self.watcher = Watcher(root, self.event, self.library)
        self.apply_region()
        self.watcher.learning = self.prefs['learning']
        self.watcher.spot = self.prefs.get('spot')
        self.stock = self.narrator.stock = Stock(self)
        self.roles = {}                     # The same for the expressive voice, in this session.
        self.history = deque(maxlen=40)     # This session only. Never written to disk.
        self.current = self.latest = None   # Being heard now, and given to the narrator last.
        self.tried = {}
        self.listening = False
        self.voices_ready = False
        self.early = None
        self.pending = None                 # A quest that waits for its moment, or for the button.
        self.quest = None                   # Where a quest window stands on screen.
        self.step = None                    # (text, fraction) while something is being prepared
        self.problem = ''
        self.locked = self.mended = False   # Windows denies us our own files. It was asked to open them.
        self.barred, self.cause = None, ''  # The entry it is about, and the error without any path.
        self.silent = ''                    # Why no sound comes out, in the words of Windows.
        self.stage = ''                     # How far the last line has come: read, made or played.
        self.testing = ''                   # The sound test: running, passed or failed.
        self.gpu = None
        self.installing = False
        self.studio_text = ''               # Progress of that installation.
        self.studio_tries, self.studio_next = 0, 0.
        self.played = time.monotonic()      # When the game was last in front.
        self.closed = False
        self.preparing = threading.Lock()
        self.writing = threading.Lock()
        self.unsaved = threading.Event()

    # ---- starting up -------------------------------------------------------
    def start(self, audio=True):
        for left in [*self.root.glob('unfinished-*'), *self.engine.cache.glob('unfinished-*')]:     # From a start that was cut short.
            shutil.rmtree(left, ignore_errors=True)
        if audio:
            self.player.start()
        threading.Thread(target=self.keep_saving, name='settings', daemon=True).start()
        self.watcher.start()
        if self.prefs['listen']:
            self.listen(True)
        self.retry()

    def unlock(self):
        """Get access to our own files back, then carry on."""
        def work():
            if access.repair(self.root, self.barred):
                self.mended = True
                self.retry()
            else:
                self.tell('note', 'The files are still closed. If another copy of this app is open, quit it from its tray '
                                  'icon. Otherwise restart Windows and try again.')
        threading.Thread(target=work, name='repair', daemon=True).start()

    def retry(self):
        threading.Thread(target=self.prepare, name='setup', daemon=True).start()

    def progress(self, text, fraction=None):
        self.step = text, fraction
        self.tell('state')

    def prepare(self):
        """Everything a first run needs, in the order that gets to speech soonest."""
        if self.preparing.acquire(blocking=False):      # Only once at a time, however often it is asked for.
            try:
                self.prepare_all()
            finally:
                self.preparing.release()

    def prepare_all(self):
        self.problem, self.locked = '', False
        self.progress('Starting')
        try:
            if not voice.installed(self.root):
                self.progress('Downloading voices', 0.)
                voice.install(self.root, self.progress)
            self.progress('Opening the voices')
            opened, failed = threading.Event(), []
            def warm():
                try:
                    self.engine.warm(self.wanted())
                except Exception as exc:
                    failed.append(exc)
                finally:
                    opened.set()
            self.narrator.call(warm)
            opened.wait()
            if failed:
                raise failed[0]
            with self.lock:
                self.voices_ready = True
                early, self.early = self.early, None
            self.step, self.mended = None, False
            self.tell('ready')
            self.narrator.sometime(self.engine.exercise)
            self.narrator.get_help()
            self.get_ready()
            if early and time.monotonic()-early[3] < 60 and (early[2] or self.listening and self.watcher.showing):
                self.dialogue(*early)
        except Exception as exc:
            self.step = None
            self.barred = access.entry(self.root, exc)
            self.cause = f'{type(exc).__name__} {getattr(exc, "winerror", None) or getattr(exc, "errno", None) or ""} {self.barred.name if self.barred else ""}'
            self.problem = self.explain(exc)
            self.locked = access.denied(exc) and not self.mended
            if access.denied(exc) and self.mended:
                self.problem = ('Windows still does not let this app read its own voices. A security program may be blocking them. '
                                'Allow this app there, or restart Windows, then try again.')
            self.tell('state')
            return
        self.start_studio()
        try:
            if not self.library.complete:       # Or it is from an earlier version and lacks something.
                self.library.install(self.progress)
        except Exception:
            # Speech works without it. It is tried again on the next start.
            self.tell('note', 'The quest library could not be downloaded. Names may be less reliable for now.')
        self.step = None
        if not studio.accelerated(self.root):
            self.gpu = graphics()
        self.tell('state')

    @staticmethod
    def explain(exc):
        text = str(exc)
        if access.denied(exc):
            return ('Windows does not let this app read its own voices. That happens when it was once started as '
                    'administrator. Repairing it takes one confirmation by Windows.')
        if isinstance(exc, OSError) and ('urlopen' in text or 'timed out' in text or 'getaddrinfo' in text):
            return 'The download needs an internet connection. Check it, then try again.'
        if getattr(exc, 'errno', None) == 28:
            return 'There is not enough free disk space. About 1 GB is needed.'
        return text or 'Something went wrong while preparing the voices.'

    @locked
    def wanted(self):
        """Blended voices that characters already use, most recent first."""
        recent = [s for s in reversed(self.prefs.get('recent', [])) if valid(s)]
        return [*recent, self.prefs['narrator'], *filter(valid, self.prefs.get('assignments', {}).values())]

    def start_studio(self):
        if self.expressive and not self.studio.ready:
            self.studio.start(done=lambda ok: self.tell('state'))
            self.tell('state')

    @property
    def expressive(self):
        return self.prefs['quality'] != 'Standard' and studio.accelerated(self.root)

    # ---- what the person sees ----------------------------------------------
    def status(self):
        """One short state, one sentence of explanation."""
        if self.problem:
            return 'problem', 'Setup needs attention', self.problem
        if self.step and not self.voices_ready:
            first = self.step[1] is not None
            return 'setup', 'Getting ready', ('This happens once. You can start the game in the meantime.' if first
                                              else 'Just a moment.')
        if not self.voices_ready:
            return 'setup', 'Starting', 'Getting the voices ready.'
        if self.silent:
            return 'problem', 'No sound', self.silent
        if self.player.paused:
            return 'held', 'Speech paused', 'Press play to carry on where you left off.'
        if self.current:
            return 'speaking', 'Speaking', self.current.name or 'Narrator'
        if not self.listening:
            return 'off', 'Not listening', 'Quests stay silent until you turn listening on.'
        if self.watcher.state == 'problem':
            return 'problem', 'Cannot read the game', self.watcher.detail
        if self.pending and self.prefs['ask']:
            return 'listening', 'A quest is waiting', 'Press the button on the quest window, or Read the screen now, to hear it.'
        if self.watcher.state == 'watching':
            return 'listening', 'Listening for quests', 'Open a quest and it will be read aloud.'
        if self.watcher.running:
            return 'waiting', 'LOTRO is running', 'Switch to the game and open a quest. Listening begins by itself.'
        return 'waiting', 'Waiting for the game', 'Start LOTRO. Listening begins by itself.'

    def event(self, kind, value=None):
        """Called from worker threads."""
        if kind == 'dialogue':
            if value[2] or self.listening:      # It may have been switched off a moment ago.
                self.dialogue(*value)
        elif kind == 'sighted':
            text, name = value
            if self.voices_ready and not self.expressive and not self.repeated(text, name):
                self.narrator.prepare(self.request(text, name, save=False))
        elif kind == 'made':
            self.stage = self.stage if self.stage == 'played' else 'made'
        elif kind == 'line':
            self.current, self.stage, self.silent = value[0], 'played', ''
            self.tell('line', value)
        elif kind in ('silent', 'rendered'):
            if not self.narrator.busy and self.current:
                self.current = None
                self.tell('state')
        elif kind == 'error':
            self.tell('note', 'A line could not be spoken. '+str(value))
        elif kind == 'studio_error':
            self.tell('note', 'The expressive voice had trouble, so the standard voice took over.')
        elif kind == 'audio_error':
            self.silent = str(value).rstrip('.')+'. Check the output device in Windows, or choose another one in Settings.'
            self.testing = 'failed' if self.testing == 'running' else self.testing
            self.tell('state')
        elif kind == 'audio_ok':
            self.silent = ''
            self.tell('state')
        elif kind == 'quest':
            self.quest = value
            if value is None and self.prefs['ask']:
                self.pending = None
            self.tell('quest', value)
        elif kind == 'watch':
            self.get_ready()
            self.tell('state')

    def get_ready(self):
        """While the game is in front, speech may be needed at any moment."""
        playing = self.listening and self.watcher.state == 'watching'
        self.player.keep_ready(playing)
        if playing and self.voices_ready and not self.expressive:
            self.narrator.get_help(early=True)

    # ---- dialogue ----------------------------------------------------------
    def repeated(self, text, name='', line=0):
        """Already being spoken, or about to be. Slightly different recognition must not restart it.

        What makes way for another quest does not count, because whoever goes back to it wants to hear it.
        The tasks on a board can differ in a single word, but the library tells them apart.
        """
        return any(not r.sample and not (line and r.line and line != r.line) and vision.echoes(text, r.text)
                   and not vision.another(name, r.name) for r in self.narrator.promised)

    def dialogue(self, text, name, manual, started, line=0):
        with self.lock:
            if not self.voices_ready:
                self.early = text, name, manual, started, line      # Open before the voices were.
                return
        if not manual and self.repeated(text, name, line):
            with self.lock:
                self.pending = None     # Another quest was waiting, but this one is open again.
            if self.player.paused and not self.prefs['ask']:
                self.hold()     # Opened once more, so it is wanted now.
            return
        monitor = self.watcher.monitor
        def heard():
            if monitor.active:
                monitor.counts['played'] += 1
                monitor.observed_latency.append(round(1000*(time.monotonic()-started)))
        request = self.request(text, name)
        request.on_play, request.line = heard, line
        with self.lock:
            self.pending = None
        if manual or not (self.prefs['ask'] or self.prefs['wait']):
            self.begin(request, line, manual)
            return
        with self.lock:
            self.pending = request, line
        self.narrator.prepare(request)      # It can be made in the meantime.
        if not self.prefs['ask']:
            self.remind(request, self.prefs['wait'])
        self.tell('state')

    def remind(self, request, seconds, last=False):
        timer = threading.Timer(seconds, self.let_go, (request, last))
        timer.daemon = True
        timer.start()

    def begin(self, request, line, manual=False):
        # Neither something paused earlier nor a sample of a voice may keep a new quest waiting.
        sample = self.latest and self.latest.sample
        # The rest of a long text, after scrolling, comes after its beginning and not instead of it.
        rest = line and any(r.line == line and vision.shared(request.text, r.text) < .3 for r in self.narrator.promised)
        self.speak(request, 'now' if manual or sample or self.player.paused else 'queue' if rest else self.prefs['policy'])
        self.foresee(line)
        self.follow(line)

    def let_go(self, request=None, last=False):
        """Read the quest that was waiting. From the timer, only if it is still the same one and still open."""
        with self.lock:
            pending = self.pending
            if not pending or request and pending[0] is not request:
                return False
            if request and not last and not self.watcher.showing:
                self.remind(request, .4, True)      # A tooltip may hide it for a moment.
                return False
            self.pending = None
        if request and not self.watcher.showing:
            self.tell('state')
            return False
        self.begin(*pending)
        return True

    def press(self):
        """The button on the quest window: read it, or be quiet."""
        if self.let_go():
            return
        if self.narrator.promised and not self.player.paused:
            self.stop()
        else:
            self.watcher.ask('read')

    @locked
    def follow(self, line):
        """Remember the last few quests. They tell the level and the area."""
        quests = self.library.quests(line) if line else []
        trail = self.prefs.get('trail', [])
        if quests and quests[0] not in trail:
            self.prefs['trail'] = [*trail, quests[0]][-8:]
            self.stock.restart()
            self.save_soon()

    @locked
    def rehearsal(self, text, name):
        """A line as it will sound, without meeting its speaker yet. They keep the voice it is made with."""
        key = key_for(name, self.prefs)
        met = self.prefs.get('assignments', {})
        if key and not valid(met.get(key)) and not valid(self.stock.planned.get(key)):
            # Spread the voices over everyone who was met or is expected.
            crowd = dict(self.prefs, assignments={**self.stock.planned, **met}, cast_notes={},
                         recent=list(self.stock.planned.values())[-6:])
            self.stock.plan(key, remember(name, crowd, hints=self.hints(name), pool=CASTING)[0])
        request = self.request(text, name, save=False)
        if key and not valid(met.get(key)) and request.role:
            self.roles.setdefault(key, request.role)
        return request

    @locked
    def foresee(self, line):
        """Have the next lines of this quest ready before the player gets there."""
        guesses = []
        for text, name in self.library.ahead(line) if line else ():
            if '${' in text[:90]:       # Its opening holds something only the game knows.
                continue
            guesses.append(self.rehearsal(text, name))
        if guesses:
            # The graphics card is shared with the game, so it gets fewer lines to guess at.
            self.narrator.foresee(guesses[:3] if guesses[0].role else guesses)

    def hints(self, name):
        group, style, register = suggest(name, self.prefs)
        return group, self.library.gender(name) or style, register

    @locked
    def request(self, text, name='', save=True):
        """Give a line to its character, casting them on first meeting."""
        prefs = self.prefs if save else {k: dict(v) if isinstance(v, dict) else v for k, v in self.prefs.items()}
        key = key_for(name, prefs)
        if key:
            hints = self.hints(name)
            notes = prefs.setdefault('cast_notes', {})
            held = prefs.get('assignments', {}).get(key)
            # An automatic choice made before the gender was known is corrected once.
            if valid(held) and not notes.get(key, {}).get('manual', True) and hints[1] in ('Male', 'Female') \
                    and (held in ensemble.FEMALE) != (hints[1] == 'Female'):
                prefs['assignments'].pop(key)
                prefs.get('studio_cast', {}).pop(key, None)
            planned = None
            if not valid(prefs.get('assignments', {}).get(key)):
                planned, role = self.stock.planned.get(key), self.roles.get(key)
                if role and key not in prefs.get('studio_cast', {}):
                    prefs.setdefault('studio_cast', {})[key] = {k: v for k, v in role.items() if k != 'engine'}
            sid, register, mode = remember(name, prefs, planned, hints=hints, pool=CASTING)
            pitch = notes.get(key, {}).get('pitch', 0.)
        else:
            sid, register, mode = remember('', prefs)
            pitch = prefs.get('narrator_pitch', 0.)
        role = None
        if self.expressive:
            role = dict(direction.profile(name, sid, prefs, save=save and bool(key)), engine='Live')
        return Request(text, sid, name, pitch, mode, register, prefs['intensity']/100,
                       max(.75, min(1.3, prefs['speed'])), role)

    def speak(self, request, policy='now', remember=True):
        if not self.voices_ready:
            self.tell('note', 'The voices are still being prepared.')
            return
        if not request.text.strip() or len(request.text) > 6000:
            return
        if remember:
            self.history.appendleft(request)
        self.stage, self.latest = 'read', request
        self.narrator.say(request, policy)      # Before the slow parts.
        if remember:
            self.tell('history')
            self.save_soon()
        self.tell('state')

    def replay(self, request=None):
        request = request or (self.history[0] if self.history else None)
        if request:
            self.speak(self.request(request.text, request.name), remember=False)

    def preview(self, name='', text=None, standard=False):
        """Audition a character as they will sound in the game, or with the Standard voice only."""
        said = next((r.text for r in self.history if name and r.name == name), '')
        request = self.request(text or said[:220] or GREETING, name, save=False)
        request.sample = True
        if standard:
            request.role = None
        self.speak(request, remember=False)

    def hold(self):
        """Pause or resume speech in place. Without speech there is nothing to hold."""
        self.player.pause(not self.player.paused and self.narrator.busy)
        self.tell('state')

    def stop(self):
        with self.lock:
            self.early = self.pending = None    # Nor anything that was waiting.
        self.narrator.stop()
        self.current = None
        self.tell('state')

    def listen(self, on):
        with self.lock:
            self.listening = on
            if not on:
                self.early = self.pending = None
        self.watcher.set_active(on)
        self.get_ready()
        self.tell('state')

    @property
    def device(self):
        return (self.prefs.get('studio_device') or '').split(' · ', 1)[-1] or 'The Windows default output'

    def test_sound(self):
        """Two notes on the chosen device. They pass once Windows has really taken them."""
        def heard():
            self.testing, self.silent = 'passed', ''
            self.tell('state')
        self.testing = 'running'
        self.player.add(Clip(chime(), on_start=heard))
        self.tell('state')

    # ---- characters --------------------------------------------------------
    @locked
    def characters(self):
        notes = self.prefs.get('cast_notes', {})
        actors = self.prefs.get('studio_cast', {})
        found = []
        for key, sid in self.prefs.get('assignments', {}).items():
            if valid(sid):
                info = notes.get(key, {})
                found.append(dict(key=key, name=info.get('name', key), sid=sid, pitch=info.get('pitch', 0.),
                                  group=info.get('group', 'Any'), register=info.get('register', 'Balanced'),
                                  manual=info.get('manual', True), actor=actors.get(key, {}).get('actor')))
        return sorted(found, key=lambda c: c['name'].casefold())

    @locked
    def character(self, name):
        """The same details for anyone, met or not. An empty name is the narrator."""
        key = key_for(name, self.prefs)
        info = self.prefs.get('cast_notes', {}).get(key, {})
        if not key:
            return dict(key='', name='', sid=cast('', self.prefs), pitch=self.prefs.get('narrator_pitch', 0.),
                        group='Narrator', register=self.prefs.get('narrator_register', 'Balanced'), manual=True,
                        actor=self.prefs.get('studio_cast', {}).get('', {}).get('actor'))
        group, _, register = self.hints(name)
        return dict(key=key, name=info.get('name', name), sid=cast(name, self.prefs, pool=CASTING),
                    pitch=info.get('pitch', ensemble.build(key, group)), group=info.get('group', group),
                    register=info.get('register', register), manual=info.get('manual', False),
                    actor=self.prefs.get('studio_cast', {}).get(key, {}).get('actor'))

    @locked
    def assign(self, name, sid=None, pitch=None, actor=None):
        key = key_for(name, self.prefs)
        if not key:
            if sid is not None:
                self.prefs['narrator'] = sid
            if pitch is not None:
                self.prefs['narrator_pitch'] = pitch
        else:
            now = self.character(name)
            note = self.prefs.get('cast_notes', {}).get(key, {})
            hints = note.get('group', now['group']), note.get('style', self.hints(name)[1]), now['register']
            remember(name, self.prefs, now['sid'] if sid is None else sid, hints,
                     note.get('mode', 'Follow dialogue'), True)
            self.prefs['cast_notes'][key]['pitch'] = now['pitch'] if pitch is None else pitch
        if actor:
            record = direction.profile(name, self.character(name)['sid'], self.prefs)
            self.prefs.setdefault('studio_cast', {})[key] = dict(record, actor=actor, manual=True)
        self.save_soon()
        self.tell('cast')

    @locked
    def another(self, name):
        """Suggest the next voice that suits this character, without repeating the last few."""
        now = self.character(name)
        key = now['key']
        if self.expressive:
            # There the actor makes the difference.
            pool = direction.HIGH if now['sid'] in ensemble.FEMALE else direction.LOW
            last = direction.choose_actor(name, now['sid'], self.prefs)
            actor = pool[(pool.index(last)+1) % len(pool)] if last in pool else pool[0]
            self.assign(name, actor=actor)
            return actor
        tried = self.tried.setdefault(key, deque(maxlen=12))
        tried.append(now['sid'])
        style = self.prefs.get('cast_notes', {}).get(key, {}).get('style') or self.hints(name)[1]
        if style not in ('Male', 'Female'):
            style = 'Female' if now['sid'] in ensemble.FEMALE else 'Male' if key else 'Any'
        pool = [s for s in CASTING if s not in tried] or CASTING
        sid = ensemble.propose(name or 'narrator', self.prefs, (now['group'], style, now['register']), pool=pool)
        self.assign(name, sid)
        return sid

    @locked
    def release(self, name):
        """Hand a character back to automatic casting."""
        key = key_for(name, self.prefs)
        if not key:
            for item in ('narrator', 'narrator_pitch', 'narrator_register', 'narrator_mode'):
                self.prefs.pop(item, None)
            self.prefs['narrator'] = DEFAULTS['narrator']
        else:
            ensemble.forget(name, self.prefs)
            remember(name, self.prefs, hints=self.hints(name), pool=CASTING)
        self.prefs.get('studio_cast', {}).pop(key, None)
        self.save_soon()
        self.tell('cast')

    @locked
    def forget(self, name):
        ensemble.forget(name, self.prefs)
        self.prefs.get('studio_cast', {}).pop(key_for(name, self.prefs), None)
        self.save_soon()
        self.tell('cast')

    # ---- settings ----------------------------------------------------------
    @locked
    def set(self, key, value):
        self.prefs[key] = value
        if key == 'volume':
            self.player.volume = value
        elif key == 'studio_device':
            self.player.reopen()
        elif key == 'words':
            self.narrator.rules = value
        elif key == 'learning':
            self.watcher.learning = value
        elif key in ('region', 'name_region', 'use_region'):
            self.apply_region()
        elif key == 'quality':
            if value == 'Standard':
                self.studio.unload()
            else:
                self.studio_tries = 0
                self.start_studio()
        if key in ('speed', 'intensity', 'words', 'quality', 'prepare'):
            self.stock.restart()
        self.save_soon()
        if key not in ('volume', 'speed', 'intensity', 'wait'):     # Sliders send dozens of these.
            self.tell('state')

    def apply_region(self):
        on = self.prefs.get('use_region') and self.prefs.get('region')
        self.watcher.region = self.prefs['region'] if on else None
        self.watcher.name_region = self.prefs.get('name_region') if on else None

    def save_soon(self):
        """Write the settings in a moment, from a thread that nobody waits for."""
        self.unsaved.set()

    def keep_saving(self):
        while not self.closed:
            self.unsaved.wait()
            time.sleep(.4)      # Gather a drag of a slider into one write.
            if not self.closed:
                self.save()

    def save(self):
        with self.writing:
            self.unsaved.clear()
            with self.lock:
                if self.watcher.spot:
                    self.prefs['spot'] = [round(v, 4) for v in self.watcher.spot]
                payload = json.dumps(self.prefs, ensure_ascii=False, indent=2)
            if payload == self.saved:
                return
            try:
                if self.recovered:
                    runtime_state.backup_settings(self.path)
                    self.recovered = False
                temp = self.path.with_suffix('.tmp')
                temp.write_text(payload, encoding='utf-8')
                temp.replace(self.path)
                self.saved = payload
            except OSError as exc:
                self.tell('note', 'Settings could not be saved. '+str(exc))

    # ---- optional extras ---------------------------------------------------
    def studio_state(self):
        if self.installing:
            return 'installing'
        if studio.accelerated(self.root):
            return self.studio.state
        return 'available' if self.gpu and self.gpu[1] >= 7500 else 'unsupported'

    def install_expressive(self):
        if self.installing:
            return
        if shutil.disk_usage(self.root).free < 25e9 and self.studio_state() == 'available':
            self.tell('note', 'The expressive voice needs 25 GB of free disk space while it installs.')
            return
        self.installing = True
        self.studio.unload()
        self.tell('state')
        def work():
            try:
                studio.launch_setup(self.root, lambda text: self.tell('studio', text))
                self.tell('note', 'The expressive voice is installed and loading.')
            except Exception as exc:
                self.tell('note', str(exc))
            finally:
                self.installing = False
                self.start_studio()
                self.tell('state')
        threading.Thread(target=work, name='studio-setup', daemon=True).start()

    def report(self, version):
        """Facts for finding a fault. No dialogue, no names of characters and nothing about the person."""
        def ask(question):
            try:
                return question()
            except Exception as exc:
                return f'{type(exc).__name__} {exc}'
        watcher, state = self.watcher, self.status()
        facts = {'version': version, 'Windows': platform.platform(), 'status': f'{state[1]} ({state[2] if state[0] != "speaking" else ""})',
                 'last look': watcher.detail, 'recent readings': watcher.lately() or 'none', 'looks': dict(watcher.monitor.counts), 'problem': watcher.problem or self.problem or 'none',
                 'quest window found at': watcher.spot and [round(v, 3) for v in watcher.spot], 'fixed area': bool(watcher.region),
                 'last line': self.stage or 'none', 'sound': self.silent or 'no complaint', 'sound test': self.testing or 'not run',
                 'sound outputs': ask(live_audio.devices), 'chosen output': self.prefs.get('studio_device') or 'Windows default',
                 'add-on': ask(lambda: f'wrote {heard} s ago' if isinstance(heard := screen.addon(), int) else heard), 'quest library': self.library.ready, 'expressive voice': self.studio_state()+(f', made {self.studio.pace:.2f} times as fast as it plays, graphics priority {self.studio.priority}'
                                                                                         if self.studio.pace else ''),
                 'cause': self.cause or 'none', 'closed files': ask(lambda: [p.name for p in access.locked(self.root)]),
                 'processor threads': os.cpu_count(), 'free memory': f'{voice.free_memory()/1e9:.1f} GB', **ask(screen.facts)}
        return '\n'.join(f'{k}: {v}' for k, v in facts.items())

    def save_report(self, version, extra=''):
        """The report with the last readings and their pictures, as a file the user can send. Returns its path."""
        from PIL import Image
        folder = self.root/'reports'
        folder.mkdir(exist_ok=True)
        path = folder/time.strftime('LOTRO Voice %Y-%m-%d %H-%M.zip')
        # Errors may name a file, and the folders around it name the person.
        facts = FOLDERS.sub('', f'{self.report(version)}\n{extra}'.strip())
        for name in {os.path.basename(os.path.expanduser('~')), os.environ.get('USERNAME')}:
            if name:
                facts = re.sub(rf'(?<!\w){re.escape(name)}(?!\w)', 'user', facts, flags=re.I)
        now, blocks = time.monotonic(), []
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as pack:
            pack.writestr('report.txt', facts)
            for n, r in enumerate(reversed(self.watcher.recent.copy()), 1):
                picture = 'none'
                if r.picture is not None:
                    picture = f'reading-{n}.png'
                    with pack.open(picture, 'w') as file:
                        Image.fromarray(r.picture).save(file, 'PNG', compress_level=1)
                blocks.append('\n'.join((
                    f'reading {n}, {now-r.at:.0f} s ago', f'decision: {r.what}',
                    f'quest window: {", ".join(map(str, r.place)) if r.place else "not found"}',
                    f'game window: {r.size[0]} x {r.size[1]}', f'picture: {picture}',
                    f'line in the quest library: {r.line or "none"}', f'speaker: {r.npc or "none"}',
                    f'read: {r.read or "nothing"}', f'to be spoken: {r.text or "nothing"}')))
            pack.writestr('readings.txt', '\n\n'.join(blocks) or 'Nothing has been read yet.')
        for old in sorted(folder.glob('LOTRO Voice *.zip'))[:-5]:
            try:
                old.unlink()
            except OSError:
                pass        # Open in another program. Its turn comes again.
        return path

    def tend(self):
        """Light housekeeping from the interface timer. Everything that can stop is looked after here."""
        self.watcher.check()
        now = time.monotonic()
        playing = self.listening and self.watcher.state == 'watching'
        if playing:
            self.played = now
        if self.installing or not self.voices_ready or not self.expressive:
            return
        if self.studio.ready:
            self.studio_tries = 0
            if now-self.played > REST:      # Hand the graphics memory back when nobody is playing.
                self.studio.unload()
        elif playing and self.studio.state != 'loading' and now > self.studio_next and self.studio_tries < 6:
            # It was resting, or it crashed. Come back by itself, less eagerly each time.
            self.studio_next = now+30*2**self.studio_tries
            self.studio_tries += 1
            self.start_studio()

    def close(self):
        self.closed = True
        self.save()
        self.watcher.close()
        self.narrator.close()
        self.player.close()
        self.studio.unload()
        self.unsaved.set()
        self.stock.save()
        self.engine.shelf.flush()
        self.library.close()


def data_folder():
    from pathlib import Path
    base = os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return Path(base)/'LOTRO Voice Next'
