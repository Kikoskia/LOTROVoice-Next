"""Session-only foreground scanning and local, text-free layout review."""
import asyncio
import zlib
from health import Monitor
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import screen
import quest_index
import vision
import quest_panel


class Learning:
    def __init__(self, host, root):
        self.host = host
        self.db = root/'reference.db'
        self.path = root/'learning'/'layouts-v2.json'
        self.memory = None
        self.monitor = Monitor(self.path.parent)
        self.signature = self.current = None
        self.retry_after = self.next_frame = 0
        self.health = tk.StringVar()
        self.debug = tk.BooleanVar(value=False)
        self.detail = tk.StringVar(value="No scan yet")
        self.preview = tk.StringVar()
        self.summary = self.safe_text = ""
        self.debug.trace_add("write", self.details)
        self.active = self.paused = self.reading = self.saving = False
        self.epoch = 0
        self.first_frame = self.retry_scene = self.lookup = None
        self.ticket = None
        self.index = 0
        self.last_save = 0
        self.window = None
        self.stable = vision.Stable()
        self.tab = tab = ttk.Frame(host.book,padding=12)
        host.book.add(tab,text='Learn')
        self.status = tk.StringVar(value='Off  ·  Choose a mode for this session.')
        self.info = tk.StringVar()
        self.ref = tk.StringVar(value='Offline quest index ready' if self.db.exists() else 'Optional English reference • 75 MB download')

        def bar():
            f = ttk.Frame(tab)
            f.pack(fill='x',pady=3)
            return f

        def button(f,label,action,style='TButton'):
            b = ttk.Button(f,text=label,command=action,style=style,width=len(label)+2)
            b.pack(side='left',padx=(0,5))
            return b

        ttk.Label(tab,text='Hands-free quests',font=('Segoe UI Semibold',15)).pack(anchor='w')
        ttk.Label(tab,text='Scans visible LOTRO while in front. Learning saves local layout diagrams only. '
                  'No screenshots, transcripts or uploads in the learning set. Speech uses your usual cast and audio cache.',
                  wraplength=665,justify='left').pack(anchor='w',pady=4)
        f = bar()
        button(f,'Read + learn',lambda:self.start(True,True),'Action.TButton')
        button(f,'Learn silently',lambda:self.start(False,True))
        button(f,'Read only',lambda:self.start(True,False))
        self.pause_button = button(f,'Pause',self.pause)
        button(f,'End',self.end)
        ttk.Label(tab,textvariable=self.status,foreground='#206252',wraplength=675).pack(anchor='w')
        ttk.Label(tab,textvariable=self.health,foreground='#235249',wraplength=670).pack(anchor='w')
        f = bar()
        ttk.Checkbutton(f,text="Diagnostics",variable=self.debug).pack(side='left')
        button(f,"Shortcuts",host.edit_keys)
        button(f,"Select text",host.select_text)
        ttk.Label(tab,textvariable=self.detail,wraplength=690).pack(anchor="w")
        ttk.Label(tab,textvariable=self.preview,wraplength=690,foreground='#206252').pack(anchor="w")
        f = bar()
        self.fetch_button = button(f,'Get quest index',self.fetch)
        if self.db.exists():
            self.fetch_button.configure(state='disabled')
        ttk.Label(f,textvariable=self.ref,wraplength=480).pack(side='left')
        ttk.Separator(tab).pack(fill='x',pady=6)
        ttk.Label(tab,textvariable=self.info).pack(anchor='w')
        self.canvas = tk.Canvas(tab,height=90,bg='#122d34',highlightthickness=0)
        self.canvas.pack(fill='both',expand=True,pady=5)
        self.canvas.bind('<Configure>',lambda _:self.draw())
        f = bar()
        button(f,'Previous',lambda:self.move(-1))
        button(f,'Next',lambda:self.move(1))
        button(f,'Dialogue',lambda:self.label('quest'))
        button(f,'Ignore',lambda:self.label('ignore'))
        button(f,'Delete',lambda:self.label(None))
        button(f,'Clear all',self.clear)
        try:
            previous = self.path.with_name("layouts-v1.json")
            if not self.path.exists() and previous.is_file():
                migrated = vision.Memory(previous)
                migrated.path = self.path
                migrated.commit(migrated.items)
            self.memory = vision.Memory(self.path)
        except (OSError,ValueError):
            self.info.set('Could not open saved layouts. Clear all to reset them.')
        self.move(-1)
        self.details()

    def details(self,*args):
        if not self.debug.get():
            self.safe_text = ''
        self.detail.set(self.summary if self.debug.get() else "Diagnostics shows the last decision and a local dialogue preview.")
        self.preview.set(self.safe_text if self.debug.get() else "")

    def explain(self, reason, text=""):
        self.summary = reason
        self.safe_text = text[:86] if self.debug.get() else ""
        self.details()

    def move(self, step):
        if self.memory:
            self.index = (self.index+step)%max(1,len(self.memory.items))
            self.draw()

    def draw(self):
        c = self.canvas
        c.delete('all')
        if not self.memory:
            return
        entries = self.memory.items
        if not entries:
            self.info.set('No layouts yet. Open a quest or bag during a learning session.')
            return
        self.index = min(self.index,len(entries)-1)
        item = entries[self.index]
        data = item['layout']
        src = 'your correction' if item['manual'] else item['source']
        self.info.set(f"{self.index+1} of {len(entries)}   ·   {item['label'].title()}   ·   {src}     |     White = text rows     Gold = controls or UI cues")
        w,h = c.winfo_width()-12,c.winfo_height()-12
        w = min(w,h*data['aspect']/100)
        h = min(h,w*100/data['aspect'])
        x = (c.winfo_width()-w)/2
        c.create_rectangle(x,6,x+w,6+h,outline='#477271')
        for key,colour in [('rows','#f5f7ef'),('marks','#f1ce82')]:
            for a,b,r,d in data[key]:
                c.create_rectangle(x+a*w/1000,6+b*h/1000,x+r*w/1000,6+d*h/1000,fill=colour,outline=colour)

    def fetch(self):
        self.fetch_button.configure(state='disabled')
        def run():
            def report(note):
                self.host.events.put(('reference',(note,False)))
            try:
                count = quest_index.install(self.db,report)
                report(f'{count:,} dialogue entries ready offline')
            except Exception as e:
                self.host.events.put(('reference',('Index unavailable. '+str(e)[:120],True)))
        threading.Thread(target=run,daemon=True).start()

    def invalidate(self):
        self.epoch += 1
        self.first_frame = self.retry_scene = self.lookup = None
        if self.ticket is not None and self.host.scans.owner is self.ticket:
            self.host.scans.owner = None
        self.ticket = None
        self.signature = self.current = None
        self.retry_after = self.next_frame = self.last_save = 0
        self.stable = vision.Stable()
        self.window = None
        self.host.stop()

    def start(self,read,save):
        if save and self.memory is None:
            self.status.set('Cannot save layouts. Check the learning folder.')
            return
        self.invalidate()
        if save and not self.monitor.active:
            self.monitor.start(len(self.memory.items))
        elif not save:
            self.monitor.finish()
        self.monitor.set_state('waiting')
        self.health.set(self.monitor.summary() if save else '')
        self.host.automatic.set(False)
        self.host.selection = None
        self.active,self.reading,self.saving,self.paused = True,read,save,False
        self.host.pending_read = None
        self.mode = ('Read + learn' if read else 'Learn silently') if save else 'Read only'
        self.pause_button.configure(text='Pause')
        self.status.set(self.mode+'  ·  Waiting for LOTRO')
        self.host.note.set(self.mode+'  ·  Use Pause here to suspend detection.')
        self.explain('Waiting for a foreground game window')

    def end(self):
        self.invalidate()
        if self.monitor.active:
            self.health.set(self.monitor.summary())
        self.monitor.finish()
        self.active = self.paused = self.reading = self.saving = False
        self.status.set('Off  ·  No new samples')
        self.safe_text = ''
        self.details()
        self.pause_button.configure(text='Pause')

    def pause(self):
        if self.active:
            self.invalidate()
            self.paused = not self.paused
            self.monitor.set_state('paused' if self.paused else 'waiting')
            self.pause_button.configure(text='Resume' if self.paused else 'Pause')
            self.status.set('Paused' if self.paused else self.mode+'  ·  Waiting for LOTRO')
            self.host.note.set(self.status.get())

    def clear(self):
        if messagebox.askyesno('Clear learning history','Stop detection and delete all saved learning diagrams and corrections, including earlier versions?'):
            self.end()
            try:
                self.path.unlink(missing_ok=True)
                self.path.with_name('layouts-v1.json').unlink(missing_ok=True)
                self.monitor.path.unlink(missing_ok=True)
                self.health.set('')
                self.memory = vision.Memory(self.path)
                self.move(0)
            except OSError:
                self.status.set('Could not remove layout file.')

    def label(self, label):
        if not self.memory or not self.memory.items:
            return
        e = self.memory.items[self.index]
        if label=='quest' and e['layout']['veto']:
            self.status.set('Blocked interface sample. Cannot enable speech for it.')
            return
        self.invalidate()
        try:
            if label:
                if not self.memory.add(vision.Scene('','',label,e['layout'],e['source']),label,self.index):
                    self.status.set('No safe cues. Cannot label this example as dialogue.')
                    return
                self.index = len(self.memory.items)-1
            else:
                self.memory.delete(self.index)
            self.written()
            self.draw()
        except (ValueError,OSError):
            self.write_error()

    def written(self):
        if self.monitor.active:
            self.monitor.counts['writes'] += 1
            self.monitor.saved = len(self.memory.items)
            self.monitor.flush(True)

    def write_error(self):
        self.monitor.failed = True
        self.host.root.bell()
        self.end()
        self.status.set('Learning stopped. Could not verify saved layouts.')
        self.host.note.set(self.status.get())
        self.health.set(self.monitor.summary())

    def health_check(self):
        if self.monitor.active:
            self.monitor.flush()
            self.health.set(self.monitor.summary())

    def interval(self):
        if self.paused or not self.window:
            return 760
        if self.monitor.errors>=3:
            return 1800
        if self.stable.last and self.stable.last.text and not self.stable.spoken:
            return 340
        return 510

    def play_callback(self):
        if self.monitor.active:
            marker,start = self.monitor.started,time.monotonic()
            first = self.first_frame or start
            serial = getattr(self.host,'generation',0)
            def played():
                now = time.monotonic()
                self.host.events.put(('played',(marker,serial,round(1000*(now-start)),round(1000*(now-first)))))
            return played

    def submitted(self,ok):
        if ok:
            self.stable.accepted(self.current,time.monotonic())
            self.retry_scene = None
        else:
            self.retry_scene = self.current
            self.retry_after = time.monotonic()+2
        self.signature = None if not ok else self.signature
        if self.monitor.active:
            self.monitor.counts['queued' if ok else 'rejected'] += 1
        self.explain(self.summary + (" · Queued" if ok else " · Voice request declined"), self.safe_text)
        self.current = None

    def poll(self, manual=False, label=None):
        if self.paused or (not manual and not self.active):
            return
        if label and not self.saving:
            return
        g = screen.game()
        self.monitor.set_state('scanning' if g else 'waiting')
        if g!=self.window:
            if self.window:
                self.invalidate()
            self.window = g
        if not g:
            if self.active:
                self.status.set(self.mode+'  ·  Waiting for LOTRO')
            return
        if self.host.busy and label and len(self.host.scans.pending)>=2:
            self.explain('Capture busy. Retry correction.')
            return
        if self.host.busy and not label:
            return
        if label:
            self.invalidate()
            self.window = g
        ticket = self.host.scans.start()
        if ticket is None:
            return
        self.ticket = ticket
        cached = self.lookup
        token = self.epoch,getattr(self.host,'generation',0)
        signature = self.signature
        # Only skip OCR after the current panel was independently confirmed.
        allow_skip = (not label and not manual and self.active and
                      signature is not None and time.monotonic()<self.next_frame)
        def work():
            started = time.monotonic()
            scene = error = stamp = None
            count = 0
            skipped = False
            entry = None
            reason = "Scanning"
            def lookup(db,text):
                nonlocal entry
                if cached and cached[0]==text:
                    entry = cached
                else:
                    entry = text,quest_index.match(db,text)
                return entry[1]
            try:
                image = screen.frame(g)
                if image is None:
                    raise RuntimeError('Window unavailable or too small')
                target = screen.npc()
                panel = quest_panel.locate(image)
                if panel and panel.covered:
                    reason = "Overlay detected. Close Help and reopen the quest."
                else:
                    pixels = (image.crop(panel.body) if panel else image).tobytes('raw','BGRA')
                    stamp = (image.size,panel,zlib.crc32(pixels),target)
                    skipped = allow_skip and stamp==signature
                    if not skipped:
                        page = image
                        if panel:
                            page = quest_panel.prepare(image,panel)
                            pixels = page.tobytes('raw','BGRA')
                        boxes = asyncio.run(screen.recognize(page,True,pixels))
                        count = len(boxes)
                        if screen.game()==g:
                            if panel:
                                scene,reason = quest_panel.extract(boxes,image.size,panel,page.size,
                                                                  self.db,target,lookup)
                            else:
                                scene = vision.detect(boxes,image.size,self.db,target,lookup)
                                reason = ("Text layout" if scene else
                                          "No text. Check English OCR" if not count else
                                          "No safe quest found. Try Select text")
            except Exception as exc:
                error = str(exc)[:140] or 'Scan unavailable'
            finally:
                metrics = (stamp,skipped,time.monotonic()-started,count,ticket,started,entry,reason)
                self.host.events.put(('scene',(token,g,manual,label,scene,error,metrics)))
        threading.Thread(target=work,daemon=True).start()

    def receive(self,event):
        token,g,manual,label,scene,error,metrics = event
        stamp,skipped,elapsed,count,ticket,started,entry,*notes = metrics
        reason = notes[0] if notes else "Scan"
        host = self.host
        if not host.scans.release(ticket):
            return
        self.ticket = None
        if token!=(self.epoch,getattr(host,'generation',0)) or self.paused or screen.game()!=g:
            return
        source = 'error' if error else 'unchanged' if skipped else scene.source if scene else 'empty'
        self.monitor.observed(source,elapsed,count)
        if skipped:
            return
        self.signature = None
        self.lookup = entry
        if error:
            self.stable.update(None)
            self.explain('Scan failed. '+error)
            self.status.set('Scan failed. '+error)
            return
        now = time.monotonic()
        diagnostic = f"{reason} · {count} words · {round(elapsed*1000)} ms"
        self.explain(diagnostic)
        stable,new = self.stable.update(scene,manual or bool(label),now)
        if not stable or manual or label or self.first_frame is None:
            self.first_frame = started
        mode = self.mode if self.active else 'One scan'
        if not stable:
            if scene:
                self.explain(diagnostic+" · Waiting for confirmation")
            if label and not scene:
                self.explain(diagnostic+" · Correction not saved")
            if not scene:
                self.signature,self.next_frame = stamp,now+1.8
            elif self.active and scene.category=='quest':
                # Require a second independent read, sooner only for complete-looking lines.
                complete = scene.text.rstrip('»”’\"\' ').endswith(('.', '!', '?', '…'))
                dwell = 220 if complete else 490
                host.schedule_scan(max(55,round(dwell-1000*(now-started))))
            self.status.set(mode+'  ·  '+('Checking panel …' if scene else 'Looking for dialogue …'))
            return
        if label=='quest' and (scene.layout['veto'] or not scene.text or not any(scene.layout['cues']) and scene.source not in ('reference','quotation')):
            self.explain(diagnostic+' · Correction blocked. Select just the dialogue.')
            self.status.set(mode+'  ·  No safe dialogue cues')
            return
        if self.saving and (label or now-self.last_save>1.4 or scene.category=='quest' and new):
            try:
                if self.memory.add(scene,label):
                    self.written()
                    self.index = len(self.memory.items)-1
                    self.draw()
                else:
                    self.monitor.counts['duplicates'] += 1
                self.last_save = now
            except (ValueError,OSError):
                self.write_error()
                return
        self.signature,self.next_frame = stamp,now+2.5
        allowed = self.memory.decide(scene) if self.memory else scene.category=='quest'
        state = ('Dialogue' if allowed else 'Silent')+'  ·  '+scene.source
        self.status.set(mode+'  ·  '+state)
        decision = ('Blocked interface' if scene.layout['veto'] else
                    'Ignored or insufficient cues' if not allowed else
                    'Learning silently' if self.active and not self.reading else
                    'Already read' if not new else 'Dialogue')
        if label:
            decision = "Correction saved · "+decision
        self.explain(f"{diagnostic} · {scene.source} · {decision}",
                     scene.text if allowed and not scene.layout['veto'] else '')
        if (self.reading or manual and not self.active) and new and scene.text and allowed and label!='ignore':
            if not manual and now<self.retry_after and self.stable.same(scene,self.retry_scene):
                self.signature = None
                return
            text = scene.text if manual else vision.continuation(self.stable.spoken,scene)
            if not text:
                return
            self.current = scene
            return token[1],manual,(text,scene.npc)
