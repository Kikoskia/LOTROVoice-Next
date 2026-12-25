"""LOTRO Voice Next, Windows community preview."""
import screen
import tkinter as tk
from tkinter import ttk, messagebox
import ctypes
from ctypes import wintypes
from pathlib import Path
import json
import os
import time
import tempfile
import wave
import queue
import threading
import asyncio

import voice
from dialogue import Pipeline, cast, clean, pronounce, identity, StableText, POOLS

ROOT = Path(os.environ['LOCALAPPDATA']) / 'LOTRO Voice Next'
PREFS = ROOT / 'settings.json'
WINMM = ctypes.WinDLL('winmm')
BLUE, INK, MUTED, GOLD, PAPER = '#172f35', '#18393a', '#48615d', '#f1ce82', '#f6f4ed'


def audio_command(command):
    out = ctypes.create_unicode_buffer(128)
    code = WINMM.mciSendStringW(command, out, 128, None)
    if code:
        WINMM.mciGetErrorStringW(code, out, 128)
        raise OSError(out.value)
    return out.value


class App:
    def __init__(self, root):
        self.root = root
        ROOT.mkdir(parents=True, exist_ok=True)
        self.events = queue.Queue()
        try:
            self.prefs = json.loads(PREFS.read_text('utf-8'))
            if not isinstance(self.prefs, dict):
                raise ValueError()
        except (ValueError, OSError):
            self.prefs = {}
        self.engine = voice.Engine(ROOT)
        self.pipeline = Pipeline(self.engine, self.play, self.status)
        self.stable = StableText()
        self.selection = None
        self.busy = self.downloading = False
        self.last = None
        self.automatic = tk.BooleanVar(value=False)
        self.group = tk.StringVar(value=self.prefs.get('group', 'Any'))
        self.style = tk.StringVar(value=self.prefs.get('style', 'Any'))
        self.speed = tk.DoubleVar(value=self.prefs.get('speed', 1.0))
        self.level = tk.DoubleVar(value=self.prefs.get('volume', 85))
        self.volume = round(self.level.get())
        self.speaker = tk.StringVar()
        self.selected = tk.StringVar(value=voice.NAMES[self.prefs.get('narrator', 26)])
        self.note = tk.StringVar()
        self.readout = tk.StringVar(value='Ready to audition a voice')
        self.range_text = tk.StringVar(value='Area saved' if self.prefs.get('region') else 'Choose a text area in LOTRO')
        self.build()
        self.refresh()
        threading.Thread(target=self.listen,daemon=True).start()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(55, self.tick)
        root.after(900, self.scan)

    def build(self):
        r = self.root
        r.title('LOTRO Voice Next  •  Community preview')
        r.geometry('780x710')
        r.minsize(720, 685)
        r.configure(bg=PAPER)
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', font=('Segoe UI', 11), background=PAPER, foreground=INK)
        style.configure('TButton', padding=(12, 8), background='#e4e9e2', borderwidth=0)
        style.map('TButton', background=[('active', '#cfdbd4')])
        style.configure('Action.TButton', background='#236355', foreground='white')
        style.map('Action.TButton', background=[('active', '#174b40')])
        style.configure('TNotebook.Tab', padding=(18, 9))
        style.map('TNotebook.Tab', background=[('selected', '#fcfbf6')])
        style.configure('TNotebook', borderwidth=0)
        style.configure('TCombobox', padding=5)
        style.configure('TEntry', padding=5)
        top = tk.Frame(r, bg=BLUE, padx=24, pady=16)
        top.pack(fill='x')
        tk.Label(top, text='LOTRO Voice Next', fg=GOLD, bg=BLUE, font=('Georgia', 21)).pack(side='left')
        self.install = ttk.Button(top, command=self.download)
        self.install.pack(side='right')
        bottom = tk.Frame(r, bg=BLUE, padx=22, pady=12)
        bottom.pack(side='bottom', fill='x')
        tk.Label(bottom, textvariable=self.note, fg='white', bg=BLUE, justify='left',
                 anchor='w', wraplength=665, font=('Segoe UI', 10)).pack(fill='x')
        line = ttk.Frame(r, padding=(24, 10))
        line.pack(side='bottom', fill='x')
        self.pause_button = ttk.Button(line, text='Pause', command=self.pause)
        self.pause_button.pack(side='left')
        ttk.Button(line, text='Stop', command=self.stop).pack(side='left', padx=8)
        ttk.Label(line, text='Volume').pack(side='left', padx=(16,5))
        ttk.Scale(line, from_=0, to=100, variable=self.level, command=self.set_level).pack(side='left', fill='x', expand=True)
        ttk.Button(line, text='Replay', command=self.replay).pack(side='right', padx=(12,0))
        book = ttk.Notebook(r)
        book.pack(fill='both', expand=True, padx=22, pady=(16,0))
        a, b, d = [ttk.Frame(book, padding=14) for _ in range(3)]
        for frame, title in [(a,'Voices'),(b,'In game'),(d,'Pronunciation')]:
            book.add(frame, text=title)
        def label(parent, title, head=False):
            ttk.Label(parent, text=title, wraplength=635, justify='left',
                font=('Segoe UI Semibold', 13) if head else ('Segoe UI', 10),
                foreground=INK if head else MUTED).pack(anchor='w', pady=(7,4))
        def row(parent):
            box = ttk.Frame(parent)
            box.pack(fill='x', pady=5)
            return box
        label(a, 'Voice audition', True)
        box = row(a)
        ttk.Combobox(box, values=voice.NAMES, state='readonly', textvariable=self.selected,
                     width=15).pack(side='left')
        ttk.Label(box, text='Pace').pack(side='left', padx=(15,5))
        self.pace = ttk.Label(box, width=6)
        self.pace.pack(side='right')
        ttk.Scale(box, from_=.80, to=1.20, variable=self.speed,
            command=lambda v:self.pace.configure(text=f'{float(v):.2f}x')).pack(side='left', expand=True, fill='x')
        self.pace.configure(text=f'{self.speed.get():.2f}x')
        self.sample = tk.Text(a, height=4, wrap='word', padx=12, pady=9, font=('Georgia',12),
            bg='white', fg=INK, relief='flat', highlightthickness=1, highlightbackground='#bacac4')
        self.sample.insert('1.0',voice.SAMPLES[0][1])
        self.sample.pack(fill='both', expand=True, pady=5)
        box = row(a)
        ttk.Button(box, text='Play sample', style='Action.TButton', command=self.preview).pack(side='left')
        ttk.Button(box, text='Use for unnamed dialogue', command=self.default).pack(side='left', padx=8)
        label(a, 'Remember a character', True)
        label(a, 'Enter a name or read a quest with the optional plugin. Choose a voice above and save it.')
        box = row(a)
        ttk.Entry(box, textvariable=self.speaker).pack(side='left', expand=True, fill='x')
        ttk.Button(box, text='Save voice', command=self.bind).pack(side='left', padx=7)
        ttk.Button(box, text='Forget', command=lambda:self.bind(True)).pack(side='left')
        ttk.Label(a, textvariable=self.readout, wraplength=620, foreground=MUTED).pack(anchor='w', pady=5)
        label(b,'Read the quest window',True)
        label(b,'Use windowed or borderless mode. Open a quest and point to the upper left of the dialogue text. Press Ctrl + Shift + F7. Point to the lower right of the text and press the same keys again. Exclude the title and buttons.')
        ttk.Label(b, textvariable=self.range_text, foreground='#236355').pack(anchor='w',pady=5)
        label(b,'Ctrl + Shift + F8 reads the selected area. F9 with the same modifiers toggles automatic reading. Ctrl + Shift + F10 stops playback.')
        ttk.Checkbutton(b, text='Read automatically while LOTRO is active', variable=self.automatic, command=self.reset).pack(anchor='w', pady=5)
        label(b,'Automatic reading can also pick up unrelated text in this rectangle. It starts off each session.')
        label(b,'Automatic casting for named speakers',True)
        box = row(b)
        for var, choices in [(self.group,list(POOLS)),(self.style,['Any','Male','Female'])]:
            ttk.Combobox(box, values=choices, textvariable=var, width=12,state='readonly').pack(side='left',padx=(0,8))
        ttk.Button(box, text='Install name plugin',command=self.plugin).pack(side='left')
        label(b,'After installing, enter /plugins load VoiceNext in LOTRO. Without the plugin, the narrator reads every line. The casting filters are preferences and do not identify NPC ancestry or gender.')
        label(d,'Pronunciation dictionary',True)
        label(d,'Write one replacement per line, such as Aelwyn = Ayl win. Replacements apply only to whole words and phrases in spoken text. The original spelling stays on screen.')
        self.words = tk.Text(d, height=8, font=('Consolas',12), wrap='word', padx=10, pady=10)
        self.words.insert('1.0','\n'.join(k+' = '+v for k,v in self.prefs.get('words',{}).items()))
        self.words.pack(fill='both',expand=True,pady=8)
        box = row(d)
        ttk.Button(box, text='Save pronunciations', command=self.save_words, style='Action.TButton').pack(side='left')
        ttk.Button(box, text='Open local data', command=lambda:os.startfile(ROOT)).pack(side='right')
        label(d,'Audio is cached locally, up to about 512 MiB. You can remove the audio folder while the app is closed. Screen images are processed in memory.')

    def refresh(self):
        ok = voice.installed(ROOT)
        self.install.configure(text='Voices ready' if ok else 'Download voices', state='disabled' if ok else 'normal')
        self.note.set('Ready. Choose a voice and play a sample.' if ok else 'Download the voice library once to get started.')
        self.downloading = False

    def save(self):
        self.prefs.update(group=self.group.get(),style=self.style.get(),volume=self.volume,speed=round(self.speed.get(),2))
        temp = PREFS.with_suffix('.tmp')
        temp.write_text(json.dumps(self.prefs, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(PREFS)

    def status(self, text):
        self.events.put(('note', text))

    def download(self):
        if self.downloading or not messagebox.askyesno('Local voice library',
                'Download the Kokoro voice pack from the sherpa-onnx project on GitHub? The download is about 350 MB. Allow 1 GB of free space during setup. Speech runs locally.'):
            return
        self.downloading = True
        self.install.configure(state='disabled')
        self.note.set('Connecting to the voice library...')
        def worker():
            try:
                voice.install(ROOT, self.status)
                self.events.put(('refresh', None))
            except Exception as e:
                self.events.put(('refresh',None))
                self.status('Download failed. '+str(e))
        threading.Thread(target=worker,daemon=True).start()

    def plugin(self):
        if messagebox.askyesno('Optional name plugin','Add VoiceNext to the LOTRO Documents plugin folder? Selected target names, including player names, will be written to your local Script.log.'):
            try:
                screen.install_plugin()
                self.note.set('Plugin installed. In LOTRO enter /plugins load VoiceNext')
            except OSError as e:
                self.note.set(str(e))

    def set_level(self, level):
        self.volume = round(float(level))

    def default(self):
        self.prefs['narrator'] = voice.NAMES.index(self.selected.get())
        self.save()
        self.note.set('Narrator saved as '+self.selected.get())

    def bind(self, forget=False):
        name = identity(self.speaker.get())
        if not name:
            self.note.set('Enter a character name first.')
            return
        saved = self.prefs.setdefault('assignments',{})
        if forget:
            saved.pop(name, None)
            self.note.set('Automatic casting restored for '+name)
        else:
            saved[name] = voice.NAMES.index(self.selected.get())
            self.note.set('Saved '+self.selected.get()+' for '+name)
        self.save()

    def save_words(self):
        result = {}
        for i, line in enumerate(self.words.get('1.0','end').splitlines(),1):
            if line.strip():
                key, _, value = line.partition('=')
                if not key.strip() or not value.strip():
                    self.note.set(f'Line {i} needs a name and a pronunciation separated by =')
                    return
                result[key.strip()] = value.strip()
        self.prefs['words'] = result
        self.save()
        self.note.set('Saved pronunciations. Try a sample on the Voices tab.')

    def preview(self):
        self.stop()
        self.say(self.sample.get('1.0','end').strip(),voice.NAMES.index(self.selected.get()))

    def replay(self):
        if self.last:
            self.stop()
            self.say(*self.last)

    def say(self, text, sid):
        if not voice.installed(ROOT):
            self.note.set('Download voices first.')
            return
        if not text or len(text) > 6000:
            self.note.set('Select between 1 and 6,000 characters.')
            return
        self.last = text, sid
        self.note.set('Preparing '+voice.NAMES[sid]+'…')
        self.pipeline.submit(pronounce(text,self.prefs.get('words',{})),sid,round(self.speed.get(),2))

    def play(self, path, sid, cancelled, paused):
        if cancelled():
            return
        # Scale only our own audio. Never touch the user's system mixer.
        import numpy as np
        with wave.open(str(path),'rb') as source:
            params = source.getparams()
            data = np.frombuffer(source.readframes(source.getnframes()),'<i2')
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            clip = Path(temp) / 'speech.wav'
            with wave.open(str(clip),'wb') as out:
                out.setparams(params)
                out.writeframes((data * (self.volume / 100.0)).astype('<i2').tobytes())
            self.play_clip(clip, sid, cancelled, paused)

    def play_clip(self, path, sid, cancelled, paused):
        audio_command(f'open "{path}" type waveaudio alias lvnspeech')
        try:
            if cancelled():
                return
            self.status('Playing '+voice.NAMES[sid])
            audio_command('play lvnspeech')
            held = False
            while not cancelled():
                if paused.is_set() != held:
                    held = not held
                    audio_command(('pause' if held else 'resume')+' lvnspeech')
                if not held and audio_command('status lvnspeech mode') == 'stopped':
                    break
                time.sleep(.04)
        finally:
            audio_command('close lvnspeech')
        if not cancelled():
            self.status('Ready.')

    def pause(self):
        flag = self.pipeline.paused
        if flag.is_set():
            flag.clear()
            self.pause_button.configure(text='Pause')
        else:
            flag.set()
            self.pause_button.configure(text='Resume')

    def stop(self):
        self.pipeline.stop()
        self.pause_button.configure(text='Pause')
        self.note.set('Stopped.')
        self.generation = getattr(self,'generation',0)+1

    def reset(self):
        self.stable = StableText()
        self.stop()
        self.note.set('Automatic reading enabled.' if self.automatic.get() else 'Automatic reading off.')

    def hotkey(self, vk):
        if vk == 121:
            self.stop()
            return
        g = screen.game()
        if not g:
            return
        if vk == 118:
            try:
                point = screen.cursor(g)
                if not self.selection:
                    self.selection = point
                    self.range_text.set('First corner saved. Select the opposite corner.')
                    self.root.bell()
                    self.stop()
                else:
                    x,y = self.selection
                    a,b = point
                    self.selection = None
                    if abs(x-a)*g[3]<90 or abs(y-b)*g[4]<30:
                        raise ValueError('Area too small. Please select both corners again.')
                    self.prefs['region'] = [min(x,a),min(y,b),max(x,a),max(y,b)]
                    self.save()
                    self.reset()
                    self.range_text.set('Area saved. Press Ctrl + Shift + F8 in LOTRO to read.')
                    self.root.bell()
            except ValueError as exc:
                self.range_text.set(str(exc))
        elif vk == 119:
            self.capture(True)
        elif vk == 120:
            self.automatic.set(not self.automatic.get())
            self.reset()

    def capture(self, manual):
        if self.busy or self.selection:
            return
        region = self.prefs.get('region')
        if not region:
            self.note.set('Select the text area with Ctrl + Shift + F7 first.')
            return
        self.busy = True
        serial = getattr(self,'generation',0)
        def read():
            result = None
            try:
                g = screen.game()
                if g:
                    speaker = screen.npc()
                    image = screen.capture(region)
                    if image is not None:
                        text = clean(asyncio.run(screen.recognize(image)))
                        if screen.game() == g:
                            result = (text, speaker)
            except Exception as exc:
                self.status('Reading failed. '+str(exc))
            finally:
                self.events.put(('ocr',(serial, manual, result)))
        threading.Thread(target=read, daemon=True).start()

    def scan(self):
        if self.automatic.get() and screen.game():
            self.capture(False)
        self.root.after(850,self.scan)

    def listen(self):
        for vk in range(118,122):
            if not screen.user.RegisterHotKey(None,vk,0x4006,vk):
                self.status('Another app is using Ctrl + Shift + F'+str(vk-111))
        msg = wintypes.MSG()
        while screen.user.GetMessageW(ctypes.byref(msg),None,0,0) > 0:
            if msg.message == 0x0312:
                self.events.put(('key', msg.wParam))

    def tick(self):
        for _ in range(50):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind=='key':
                self.hotkey(value)
            elif kind=='note':
                self.note.set(value)
            elif kind=='refresh':
                self.refresh()
            elif kind=='ocr':
                self.busy = False
                serial, manual, result = value
                if not result or serial != getattr(self,'generation',0):
                    continue
                text, speaker = result
                if not manual and not self.stable.offer(text,speaker):
                    continue
                if not text:
                    self.note.set('No dialogue found. Check the selected area.')
                    continue
                self.speaker.set(speaker)
                self.prefs.update(group=self.group.get(),style=self.style.get())
                sid = cast(speaker, self.prefs)
                self.selected.set(voice.NAMES[sid])
                self.readout.set((speaker or 'Narrator')+'  /  '+voice.NAMES[sid]+'   '+text[:90])
                if manual:
                    self.stop()
                self.say(text,sid)
        self.root.after(55,self.tick)

    def close(self):
        self.stop()
        self.save()
        self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    App(root)
    root.mainloop()
