"""The companion itself, without any interface.

start() is the whole setup: it fetches what is missing, opens the voices and begins
listening for quests.
"""
from collections import deque
import functools
import json
import os
import platform
import re
import shutil
import stat
import threading
import time
import zipfile

import access
import controls
import ensemble
from ensemble import CASTING, NARRATOR, cast, key_for, remember, suggest, valid
import feelings
import live_audio
from narration import Narrator, Request
from peoples import people
from player import RATE, Clip, Player
import quest_index
import runtime_state
import screen
import vision
import voice
from watcher import Watcher

DEFAULTS = dict(volume=85, speed=1., intensity=85, policy='switch', listen=True,
                learning=True, tray=True, use_region=False, lore=True, narrator=NARRATOR,
                wait=0., ask=False, button=True, admin=True)
LINGERS = 180   # Seconds for which somebody goes on in the mood they were last heard in.
CAST = 3        # Which voices the characters in the settings belong to. Others are given new ones.
# Made by earlier versions for voices that are gone: 350 MB, and 8 GB and more with the expressive one.
LEFTOVERS = ('kokoro-multi-lang-v1_0', 'studio-040', 'studio-model', 'hub', 'numba', 'audio', 'voices.part', 'planned.json', 'Studio-setup.log')
FOLDERS = re.compile(r'(?:\b[A-Za-z]:|(?<![\w.\\/]))[\\/]+(?! )(?:[^\\/:*?"<>|\n]+[\\/]+)+')    # Of a path, up to the file name.
GREETING = 'Well met, traveller. The road is long, but you need not walk it in silence.'


