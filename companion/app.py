"""LOTRO Voice Next, Windows community preview."""
import screen
import learning
import controls
import quest_panel
import runtime_state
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
import direction
import studio
import live_audio
from dialogue import speaker_name
from collections import Counter
from performance import MODES
from scenes import SCENES, COMMON
from ensemble import (REGISTERS, remember, forget as remove_voice, key_for,
                      propose, suggest, valid)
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
        self.scans = runtime_state.Scans()
        self.output = live_audio.Output()
        self.prefs,self.recovered = runtime_state.read_settings(PREFS)
        self.saved_json = None
        self.engine = voice.Engine(ROOT)
        self.studio = studio.Studio(self.engine,self.status)
        self.pipeline = Pipeline(self.engine, self.play, self.status, self.studio)
        self.variation = self.prefs.get('studio_cast',{}).get('',{}).get('variation',0)
        self.stable = StableText()
        self.selection = None
        self.downloading = False
        self.last = None
        self.quest = None
        self.automatic = tk.BooleanVar(value=False)
        self.group = tk.StringVar(value=self.prefs.get('group', 'Any'))
        self.style = tk.StringVar(value=self.prefs.get('style', 'Any'))
        self.speed = tk.DoubleVar(value=self.prefs.get('speed', 1.0))
        self.level = tk.DoubleVar(value=self.prefs.get('volume', 85))
        self.volume = round(self.level.get())
        self.speaker = tk.StringVar()
        self.selected = tk.StringVar(value=voice.NAMES[self.prefs.get('narrator', 26)])
        self.note = tk.StringVar()
        self.readout = tk.StringVar(value='Enter a name and choose Look up. Use Suggest voice after changing the filters.')
        self.range_text = tk.StringVar(value='Area saved' if self.prefs.get('region') else 'Try the Learn tab for hands-free quests')
        self.mode = tk.StringVar(value='Follow dialogue')
        self.register = tk.StringVar(value='Balanced')
        self.intensity = tk.DoubleVar(value=self.prefs.get('intensity', 85))
        self.lore = tk.BooleanVar(value=self.prefs.get('lore', True))
        self.locked = tk.StringVar()
        self.name_ocr = tk.BooleanVar(value=bool(self.prefs.get('name_region') and self.prefs.get('name_ocr',True)))
        self.role = tk.StringVar(value='Any')
        self.character_style = tk.StringVar(value='Any')
        self.search = tk.StringVar()
        self.scene = tk.StringVar(value='Comparison line')
        self.summary = tk.StringVar()
        self.cast_filter = tk.StringVar(value='Everyone')
        self.try_history = []
        self.keys = self.prefs.get('shortcuts')
        if not controls.valid(self.keys):
            self.keys = controls.DEFAULT.copy()
        self.key_status = tk.StringVar()
        self.key_changed = threading.Event()
        self.key_changed.set()
        self.picking = False
        self.pending_read = None
        self.build()
        self.refresh()
        if self.recovered:
            self.note.set('Recovered settings. The original will be backed up on save.')
        threading.Thread(target=self.listen,daemon=True).start()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.tick_id = root.after(55, self.tick)
        self.scan_id = root.after(900, self.scan)

    def build(self):
        r = self.root
        r.title('LOTRO Voice Next  •  0.7.0 preview')
        # Keep the audition and cast controls visible on short displays.
        w,h = r.winfo_screenwidth(),r.winfo_screenheight()
        r.tk.call('tk','scaling',min(float(r.tk.call('tk','scaling')),1.6,w/670,h/605))
        r.geometry(f'{min(w-26,940)}x{min(h-82,830)}')
        r.minsize(min(w-26,825), min(h-82,788))
        r.configure(bg=PAPER)
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('.', font=('Segoe UI', 11), background=PAPER, foreground=INK)
        style.configure('TButton', padding=(10, 6), background='#e4e9e2', borderwidth=0)
        style.map('TButton', background=[('active', '#cfdbd4')])
        style.configure('Action.TButton', background='#236355', foreground='white')
        style.map('Action.TButton', background=[('active', '#174b40')])
        style.configure('TNotebook.Tab', padding=(10, 9))
        style.map('TNotebook.Tab', background=[('selected', '#fcfbf6')])
        style.configure('TNotebook', borderwidth=0)
        style.configure('TCombobox', padding=5)
        style.configure('TEntry', padding=5)
        top = tk.Frame(r, bg=BLUE, padx=24, pady=11)
        top.pack(fill='x')
        tk.Label(top, text='LOTRO Voice Next', fg=GOLD, bg=BLUE, font=('Georgia', 21)).pack(side='left')
        self.install = ttk.Button(top, command=self.download)
        self.install.pack(side='right')
        bottom = tk.Frame(r, bg=BLUE, padx=22, pady=8)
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
        self.book = book
        a,b,c,d,e = [ttk.Frame(book, padding=12) for _ in range(5)]
        for frame, title in [(a,'Voices'),(e,'Acting'),(c,'Cast'),(b,'In game'),(d,'Pronunciation')]:
            book.add(frame, text=title)
        self.learning = learning.Learning(self,ROOT)
        def label(parent, title, head=False):
            ttk.Label(parent, text=title, wraplength=635, justify='left',
                font=('Segoe UI Semibold', 13) if head else ('Segoe UI', 10),
                foreground=INK if head else MUTED).pack(anchor='w', pady=(7,4))
        def row(parent):
            box = ttk.Frame(parent)
            box.pack(fill='x', pady=4)
            return box
        self.acting_tab(e,row,label)
        label(a, 'Audition a performance', True)
        box = row(a)
        self.voice_menu = ttk.Combobox(box, values=voice.NAMES, state='readonly',
                                      textvariable=self.selected, width=21, height=14)
        self.voice_menu.pack(side='left')
        ttk.Button(box, text='‹', width=3, command=lambda:self.step(-1)).pack(side='left',padx=4)
        ttk.Button(box, text='›', width=3, command=lambda:self.step(1)).pack(side='left')
        scenes = ['Comparison line'] + [s[0] for s in SCENES]
        pick = ttk.Combobox(box, state='readonly', values=scenes, textvariable=self.scene, width=19)
        pick.pack(side='right')
        pick.bind('<<ComboboxSelected>>', self.choose_scene)
        ttk.Label(box, text='Scene').pack(side='right',padx=5)
        box = row(a)
        ttk.Combobox(box, values=MODES, textvariable=self.mode, width=17,
                     state='readonly').pack(side='left')
        ttk.Label(box, text='Expression').pack(side='left', padx=(12,4))
        ttk.Scale(box, from_=0, to=100, variable=self.intensity, length=85).pack(side='left')
        ttk.Label(box, text='Pace').pack(side='left', padx=(12,4))
        self.pace = ttk.Label(box, width=6)
        self.pace.pack(side='right')
        ttk.Scale(box, from_=.8, to=1.2, variable=self.speed, length=80,
            command=lambda v:self.pace.configure(text=f'{float(v):.2f}x')).pack(side='left', expand=True, fill='x')
        self.pace.configure(text=f'{self.speed.get():.2f}x')
        self.sample = tk.Text(a, width=36, height=2, wrap='word', padx=12, pady=8, font=('Georgia',12),
            bg='white', fg=INK, relief='flat', highlightthickness=1, highlightbackground='#bacac4')
        self.sample.insert('1.0', COMMON)
        self.sample.pack(fill='both', expand=True, pady=4)
        box = row(a)
        ttk.Button(box, text='Play sample', style='Action.TButton', command=self.preview).pack(side='left')
        ttk.Button(box, text='Set narrator', command=self.default).pack(side='left', padx=7)
        ttk.Button(box, text='Compare another', command=self.compare).pack(side='right')
        label(a, 'Cast a character', True)
        box = row(a)
        entry = ttk.Entry(box, textvariable=self.speaker)
        entry.pack(side='left', expand=True, fill='x')
        entry.bind('<Return>',lambda event:self.lookup())
        ttk.Button(box, text='Look up', command=self.lookup).pack(side='left', padx=6)
        ttk.Button(box, text='Save voice', command=self.bind, style='Action.TButton').pack(side='left')
        ttk.Button(box, text='Forget', command=lambda:self.bind(True)).pack(side='left',padx=(6,0))
        box = row(a)
        for var, values in [(self.role,list(POOLS)),(self.character_style,['Any','Male','Female']),
                            (self.register,list(REGISTERS))]:
            ttk.Combobox(box, values=values, textvariable=var, width=12,
                         state='readonly').pack(side='left',padx=(0,6))
        ttk.Button(box, text='Suggest voice', command=self.suggest_voice).pack(side='right')
        ttk.Label(a, textvariable=self.readout, wraplength=635, foreground=MUTED).pack(anchor='w', pady=3)
        label(c, 'Your cast', True)
        label(c, 'Select a name to edit or audition it. Pin a speaker for quests where the target name is missing or wrong. A pin lasts until cleared or the app closes.')
        box = row(c)
        ttk.Entry(box, textvariable=self.search).pack(side='left',expand=True,fill='x')
        ttk.Combobox(box, textvariable=self.cast_filter, values=['Everyone','Automatic','Manual','Shared'],
                     width=12,state='readonly').pack(side='left',padx=8)
        ttk.Label(box, textvariable=self.summary).pack(side='left')
        box = row(c)
        self.roster = ttk.Treeview(box, columns=('name','voice','role','source','uses'), show='headings',
                                   height=6, selectmode='browse')
        for col, title, width in zip(self.roster['columns'],('Character','Voice','Role','Choice','Uses'),(175,174,98,96,52)):
            self.roster.heading(col,text=title)
            self.roster.column(col,width=width,minwidth=40)
        bar = ttk.Scrollbar(box, command=self.roster.yview)
        self.roster.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y')
        self.roster.pack(fill='both',expand=True)
        self.roster.bind('<Double-1>', self.open_entry)
        self.roster.bind('<Return>', self.open_entry)
        for value in (self.search,self.cast_filter):
            value.trace_add('write', self.refresh_cast)
        box = row(c)
        ttk.Button(box,text='Edit or listen',command=self.open_entry).pack(side='left')
        ttk.Button(box,text='Pin speaker',command=self.pin).pack(side='left',padx=8)
        ttk.Button(box,text='Clear pin',command=lambda:self.pin(True)).pack(side='left')
        ttk.Label(c,textvariable=self.locked,foreground='#236355').pack(anchor='w')
        ttk.Checkbutton(c,text='Use lore suggestions and link known aliases for new casting',
                        variable=self.lore,command=self.save).pack(anchor='w')
        label(c, 'Uses counts saved names sharing the exact profile. Changing a suggestion only takes effect after Save voice. Select Shared to find repeats.')
        self.refresh_cast()
        label(b,'Manual regions  ·  For hands-free quests, use Learn',True)
        label(b,'Choose Select text, switch to LOTRO and drag over the dialogue in the preview. Return to LOTRO to hear it once. A new selection ends Learn mode.')
        box = row(b)
        for text,action in [('Select text', self.select_text),('Select name',lambda:controls.picker(self,True)),
                            ('Read once',self.arm_read),('Shortcuts',self.edit_keys)]:
            ttk.Button(box,text=text,command=action).pack(side='left',padx=(0,6))
        ttk.Label(b,textvariable=self.range_text,foreground='#236355').pack(anchor='w',pady=4)
        ttk.Label(b,textvariable=self.key_status,wraplength=670).pack(anchor='w')
        ttk.Checkbutton(b, text='Read automatically while LOTRO is active', variable=self.automatic, command=self.reset).pack(anchor='w', pady=5)
        ttk.Checkbutton(b,text='Read the selected name area instead of the plugin',variable=self.name_ocr,command=self.reset).pack(anchor='w')
        label(b,'Automatic casting for named speakers',True)
        box = row(b)
        for var, choices in [(self.group,list(POOLS)),(self.style,['Any','Male','Female'])]:
            ttk.Combobox(box, values=choices, textvariable=var, width=12,state='readonly').pack(side='left',padx=(0,8))
        ttk.Button(box, text='Install name plugin',command=self.plugin).pack(side='left')
        label(b,'After installing, enter /plugins load VoiceNext in LOTRO. New names are saved locally. You can pin a name on Cast without the plugin. Otherwise unnamed lines use the narrator. Filters affect new assignments.')
        label(d,'Pronunciation dictionary',True)
        label(d,'Write one replacement per line, such as Aelwyn = Ayl win. Replacements apply only to whole words and phrases in spoken text. The original spelling stays on screen.')
        self.words = tk.Text(d, width=36, height=8, font=('Consolas',12), wrap='word', padx=10, pady=10)
        self.words.insert('1.0','\n'.join(k+' = '+v for k,v in self.prefs.get('words',{}).items()))
        self.words.pack(fill='both',expand=True,pady=8)
        box = row(d)
        ttk.Button(box, text='Save pronunciations', command=self.save_words, style='Action.TButton').pack(side='left')
        ttk.Button(box, text='Open local data', command=lambda:os.startfile(ROOT)).pack(side='right')
        label(d,'Audio is cached locally, up to about 512 MiB. You can remove the audio folder while the app is closed. Screen images are processed in memory.')

    def acting_tab(self, tab, row, label):
        self.routing = tk.StringVar(value=self.prefs.get('routing','Standard'))
        self.actors = {k:tk.StringVar(value=v) for k,v in
                       direction.profile('',26,self.prefs).items() if k in ('actor','role','mode','note','colour')}
        choice = self.prefs.get('engine','Live') if studio.accelerated(ROOT) else 'Classic'
        self.studio_busy = False
        self.backend = tk.StringVar(value=choice)
        self.timing = tk.StringVar(value='No Studio takes this session.')
        def row(parent):
            frame = ttk.Frame(parent)
            frame.pack(fill='x',pady=2)
            return frame
        label(tab,'Warm up before play. Live streams speech. Choose Buffered if playback stutters or Classic for the original runtime. Saved only uses Studio for actors you save here.')
        box = row(tab)
        self.setup_button = ttk.Button(box,text=self.setup_label(),
                                       command=self.setup_studio)
        self.setup_button.pack(side='left')
        ttk.Button(box,text='Warm up',command=self.prime).pack(side='left',padx=(6,0))
        ttk.Button(box,text='Release GPU',command=self.unload).pack(side='left',padx=6)
        route = ttk.Combobox(box,textvariable=self.routing,width=13,state='readonly',
                             values=['Standard','Saved only','All dialogue'])
        route.pack(side='right')
        route.bind('<<ComboboxSelected>>',self.change_route)
        ttk.Label(box,text='In game').pack(side='right',padx=6)
        box = row(tab)
        for title,var,options in [('Playback',self.backend,('Live','Buffered','Classic')),
                                  ('Vocal style',self.actors['colour'],list(direction.COLOURS))]:
            ttk.Label(box,text=title).pack(side='left',padx=(0,6))
            menu = ttk.Combobox(box,textvariable=var,values=options,state='readonly',width=13)
            menu.pack(side='left',padx=(0,14))
            if var is self.backend:
                menu.bind('<<ComboboxSelected>>',self.change_backend)
        box = row(tab)
        ttk.Label(box,text='Studio output').pack(side='left',padx=(0,6))
        devices = live_audio.devices()
        selected = self.prefs.get('studio_device')
        self.output_name = tk.StringVar(value=selected if selected in devices else next(iter(devices)))
        self.output_device = devices[self.output_name.get()]
        sink = ttk.Combobox(box,textvariable=self.output_name,values=list(devices),state='readonly')
        sink.pack(side='left',expand=True,fill='x')
        def select_device(event):
            self.stop()
            self.output_device = devices[self.output_name.get()]
            self.prefs['studio_device'] = self.output_name.get()
            self.save()
        sink.bind('<<ComboboxSelected>>',select_device)
        label(tab,'Look up a name or leave it blank for the narrator. Choose a style, voice, role and delivery.')
        box = row(tab)
        field = ttk.Entry(box,textvariable=self.speaker)
        field.pack(side='left',expand=True,fill='x')
        field.bind('<Return>',lambda e:self.lookup())
        ttk.Button(box,text='Look up',command=self.lookup).pack(side='left',padx=5)
        ttk.Button(box,text='Save actor',command=self.save_actor,style='Action.TButton').pack(side='left')
        ttk.Button(box,text='Remove actor',command=lambda:self.save_actor(True)).pack(side='left',padx=5)
        box = row(tab)
        for k,options in [('actor',direction.ACTORS),('role',list(direction.REGIONS)),('mode',direction.MODES)]:
            ttk.Combobox(box,textvariable=self.actors[k],state='readonly',width=15,
                         values=options).pack(side='left',expand=True,fill='x',padx=(0,5))
        box = row(tab)
        ttk.Label(box,text='Acting note').pack(side='left',padx=(0,8))
        ttk.Entry(box,textvariable=self.actors['note']).pack(side='left',expand=True,fill='x')
        self.script = tk.Text(tab,height=2,width=32,wrap='word',padx=10,pady=7,font=('Georgia',12))
        self.script.insert('1.0','I thought I had lost you.')
        box = row(tab)
        box.pack_configure(side='bottom')
        self.script.pack(fill='both',expand=True,pady=5)
        ttk.Button(box,text='Play take',command=self.take,style='Action.TButton').pack(side='left')
        ttk.Button(box,text='Another take',command=lambda:self.take(True)).pack(side='left',padx=6)
        ttk.Button(box,text='Last quest',command=self.recall_quest).pack(side='left')
        ttk.Label(box,textvariable=self.timing,font=('Segoe UI',9)).pack(side='right')

    def setup_label(self):
        if studio.accelerated(ROOT):
            return 'Repair Studio'
        return 'Upgrade Studio' if studio.available(ROOT) else 'Install Studio'

    def change_backend(self,event=None):
        self.stop()
        if self.backend.get()!='Classic' and not studio.accelerated(ROOT):
            self.backend.set('Classic')
            self.note.set('Install or upgrade Studio to enable Live and Buffered.')
        self.save()

    def prime(self):
        if self.studio_busy or not studio.available(ROOT):
            self.note.set('Finish Studio installation first.')
            return
        self.stop()
        self.note.set('Loading Studio…')
        self.pipeline.prime(self.backend.get())

    def recall_quest(self):
        if self.quest is None:
            self.note.set('Read a quest this session first.')
            return
        text,name = self.quest
        self.speaker.set(name)
        self.lookup()
        self.script.delete('1.0','end')
        self.script.insert('1.0',text)
        self.note.set('Last passage loaded. Choose a delivery, then Play take.')

    def unload(self):
        self.stop()
        self.studio.unload()
        self.note.set('Studio stopped. Cached takes remain available.')

    def change_route(self,event=None):
        self.stop()
        if not studio.available(ROOT) and self.routing.get()!='Standard':
            self.routing.set('Standard')
            self.note.set('Install Studio before using it in game.')
        elif self.routing.get()=='Standard':
            self.studio.unload()
        self.save()
        self.refresh_cast()

    def setup_studio(self):
        upgrade = studio.available(ROOT) and not studio.accelerated(ROOT)
        detail = ('Reuse your Studio installation and verify the model. Download the CUDA accelerator from PyPI and replace missing or damaged model files from Hugging Face?' if upgrade else
                  'Allow about 8 GB of downloads and 25 GB of free disk space. Requires a recent NVIDIA GPU with at least 6 GB free VRAM. Close games first. Continue with PyTorch, PyPI and Hugging Face downloads?')
        if self.studio_busy or not messagebox.askyesno(self.setup_label(),detail):
            return
        self.unload()
        self.studio_busy = True
        self.setup_button.configure(state='disabled')
        self.note.set('Preparing Studio…')
        def worker():
            try:
                studio.launch_setup(ROOT,self.status)
                self.status('Studio installed. Try Play take, then choose how to use it in game.')
            except Exception as exc:
                self.status(str(exc))
            finally:
                self.events.put(('studio_done',None))
        threading.Thread(target=worker,daemon=True).start()

    def actor_record(self):
        record = {k:v.get() for k,v in self.actors.items()}
        record['note'] = record['note'].strip()[:200]
        record.update(variation=self.variation,manual=True)
        return record

    def save_actor(self, remove=False):
        name = self.speaker.get().strip()
        key = key_for(name,self.prefs)
        cast = self.prefs.setdefault('studio_cast',{})
        if remove:
            cast.pop(key,None)
        else:
            remember(name,self.prefs)
            cast[key] = self.actor_record()
        self.save()
        self.lookup()
        self.refresh_cast()
        action = 'Removed Studio actor for ' if remove else 'Saved Studio actor for '
        self.note.set(action+(name or 'Narrator')+'. In game · '+self.routing.get())

    def take(self, alternate=False):
        self.stop()
        if alternate:
            self.variation += 1
        self.say(self.script.get('1.0','end').strip(),voice.NAMES.index(self.selected.get()),
                 self.register.get(),role=self.actor_record())

    def refresh(self):
        ok = voice.installed(ROOT)
        self.install.configure(text='Voices ready' if ok else 'Download voices', state='disabled' if ok else 'normal')
        self.note.set('Ready. Choose a voice and play a sample.' if ok else 'Download the voice library once to get started.')
        self.downloading = False

    def save(self):
        self.prefs.update(engine=self.backend.get(),routing=self.routing.get(),name_ocr=self.name_ocr.get(),intensity=round(self.intensity.get()),lore=self.lore.get(),group=self.group.get(),style=self.style.get(),volume=self.volume,speed=round(self.speed.get(),2))
        try:
            payload = json.dumps(self.prefs, ensure_ascii=False, indent=2)
            if payload == self.saved_json:
                return
            if self.recovered:
                runtime_state.backup_settings(PREFS)
                self.recovered = False
            temp = PREFS.with_suffix('.tmp')
            temp.write_text(payload, encoding='utf-8')
            temp.replace(PREFS)
            self.saved_json = payload
        except OSError as exc:
            self.status('Cannot save settings. '+str(exc))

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
        self.prefs.update(narrator_register=self.register.get(),narrator_mode=self.mode.get())
        self.save()
        self.note.set('Narrator saved as '+self.selected.get())

    def choose_scene(self, event=None):
        item = next((s for s in SCENES if s[0]==self.scene.get()),None)
        self.sample.delete('1.0','end')
        self.sample.insert('1.0',item[2] if item else COMMON)
        self.mode.set(item[1] if item else 'Follow dialogue')

    def step(self, direction):
        self.selected.set(voice.NAMES[(voice.NAMES.index(self.selected.get())+direction)%len(voice.NAMES)])
        self.preview()

    def refresh_cast(self, *args):
        selected = self.cast_filter.get()
        self.roster.delete(*self.roster.get_children())
        saved = {k:s for k,s in self.prefs.get('assignments',{}).items() if valid(s)}
        actors = self.prefs.get('studio_cast',{})
        def active(k):
            record = actors.get(k,{})
            return record if direction.enabled(self.routing.get(),record) else {}
        counts = Counter(active(k).get('actor',s) for k,s in saved.items())
        self.entries = {}
        for key,sid in sorted(saved.items()):
            info = self.prefs.get('cast_notes',{}).get(key,{})
            name = info.get('name',key)
            source = 'Manual' if info.get('manual',True) else 'Automatic'
            record = active(key)
            if record:
                source = 'Manual' if record.get('manual') else 'Automatic'
            used = counts[record.get('actor',sid)]
            values = (name,record.get('actor',voice.NAMES[sid]),record.get('role',info.get('group','Any')),source,used)
            if selected=='Shared' and used<2:
                continue
            if selected not in ('Everyone','Shared',source):
                continue
            if identity(self.search.get()) in identity(' '.join(values[:4])):
                self.entries[self.roster.insert('','end',values=values)] = name
        self.summary.set(f'{len(self.entries)} of {len(saved)} names')

    def chosen(self):
        selection = self.roster.selection()
        return self.entries.get(selection[0]) if selection else None

    def open_entry(self, event=None):
        name = self.chosen()
        if name:
            self.speaker.set(name)
            self.lookup()
            self.book.select(0)
        else:
            self.note.set('Select a saved character first.')

    def pin(self, clear=False):
        name = '' if clear else self.chosen()
        if name is None:
            self.note.set('Choose a saved character first.')
            return
        self.locked.set(name)
        self.reset()
        self.note.set('Pinned speaker — '+name if name else 'Speaker pin cleared.')

    def hints(self):
        return self.role.get(),self.character_style.get(),self.register.get()

    def lookup(self):
        name = self.speaker.get().strip()
        self.prefs.update(group=self.group.get(),style=self.style.get(),lore=self.lore.get())
        key = key_for(name,self.prefs)
        info = self.prefs.get('cast_notes',{}).get(key,{})
        group,style,register = suggest(name,self.prefs)
        self.role.set(info.get('group',group))
        self.character_style.set(info.get('style',style))
        self.register.set(info.get('register',register) if key else self.prefs.get('narrator_register','Balanced'))
        self.mode.set(info.get('mode','Follow dialogue') if key else self.prefs.get('narrator_mode','Follow dialogue'))
        sid = cast(name,self.prefs)
        self.selected.set(voice.NAMES[sid])
        actor = direction.profile(name,sid,self.prefs)
        for k,var in self.actors.items():
            var.set(actor[k])
        self.variation = actor.get('variation',0)
        self.try_history.clear()
        state = 'Saved' if key in self.prefs.get('assignments',{}) else 'Suggested'
        self.readout.set(f'{state} • {name or "Narrator"} / {voice.NAMES[sid]} / {self.register.get()}')

    def suggest_voice(self, alternate=False):
        name = self.speaker.get().strip() or 'Audition'
        current = voice.NAMES.index(self.selected.get())
        if not alternate:
            self.try_history.clear()
        else:
            self.try_history.append(current)
        temp = dict(self.prefs)
        temp['recent'] = (self.prefs.get('recent',[])+self.try_history)[-6:]
        sid = propose(name,temp,self.hints(),current if alternate else None)
        self.selected.set(voice.NAMES[sid])
        self.readout.set('Try '+voice.NAMES[sid]+'. Save voice to keep it for this character.')

    def compare(self):
        self.suggest_voice(True)
        self.preview()

    def bind(self, forget=False):
        name = self.speaker.get().strip()
        if not name:
            self.note.set('Enter a character name first.')
            return
        if forget:
            if key_for(self.locked.get(),self.prefs)==key_for(name,self.prefs):
                self.locked.set('')
            self.prefs.get('studio_cast',{}).pop(key_for(name,self.prefs),None)
            remove_voice(name,self.prefs)
            self.lookup()
            self.note.set('Automatic casting restored for '+name)
        else:
            sid = voice.NAMES.index(self.selected.get())
            remember(name,self.prefs,sid,self.hints(),self.mode.get(),True)
            self.note.set('Saved '+self.selected.get()+' for '+name)
            self.lookup()
        self.save()
        self.refresh_cast()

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
        self.say(self.sample.get('1.0','end').strip(),voice.NAMES.index(self.selected.get()),self.register.get(),self.mode.get())

    def replay(self):
        if self.last:
            self.stop()
            self.say(*self.last)

    def say(self, text, sid, register='Balanced', mode='Follow dialogue', role=None, on_play=None):
        if role and (self.studio_busy or not studio.available(ROOT)):
            self.note.set('Finish installing Studio on the Acting tab first.')
            return
        if not role and not voice.installed(ROOT):
            self.note.set('Download voices first.')
            return
        if not text or len(text) > 6000:
            self.note.set('Select between 1 and 6,000 characters.')
            return
        if role:
            role = dict(role,engine=self.backend.get())
        self.last = text, sid, register, mode, role
        self.note.set('Preparing '+(role['actor'] if role else voice.NAMES[sid])+'…')
        if role:
            self.output.prepare(self.output_device)
        return self.pipeline.submit(pronounce(text,self.prefs.get('words',{})),sid,round(self.speed.get(),2),mode,register,self.intensity.get()/100,role,on_play)

    def play(self, path, sid, cancelled, paused, on_play=None):
        if cancelled():
            return
        if isinstance(sid,str):
            streaming = isinstance(path,live_audio.Stream)
            self.status('Playing '+sid+(' · Live' if streaming else ''))
            stream = path if streaming else live_audio.from_wav(path)
            live_audio.play(stream,lambda:self.volume,cancelled,paused,self.output_device,on_play,self.output)
            if not cancelled():
                self.status('Ready.')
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
            self.play_clip(clip, sid, cancelled, paused, on_play)

    def play_clip(self, path, sid, cancelled, paused, on_play=None):
        audio_command(f'open "{path}" type waveaudio alias lvnspeech')
        try:
            if cancelled():
                return
            self.status('Playing '+(sid if isinstance(sid,str) else voice.NAMES[sid]))
            if cancelled():
                return
            audio_command('play lvnspeech')
            if on_play and not cancelled():
                on_play()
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
        self.pending_read = None
        self.pipeline.stop()
        self.pause_button.configure(text='Pause')
        self.note.set('Stopped.')
        self.generation = getattr(self,'generation',0)+1

    def reset(self):
        if self.automatic.get() and not self.prefs.get('region'):
            self.automatic.set(False)
            self.note.set('Select a dialogue area first.')
            return
        if self.learning.active and self.automatic.get():
            self.learning.end()
        self.stable = StableText()
        self.stop()
        self.note.set('Automatic reading enabled.' if self.automatic.get() else 'Automatic reading off.')

    def edit_keys(self):
        return controls.editor(self)

    def select_text(self):
        controls.picker(self)

    def set_area(self,rect,name):
        if self.learning.active:
            self.learning.end()
        self.selection = None
        self.automatic.set(False)
        if name:
            self.name_ocr.set(True)
        self.prefs['name_region' if name else 'region'] = rect
        self.save()
        self.reset()
        self.range_text.set('Speaker area saved.' if name else 'Area saved. Use Read once or your read shortcut.')

    def arm_read(self,window=None):
        if not self.prefs.get('region'):
            self.select_text()
            return
        if self.learning.active:
            self.learning.end()
        self.automatic.set(False)
        self.selection = None
        self.pending_read = (window,time.monotonic()+20)
        self.note.set("Switch back to LOTRO within 20 seconds to read the selected area.")
        self.schedule_scan(150)

    def hotkey(self, vk):
        if vk == 121:
            self.pending_read = None
            self.stop()
            return
        g = screen.game()
        if not g or self.picking:
            return
        if vk == 116:
            self.learning.pause()
        elif vk in (114,115):
            self.learning.poll(label='quest' if vk==114 else 'ignore')
        elif vk in (117,118):
            if self.learning.active:
                self.learning.end()
            selecting_name = vk == 117
            try:
                point = screen.cursor(g)
                if not self.selection or self.selection[0] != vk:
                    self.selection = (vk,point)
                    self.range_text.set('First corner saved. Select the opposite corner.')
                    self.root.bell()
                    self.stop()
                else:
                    x,y = self.selection[1]
                    a,b = point
                    self.selection = None
                    if abs(x-a)*g[3] < (25 if selecting_name else 90) or abs(y-b)*g[4] < (10 if selecting_name else 30):
                        raise ValueError('Area too small. Please select both corners again.')
                    self.set_area([min(x,a),min(y,b),max(x,a),max(y,b)],selecting_name)
                    self.root.bell()
            except ValueError as exc:
                self.range_text.set(str(exc))
        elif vk == 119:
            self.capture(True)
        elif vk == 120:
            if self.learning.active:
                self.learning.pause()
                return
            if not self.prefs.get('region'):
                self.learning.start(True,False)
                return
            self.automatic.set(not self.automatic.get())
            self.reset()

    @property
    def busy(self):
        return self.scans.owner is not None

    def capture(self, manual):
        if self.busy or self.selection:
            return
        region = self.prefs.get('region')
        if self.learning.active or not region:
            self.learning.poll(manual)
            return
        name_region = self.prefs.get('name_region') if self.name_ocr.get() else None
        pinned = self.locked.get()
        if self.name_ocr.get() and not name_region and not pinned:
            self.note.set('Use Select name on the In game tab first.')
            return
        g = screen.game()
        if not g:
            return
        ticket = self.scans.start()
        if not ticket:
            return
        serial = getattr(self,'generation',0)
        def read():
            result = None
            try:
                if screen.game()==g:
                    speaker = pinned
                    if not speaker:
                        if name_region:
                            crop = screen.capture(name_region)
                            if crop is not None:
                                speaker = speaker_name(asyncio.run(screen.recognize(crop)))
                        else:
                            speaker = screen.npc()
                    image = screen.capture(region)
                    if image is not None:
                        raw = asyncio.run(screen.recognize(image))
                        text = clean(raw)
                        if quest_panel.unsafe(raw):
                            self.status("Blocked private text or interface. Select dialogue only.")
                        elif screen.game() == g:
                            result = (text, speaker)
            except Exception as exc:
                self.status('Reading failed. '+str(exc))
            finally:
                self.events.put(('ocr',(ticket,g,serial,manual,result)))
        threading.Thread(target=read, daemon=True).start()

    def schedule_scan(self,delay):
        self.root.after_cancel(self.scan_id)
        self.scan_id = self.root.after(delay,self.scan)

    def scan(self):
        interval = 850
        try:
            if self.scans.expire():
                self.learning.stable.update(None)
                self.note.set('Capture timed out. Retrying.')
            if self.picking:
                interval = 250
            elif self.pending_read:
                window,deadline = self.pending_read
                game = screen.game()
                if time.monotonic()>deadline or (game and window and game!=window):
                    self.pending_read = None
                    self.note.set('Read cancelled. Check window position and try again.')
                elif game and not self.busy:
                    self.pending_read = None
                    self.capture(True)
                interval = 160
            elif self.learning.active:
                self.learning.poll()
                self.learning.health_check()
                interval = self.learning.interval()
            elif self.automatic.get() and screen.game():
                self.capture(False)
        except Exception as error:
            self.note.set('Capture failed. '+str(error)[:120])
        finally:
            self.scan_id = self.root.after(interval,self.scan)

    def listen(self):
        # Registration and removal must occur on the same Windows thread.
        user = screen.user
        msg = wintypes.MSG()
        bound = {}
        while True:
            if self.key_changed.is_set():
                self.key_changed.clear()
                bound,failed = controls.register(user,self.keys,bound)
                self.events.put(('keys','Unavailable: '+', '.join(failed) if failed else
                                 f'{len(bound)} shortcuts enabled. Choose Shortcuts to edit or disable.'))
            while user.PeekMessageW(ctypes.byref(msg),None,0x312,0x312,1):
                pair = (msg.lParam & 0xf,(msg.lParam >> 16) & 0xffff)
                if bound.get(msg.wParam)==pair:
                    self.events.put(('key', msg.wParam))
            self.key_changed.wait(.04)

    def tick(self):
        try:
            self.process_events()
        except Exception as error:
            self.note.set('Unable to handle an event. '+str(error)[:120])
        finally:
            self.tick_id = self.root.after(30 if self.learning.active else 55,self.tick)

    def process_events(self):
        for _ in range(50):
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind=='key':
                self.hotkey(value)
            elif kind=='keys':
                self.key_status.set(value)
                if value.startswith('Unavailable'):
                    self.note.set(value)
            elif kind=='played':
                marker,serial,elapsed,total = value
                monitor = self.learning.monitor
                if monitor.active and marker==monitor.started and serial==getattr(self,'generation',0):
                    monitor.counts['played'] += 1
                    monitor.latency.append(elapsed)
                    monitor.observed_latency.append(total)
            elif kind=='note':
                if self.learning.monitor.active and value.startswith(('Voice error','Playback error')):
                    self.learning.monitor.counts['audio_errors'] += 1
                self.note.set(value)
            elif kind=='refresh':
                self.refresh()
            elif kind=='studio_done':
                self.studio_busy = False
                if studio.accelerated(ROOT):
                    self.backend.set('Live')
                self.setup_button.configure(state='normal',text=self.setup_label())
            elif kind=='reference':
                message,failed = value
                self.learning.ref.set(message)
                if failed:
                    self.learning.fetch_button.configure(state='normal')
            elif kind in ('scene','ocr'):
                if kind=='scene':
                    value = self.learning.receive(value)
                    if not value:
                        continue
                    serial,manual,result = value
                    window = self.learning.window
                else:
                    ticket,window,serial,manual,result = value
                    if not self.scans.release(ticket):
                        continue
                if not window or screen.game()!=window:
                    continue
                if not result or serial != getattr(self,'generation',0):
                    continue
                text, speaker = result
                speaker = self.locked.get() or speaker
                if kind=='ocr' and not manual and not self.stable.offer(text,speaker):
                    continue
                if not text:
                    self.note.set('No dialogue found. Check the selected area.')
                    continue
                self.quest = (text,speaker)
                self.speaker.set(speaker)
                self.prefs.update(group=self.group.get(),style=self.style.get(),lore=self.lore.get())
                sid, register, mode = remember(speaker,self.prefs)
                current = self.prefs.get('studio_cast',{}).get(key_for(speaker,self.prefs),{})
                role = None
                if direction.enabled(self.routing.get(),current):
                    role = direction.profile(speaker,sid,self.prefs,save=True)
                if screen.game()!=window:
                    continue
                if manual:
                    self.stop()
                if kind=='scene':
                    callback = self.learning.play_callback()
                    self.learning.submitted(self.say(text,sid,register,mode,role,on_play=callback))
                else:
                    self.say(text,sid,register,mode,role)
                if speaker or role:
                    self.save()
                    self.refresh_cast()
                self.lookup()
                self.readout.set((speaker or 'Narrator')+'  /  '+(role['actor'] if role else voice.NAMES[sid])+'   '+text[:90])
        stats = self.studio.last_stats
        if stats.get('ready'):
            self.timing.set('GPU ready')
        elif stats.get('cached'):
            self.timing.set('Replayed from local audio cache')
        elif all(k in stats for k in ('render','first','seconds')):
            self.timing.set(f"{stats['first']:.2f}s first · {stats['seconds']/max(.001,stats['render']):.2f}× real time")

    def close(self):
        self.learning.end()
        self.output.close()
        self.studio.unload()
        self.save()
        self.root.after_cancel(self.tick_id)
        self.root.after_cancel(self.scan_id)
        self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk()
    ui = App(root)
    if os.environ.get('LOTROVOICE_READ_LEARN')=='1':
        ui.book.select(ui.learning.tab)
        ui.learning.start(True,True)
    root.mainloop()
