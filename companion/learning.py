"""Session-only foreground scanning and local, text-free layout review."""
import asyncio
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import screen
import quest_index
import vision


class Learning:
    def __init__(self, host, root):
        self.host = host
        self.db = root/'reference.db'
        self.path = root/'learning'/'layouts-v1.json'
        self.memory = None
        self.active = self.paused = self.reading = self.saving = False
        self.epoch = 0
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
        ttk.Label(tab,text='Ctrl + Shift with F3 confirms dialogue, F4 ignores this layout, F5 pauses or resumes scanning.',
                  wraplength=665).pack(anchor='w',pady=3)
        f = bar()
        self.fetch_button = button(f,'Get quest index',self.fetch)
        if self.db.exists():
            self.fetch_button.configure(state='disabled')
        ttk.Label(f,textvariable=self.ref,wraplength=480).pack(side='left')
        ttk.Separator(tab).pack(fill='x',pady=6)
        ttk.Label(tab,textvariable=self.info).pack(anchor='w')
        self.canvas = tk.Canvas(tab,height=110,bg='#122d34',highlightthickness=0)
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
            self.memory = vision.Memory(self.path)
        except (OSError,ValueError):
            self.info.set('Could not open saved layouts. Clear all to reset them.')
        self.move(-1)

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
        self.stable = vision.Stable()
        self.window = None
        self.host.stop()

    def start(self,read,save):
        if save and self.memory is None:
            self.status.set('Cannot save layouts. Check the learning folder.')
            return
        self.invalidate()
        self.host.automatic.set(False)
        self.host.selection = None
        self.active,self.reading,self.saving,self.paused = True,read,save,False
        self.mode = ('Read + learn' if read else 'Learn silently') if save else 'Read only'
        self.pause_button.configure(text='Pause')
        self.status.set(self.mode+'  ·  Waiting for LOTRO')
        self.host.note.set(self.mode+'  ·  Ctrl + Shift + F5 pauses detection.')

    def end(self):
        self.invalidate()
        self.active = self.paused = self.reading = self.saving = False
        self.status.set('Off  ·  No new samples')
        self.pause_button.configure(text='Pause')

    def pause(self):
        if self.active:
            self.invalidate()
            self.paused = not self.paused
            self.pause_button.configure(text='Resume' if self.paused else 'Pause')
            self.status.set('Paused' if self.paused else self.mode+'  ·  Waiting for LOTRO')
            self.host.note.set(self.status.get())

    def clear(self):
        if messagebox.askyesno('Clear learning history','Stop detection and delete all saved learning diagrams and corrections?'):
            self.end()
            try:
                self.path.unlink(missing_ok=True)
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
        self.memory.items.pop(self.index)
        if label:
            self.memory.add(vision.Scene('','',label,e['layout'],e['source']),label)
            self.index = len(self.memory.items)-1
        else:
            self.memory.save()
        self.draw()

    def poll(self, manual=False, label=None):
        if self.paused or (not manual and not self.active):
            return
        if label and not self.saving:
            return
        g = screen.game()
        if g!=self.window:
            if self.window:
                self.invalidate()
            self.window = g
        if not g:
            if self.active:
                self.status.set(self.mode+'  ·  Waiting for LOTRO')
            return
        if self.host.busy and not label:
            return
        if label:
            self.invalidate()
            self.window = g
        self.host.busy = True
        self.pending = getattr(self,'pending',0)+1
        token = self.epoch,getattr(self.host,'generation',0)
        def work():
            scene,error = None,None
            try:
                image = screen.frame(g)
                if image is not None:
                    boxes = asyncio.run(screen.recognize(image,True))
                    if screen.game()==g:
                        scene = vision.detect(boxes,image.size,self.db,screen.npc())
            except Exception as exc:
                error = str(exc)[:140]
            finally:
                self.host.events.put(('scene',(token,g,manual,label,scene,error)))
        threading.Thread(target=work,daemon=True).start()

    def receive(self,event):
        token,g,manual,label,scene,error = event
        host = self.host
        self.pending = max(0,getattr(self,'pending',1)-1)
        host.busy = self.pending>0
        if token!=(self.epoch,getattr(host,'generation',0)) or self.paused or screen.game()!=g:
            return
        if error:
            self.status.set('Scan failed. '+error)
            return
        stable,new = self.stable.update(scene,manual or bool(label))
        mode = self.mode if self.active else 'One scan'
        if not stable:
            self.status.set(mode+'  ·  '+('Checking panel …' if scene else 'Looking for dialogue …'))
            return
        if label=='quest' and (scene.layout['veto'] or not scene.text or not any(scene.layout['cues']) and scene.source!='reference'):
            self.status.set(mode+'  ·  No safe dialogue cues')
            return
        if self.saving and (label or time.monotonic()-self.last_save>1.4 or scene.category=='quest' and new):
            try:
                self.memory.add(scene,label)
                self.last_save = time.monotonic()
                self.index = len(self.memory.items)-1
                self.draw()
            except OSError:
                self.end()
                self.status.set('Learning stopped. Could not save locally.')
                return
        allowed = self.memory.decide(scene) if self.memory else scene.category=='quest'
        state = ('Dialogue' if allowed else 'Silent')+'  ·  '+scene.source
        self.status.set(mode+'  ·  '+state)
        if (self.reading or manual and not self.active) and new and scene.text and allowed and label!='ignore':
            self.stable.spoken = scene
            return token[1],manual,(scene.text,scene.npc)
