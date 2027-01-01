"""The companion itself, without any interface.

start() is the whole setup: it fetches what is missing, opens the voices,
prepares the GPU voice when there is one and begins listening for quests.
"""
from collections import deque
import functools
import json
import os
import shutil
import subprocess
import threading
import time

import controls
import direction
import ensemble
from ensemble import CASTING, cast, key_for, remember, suggest, valid
import live_audio
from narration import Narrator, Request
from player import Player
import quest_index
import runtime_state
import studio
import vision
import voice
from watcher import Watcher

DEFAULTS = dict(volume=85, speed=1., intensity=85, quality='Automatic', policy='switch', listen=True,
                learning=True, tray=True, use_region=False, lore=True, narrator=26)
REST = 1800     # Seconds without the game after which the GPU voice is unloaded.
GREETING = 'Well met, traveller. The road is long, but you need not walk it in silence.'


def open_output(name):
    """Resolve the saved device by name, because Windows renumbers devices."""
    found = live_audio.devices()
    plain = (name or '').split(' · ', 1)[-1]
    device = next((i for label, i in found.items() if name and label.split(' · ', 1)[-1] == plain), -1)
    return live_audio.Output(device)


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
        self.player = Player(sink or (lambda: open_output(self.prefs.get('studio_device'))), self.event)
        self.player.volume = self.prefs['volume']
        self.narrator = Narrator(self.engine, self.player, self.event, self.studio)
        self.narrator.rules = self.prefs.get('words', {})
        self.library = quest_index.Library(root)
        self.watcher = Watcher(root, self.event, self.library)
        self.apply_region()
        self.watcher.learning = self.prefs['learning']
        self.watcher.spot = self.prefs.get('spot')
        self.planned = {}                   # Voices picked ahead of a first meeting.
        self.history = deque(maxlen=40)     # This session only. Never written to disk.
        self.current = None
        self.tried = {}
        self.listening = False
        self.voices_ready = False
        self.early = None
        self.step = None                    # (text, fraction) while something is being prepared
        self.problem = ''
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
        for left in self.root.glob('unfinished-*'):     # From a start that was cut short.
            shutil.rmtree(left, ignore_errors=True)
        if audio:
            self.player.start()
        threading.Thread(target=self.keep_saving, name='settings', daemon=True).start()
        self.watcher.start()
        if self.prefs['listen']:
            self.listen(True)
        self.retry()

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
        self.problem = ''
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
            self.step = None
            self.tell('ready')
            self.narrator.sometime(self.engine.exercise)
            self.get_ready()
            if early and time.monotonic()-early[3] < 60:
                self.dialogue(*early)
        except Exception as exc:
            self.step = None
            self.problem = self.explain(exc)
            self.tell('state')
            return
        self.start_studio()
        try:
            if not self.library.ready:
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
        if self.player.paused:
            return 'held', 'Speech paused', 'Press play to carry on where you left off.'
        if self.current:
            return 'speaking', 'Speaking', self.current.name or 'Narrator'
        if not self.listening:
            return 'off', 'Not listening', 'Quests stay silent until you turn listening on.'
        if self.watcher.state == 'problem':
            return 'problem', 'Cannot read the game', self.watcher.detail
        if self.watcher.state == 'watching':
            return 'listening', 'Listening for quests', 'Open a quest and it will be read aloud.'
        return 'waiting', 'Waiting for the game', 'Start or return to LOTRO. Listening begins by itself.'

    def event(self, kind, value=None):
        """Called from worker threads."""
        if kind == 'dialogue':
            self.dialogue(*value)
        elif kind == 'sighted':
            text, name = value
            if self.voices_ready and not self.expressive and not self.repeated(text):
                self.narrator.prepare(self.request(text, name, save=False))
        elif kind == 'line':
            self.current = value[0]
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
            self.tell('note', 'Waiting for your audio device. '+str(value))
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
    def repeated(self, text):
        """Already being spoken. Slightly different recognition must not restart it."""
        playing = self.current or self.narrator.working
        return bool(playing and self.narrator.busy and vision.echoes(text, playing.text))

    def dialogue(self, text, name, manual, started, line=0):
        with self.lock:
            if not self.voices_ready:
                self.early = text, name, manual, started, line      # Open before the voices were.
                return
        if not manual and self.repeated(text):
            return
        monitor = self.watcher.monitor
        def heard():
            if monitor.active:
                monitor.counts['played'] += 1
                monitor.observed_latency.append(round(1000*(time.monotonic()-started)))
        request = self.request(text, name)
        request.on_play = heard
        self.speak(request, 'now' if manual else self.prefs['policy'])
        self.foresee(line)

    @locked
    def foresee(self, line):
        """Have the next lines of this quest ready before the player gets there."""
        guesses = []
        for text, name in self.library.ahead(line) if line else ():
            if '${' in text[:90]:       # Its opening holds something only the game knows.
                continue
            request = self.request(text, name, save=False)
            key = key_for(name, self.prefs)
            if key and not valid(self.prefs.get('assignments', {}).get(key)):
                # Whoever speaks it keeps the voice it was made with.
                if len(self.planned) > 200:
                    self.planned.clear()
                self.planned.setdefault(key, (request.sid, request.role))
            guesses.append(request)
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
            planned, role = self.planned.get(key, (None, None))
            if planned is not None and not valid(prefs.get('assignments', {}).get(key)):
                if role and key not in prefs.get('studio_cast', {}):
                    prefs.setdefault('studio_cast', {})[key] = {k: v for k, v in role.items() if k != 'engine'}
            else:
                planned = None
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
        self.narrator.say(request, policy)      # Before the slow parts.
        if remember:
            self.tell('history')
            self.save_soon()
        self.tell('state')

    def replay(self, request=None):
        request = request or (self.history[0] if self.history else None)
        if request:
            self.speak(self.request(request.text, request.name), remember=False)

    def preview(self, name='', sid=None, pitch=None, text=None):
        """Audition a voice before deciding on it."""
        said = next((r.text for r in self.history if name and r.name == name), '')
        request = self.request(text or said[:220] or GREETING, name, save=False)
        if sid is not None:
            request.sid, request.role = sid, None
        if pitch is not None:
            request.pitch = pitch
        self.speak(request, remember=False)

    def hold(self):
        """Pause or resume speech in place. Without speech there is nothing to hold."""
        self.player.pause(not self.player.paused and self.narrator.busy)
        self.tell('state')

    def stop(self):
        self.narrator.stop()
        self.current = None
        self.tell('state')

    def listen(self, on):
        self.listening = on
        self.watcher.set_active(on)
        self.get_ready()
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
        self.save_soon()
        if key not in ('volume', 'speed', 'intensity'):     # Sliders send dozens of these.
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
        self.engine.shelf.flush()
        self.library.close()


def data_folder():
    from pathlib import Path
    base = os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return Path(base)/'LOTRO Voice Next'