def chime():
    """Two soft notes, as 16-bit samples."""
    import numpy as np
    t = np.arange(RATE*9//20)/RATE
    notes = [np.sin(2*np.pi*f*t)*np.minimum(1, t/.01)*np.exp(-t*6) for f in (523.25, 783.99)]
    return (np.concatenate(notes)*11000).astype('<i2').tobytes()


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
        for key in ('group', 'style', 'lore'):      # Choices for everybody in versions up to 0.6. Nothing shows or changes them any more.
            self.prefs.pop(key, None)
        for key, value in DEFAULTS.items():
            self.prefs.setdefault(key, value)
        self.prefs['shortcuts'] = controls.complete(self.prefs.get('shortcuts'))
        if not controls.valid(self.prefs['shortcuts']):
            self.prefs['shortcuts'] = controls.DEFAULT.copy()
        self.engine = voice.Engine(root)
        self.player = Player(sink or (lambda: live_audio.open_output(self.prefs.get('studio_device'))), self.event)
        self.player.volume = self.prefs['volume']
        self.narrator = Narrator(self.engine, self.player, self.event)
        self.narrator.rules = self.prefs.get('words', {})
        self.library = quest_index.Library(root)
        self.watcher = Watcher(root, self.event, self.library)
        self.apply_region()
        self.watcher.learning = self.prefs['learning']
        self.watcher.spot = self.prefs.get('spot')
        self.moods = {}                     # Who was heard when, and what they felt at the end.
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
        self.leftovers = 0                  # Bytes that earlier versions left behind.
        self.closed = False
        self.preparing = threading.Lock()
        self.writing = threading.Lock()
        self.unsaved = threading.Event()
        if self.prefs.pop('button_why', '') and not self.prefs['button']:       # Version 0.9.4 was too careful.
            self.prefs['button'] = True
        self.recast()

    # ---- starting up -------------------------------------------------------
    def recast(self):
        """Everybody who was met with other voices gets one of these, by who they are. Nobody is forgotten."""
        if self.prefs.get('cast') == CAST:
            return
        notes = self.prefs.get('cast_notes', {})
        # Very early versions kept no more than a name and a voice.
        met = [(notes.get(key, {}).get('name') or key, notes.get(key, {})) for key in {**self.prefs.get('assignments', {}), **notes} if key]
        for key in ('assignments', 'cast_notes', 'recent', 'narrator_pitch', 'studio_cast', 'recent_actors', 'trail', 'quality', 'prepare'):
            self.prefs.pop(key, None)
        self.prefs.update(cast=CAST, narrator=NARRATOR)
        self.library.look_up([name for name, _ in met])
        for name, note in met:
            group, style, register = self.hints(name)
            chosen = note.get('group', 'Any'), note.get('style', 'Any')
            hints = (chosen[0] if chosen[0] in ensemble.GROUPS[1:] else group, chosen[1] if chosen[1] in ('Male', 'Female') else style,
                     note['register'] if note.get('register') in ensemble.REGISTERS else register)
            remember(name, self.prefs, hints=hints, mode=note.get('mode') or 'Follow dialogue', pool=CASTING)

    def start(self, audio=True):
        for left in [*self.root.glob('unfinished-*'), *self.engine.cache.glob('unfinished-*'),
                     *self.engine.troupe.folder.glob('unfinished-*')]:     # From a start that was cut short.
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
            voice.mend(self.root)       # A file can be damaged after its download, by a power cut for example.
            if not voice.installed(self.root):
                self.progress('Downloading voices', 0.)
                voice.install(self.root, self.progress)
            self.progress('Opening the voices')
            opened, failed = threading.Event(), []
            def warm():
                try:
                    self.engine.warm(self.prefs['narrator'])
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
        try:
            if not self.library.complete:       # Or it is from an earlier version and lacks something.
                self.library.install(self.progress)
        except Exception:
            # Speech works without it. It is tried again on the next start.
            self.tell('note', 'The quest library could not be downloaded. Names may be less reliable for now.')
        self.step = None
        self.leftovers = self.weigh()
        self.tell('state')

    def weigh(self):
        """How much space the old voices still take."""
        size, shared = 0, {}
        for path in self.old_files():
            for file in [path] if path.is_file() else path.rglob('*') if path.is_dir() else ():
                try:
                    about = file.lstat()
                    if stat.S_ISDIR(about.st_mode):
                        continue
                    if about.st_nlink > 1:      # One file in several folders. It is gone when the last of them is.
                        left = shared.get((about.st_dev, about.st_ino), about.st_nlink)-1
                        shared[about.st_dev, about.st_ino] = left
                        if left:
                            continue
                    size += about.st_size
                except OSError:
                    pass
        return size

    def old_files(self):
        """The downloads of the expressive voice went through a folder that the setup of this app uses too."""
        had = any((self.root/name).exists() for name in ('studio-040', 'studio-model'))
        return [*(self.root/name for name in LEFTOVERS+('download-cache',)*had), *self.root.glob('damaged-model-*')]

    def clear_leftovers(self):
        """Delete the old voices, and nothing else."""
        def work():
            for path in reversed(self.old_files()):     # That folder first, while it can be told that it is wanted.
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        pass        # In use. It can be tried again.
            self.leftovers = self.weigh()
            self.tell('state')
        threading.Thread(target=work, name='clearing', daemon=True).start()

    @staticmethod
    def explain(exc):
        text = str(exc)
        if access.denied(exc):
            return ('Windows does not let this app read its own voices. That happens when it was once started as '
                    'administrator. Repairing it takes one confirmation by Windows.')
        if isinstance(exc, OSError) and ('urlopen' in text or 'timed out' in text or 'getaddrinfo' in text):
            return 'The download needs an internet connection. Check it, then try again.'
        if getattr(exc, 'errno', None) == 28:
            return 'There is not enough free disk space. About 500 MB are needed.'
        return text or 'Something went wrong while preparing the voices.'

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
            key = self.prefs['shortcuts'][8]
            return 'listening', 'A quest is waiting', 'Press the button on the quest window'+(f' or {key}' if key != 'Off' else '')+' to hear it.'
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
            if self.voices_ready and not self.repeated(text, name):
                self.narrator.prepare(self.request(text, name, save=False))
        elif kind == 'made':
            self.stage = self.stage if self.stage == 'played' else 'made'
        elif kind == 'line':
            self.current, self.stage, self.silent = value[0], 'played', ''
            self.tell('line', value)
        elif kind in ('silent', 'rendered'):
            if kind == 'silent' and self.testing == 'running':      # Nobody has taken the two notes.
                self.testing = 'failed'
                self.tell('state')
            if not self.narrator.busy and self.current:
                self.current = None
                self.tell('state')
        elif kind == 'error':
            self.tell('note', 'A line could not be spoken. '+str(value))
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

    # ---- dialogue ----------------------------------------------------------
    def repeated(self, text, name='', line=0):
        """Already being spoken, or about to be. Slightly different recognition must not restart it.

        What makes way for another quest does not count, because whoever goes back to it wants to hear it.
        The tasks on a board can differ in a single word, but the library tells them apart.
        """
        return any(not r.sample and not (line and r.line and line != r.line) and vision.echoes(text, r.text)
                   and not vision.another(name, r.name) for r in self.narrator.promised)

    def dialogue(self, text, name, manual, started, line=0, more=False):
        """more: it goes on from what was given before, after scrolling for example."""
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
        request.on_play, request.line, request.more = heard, line, more
        with self.lock:
            self.pending = None
        if manual or not (self.prefs['ask'] or self.prefs['wait']):
            self.begin(request, line, manual)
            return
        with self.lock:
            self.pending = request, line
        self.narrator.prepare(request)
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
        rest = request.more and self.narrator.promised or line and any(
            r.line == line and vision.shared(request.text, r.text) < .3 for r in self.narrator.promised)
        self.speak(request, 'now' if manual or sample or self.player.paused else 'queue' if rest else self.prefs['policy'])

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
        """The button on the quest window, and the shortcut that does the same: read it, or be quiet."""
        if self.let_go():
            return
        if self.narrator.promised and not self.player.paused:
            self.stop()
        else:
            self.watcher.ask('read')

    def hints(self, name):
        group, style, register = suggest(name, self.prefs)
        if group == 'Any' and self.prefs.get('lore', True):
            group = people(name, self.library.haunts(name))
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
            sid, register, mode = remember(name, prefs, hints=hints, pool=CASTING)
            pitch = notes.get(key, {}).get('pitch', 0.)
        else:
            sid, register, mode = remember('', prefs)
            pitch = prefs.get('narrator_pitch', 0.)
        note = prefs.get('cast_notes', {}).get(key, {}) if key else {}
        said = self.moods.get(key)
        request = Request(text, sid, name, pitch, mode, prefs['intensity']/100, max(.75, min(1.3, prefs['speed'])),
                          feelings.temper(note.get('name', name) if key else '', note.get('group', 'Any') if key else 'Narrator',
                                          register, note.get('style', 'Any')),
                          # The same words again sound the same again.
                          None if not said or time.monotonic()-said[1] > LINGERS else
                          said[0].before if said[0].text == text else said[0].feeling or said[0].before)
        if save:
            self.moods[key] = request, time.monotonic()     # The narrator notes the feeling at its end in it.
        return request

    def speak(self, request, policy='now', remember=True):
        if not self.voices_ready:
            self.tell('note', 'The voices are still being prepared.')
            return
        if not request.text.strip() or len(request.text) > 6000:
            return
        if remember:
            self.history.appendleft(request)
        self.stage, self.latest = 'read', request
        if self.testing == 'running':
            self.testing = ''       # The two notes had to make way.
        self.narrator.say(request, policy)      # Before the slow parts.
        if remember:
            self.tell('history')
            self.save_soon()
        self.tell('state')

    def replay(self, request=None):
        request = request or (self.history[0] if self.history else None)
        if request:
            self.speak(self.request(request.text, request.name), remember=False)

    def preview(self, name='', text=None):
        """Audition a character as they will sound in the game."""
        said = ''
        for sentence, _ in feelings.sentences(next((r.text for r in self.history if name and r.name == name), '')):
            if said and len(said)+len(sentence) > 220:
                break
            said += ' '+sentence
        request = self.request(text or said.strip() or GREETING, name, save=False)
        request.sample = True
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
        if self.player.paused:
            self.stop()
        self.player.add(Clip(chime(), on_start=heard))
        self.tell('state')

    # ---- characters --------------------------------------------------------
    @locked
    def characters(self):
        notes = self.prefs.get('cast_notes', {})
        found = []
        for key, sid in self.prefs.get('assignments', {}).items():
            if valid(sid):
                info = notes.get(key, {})
                found.append(dict(key=key, name=info.get('name', key), sid=sid, pitch=info.get('pitch', 0.),
                                  group=info.get('group', 'Any'), register=info.get('register', 'Balanced'),
                                  manual=info.get('manual', True)))
        return sorted(found, key=lambda c: c['name'].casefold())

    @locked
    def character(self, name):
        """The same details for anyone, met or not. An empty name is the narrator."""
        key = key_for(name, self.prefs)
        info = self.prefs.get('cast_notes', {}).get(key, {})
        if not key:
            return dict(key='', name='', sid=cast('', self.prefs), pitch=self.prefs.get('narrator_pitch', 0.),
                        group='Narrator', register=self.prefs.get('narrator_register', 'Balanced'), manual=True)
        hints = group, _, register = self.hints(name)
        held = self.prefs.get('assignments', {}).get(key)
        # Whoever was not met yet is shown with the voice they will get.
        return dict(key=key, name=info.get('name', name), sid=held if valid(held) else ensemble.propose(key, self.prefs, hints, pool=CASTING),
                    pitch=info.get('pitch', ensemble.build(key, group)), group=info.get('group', group),
                    register=info.get('register', register), manual=info.get('manual', False))

    @locked
    def assign(self, name, sid=None, pitch=None):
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
        self.save_soon()
        self.tell('cast')

    @locked
    def another(self, name):
        """Suggest the next voice that suits this character, without repeating the last few."""
        now = self.character(name)
        key = now['key']
        tried = self.tried.setdefault(key, deque(maxlen=12))
        tried.append(now['sid'])
        style = self.prefs.get('cast_notes', {}).get(key, {}).get('style') or self.hints(name)[1]
        if style not in ('Male', 'Female'):
            style = 'Female' if now['sid'] in ensemble.FEMALE else 'Male' if key else 'Any'
        pool = [s for s in CASTING if s not in tried] or CASTING
        sid = ensemble.propose(name or 'narrator', self.prefs, (now['group'], style, now['register']), now['sid'], pool)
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
        self.save_soon()
        self.tell('cast')

    @locked
    def forget(self, name):
        ensemble.forget(name, self.prefs)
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

    def recall(self):
        """The file could not be read at the start, perhaps because it was locked. Whoever is in it is not forgotten."""
        found, _ = runtime_state.read_settings(self.path)
        with self.lock:
            for key in ('words',)+('assignments', 'cast_notes')*(found.get('cast') == self.prefs['cast']):
                if found.get(key):
                    self.prefs[key] = {**found[key], **self.prefs.get(key, {})}
            self.narrator.rules = self.prefs.get('words', {})

    def save(self):
        with self.writing:
            self.unsaved.clear()
            if self.recovered:
                self.recall()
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
                with temp.open('w', encoding='utf-8') as out:
                    out.write(payload)
                    out.flush()
                    os.fsync(out.fileno())      # Or a power cut could leave nothing but the name of the file.
                temp.replace(self.path)
                self.saved = payload
            except (OSError, ValueError) as exc:
                self.tell('note', 'Settings could not be saved. '+str(exc))

    # ---- optional extras ---------------------------------------------------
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
                 'add-on': ask(lambda: f'wrote {heard} s ago' if isinstance(heard := screen.addon(), int) else heard), 'quest library': self.library.ready, 'voices made': f'{self.engine.pace:.1f} times as fast as they are heard',
                 'cause': self.cause or 'none', 'closed files': ask(lambda: [p.name for p in access.locked(self.root)]),
                 'processor threads': os.cpu_count(), 'free memory': f'{voice.free_memory()/1e9:.1f} GB', **ask(screen.facts)}
        return self.nameless('\n'.join(f'{k}: {v}' for k, v in facts.items()))

    @staticmethod
    def nameless(text):
        """Errors may name a file, and the folders around it name the person."""
        text = FOLDERS.sub('', text)
        for name in {os.path.basename(os.path.expanduser('~')), os.environ.get('USERNAME')}:
            if name:
                text = re.sub(rf'(?<!\w){re.escape(name)}(?!\w)', 'user', text, flags=re.I)
        return text

    def save_report(self, version, extra=''):
        """The report with the last readings and their pictures, as a file the user can send. Returns its path."""
        from PIL import Image
        folder = self.root/'reports'
        folder.mkdir(exist_ok=True)
        path = folder/time.strftime('LOTRO Voice %Y-%m-%d %H-%M.zip')
        facts = self.nameless(f'{self.report(version)}\n{extra}'.strip())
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

    def close(self):
        self.closed = True
        self.save()
        self.watcher.close()
        self.narrator.close()
        self.player.close()
        self.unsaved.set()
        self.engine.shelf.flush()
        self.library.close()


def data_folder():
    from pathlib import Path
    base = os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return Path(base)/'LOTRO Voice Next'
