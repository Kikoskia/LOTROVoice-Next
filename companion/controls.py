"""Windows shortcut registration and an in-memory mouse picker."""
import time
from tkinter import ttk, messagebox
import tkinter as tk

ACTIONS = ('Confirm dialogue','Ignore panel','Pause scanning','Mark name twice',
           'Mark text twice','Read now','Toggle automatic','Stop speech')
MODS = {'Ctrl+Shift':6, 'Ctrl+Alt':3, 'Alt+Shift':5, 'Ctrl+Alt+Shift':7}
KEYS = {**{f'F{i}':111+i for i in range(1,12)},
        **{chr(i):i for i in range(65,91)}}
OPTIONS = ['Off']+[f'{m}+{k}' for m in MODS for k in KEYS]
DEFAULT = ['Ctrl+Shift+F3','Ctrl+Shift+F4','Ctrl+Shift+F5','Ctrl+Shift+F6',
           'Ctrl+Alt+Shift+D','Ctrl+Alt+Shift+R','Ctrl+Shift+F9','Ctrl+Shift+F10']


def valid(keys):
    if not isinstance(keys,list) or len(keys)!=len(ACTIONS) or not all(k in OPTIONS for k in keys):
        return False
    enabled = [k for k in keys if k!='Off']
    return len(enabled)==len(set(enabled))


def register(user, keys, previous):
    for action in previous:
        user.UnregisterHotKey(None,action)
    registered,failed = {},[]
    for action,key in enumerate(keys,114):
        if key=='Off':
            continue
        mods,letter = key.rsplit('+',1)
        pair = MODS[mods],KEYS[letter]
        if user.RegisterHotKey(None,action,0x4000|pair[0],pair[1]):
            registered[action] = pair
        else:
            failed.append(key)
    return registered,failed


def editor(host):
    win = tk.Toplevel(host.root)
    win.title('Keyboard shortcuts')
    win.transient(host.root)
    win.grab_set()
    fields = []
    for i,(action,key) in enumerate(zip(ACTIONS,host.keys)):
        ttk.Label(win,text=action).grid(row=i,column=0,padx=10,pady=5,sticky='w')
        box = ttk.Combobox(win,values=OPTIONS,state='readonly',width=24)
        box.set(key)
        box.grid(row=i,column=1,padx=10,pady=5)
        fields.append(box)

    def apply():
        keys = [box.get() for box in fields]
        if not valid(keys):
            messagebox.showerror('Shortcut conflict','Choose a different shortcut for each action.',parent=win)
            return
        host.keys = keys
        host.prefs['shortcuts'] = keys
        host.save()
        host.key_changed.set()
        win.destroy()

    def defaults():
        for field,key in zip(fields,DEFAULT):
            field.set(key)

    ttk.Label(win,textvariable=host.key_status,wraplength=370).grid(row=8,columnspan=2,pady=8)
    ttk.Button(win,text='Defaults',command=defaults).grid(row=9,column=0,pady=10)
    ttk.Button(win,text='Apply',style='Action.TButton',command=apply).grid(row=9,column=1,pady=10)
    return win


def rectangle(start,end,size,client,name=False):
    def points(a,b,limit):
        return sorted(max(0,min(v/limit,1)) for v in (a,b))
    l,r = points(start[0],end[0],size[0])
    t,b = points(start[1],end[1],size[1])
    if (r-l)*client[0] < (25 if name else 90) or (b-t)*client[1] < (10 if name else 30):
        return None
    return [l,t,r,b]


def picker(host, name=False):
    """Wait for LOTRO in front, then let the user draw on a frozen preview."""
    import screen
    from PIL import ImageTk
    if host.picking:
        return
    host.picking = True
    host.stop()
    host.pending_read = None
    deadline = time.monotonic()+20
    host.note.set('Switch to LOTRO within 20 seconds. Drag around the text on the preview.')
    root = host.root

    def wait():
        if not host.picking:
            return
        if time.monotonic()>deadline:
            host.picking = False
            host.note.set('Selection timed out. Open a windowed quest and try again.')
            return
        g = screen.game()
        if not g:
            root.after(160,wait)
            return
        try:
            image = screen.frame(g)
            if image is None or screen.game()!=g:
                root.after(160,wait)
                return
            image.thumbnail((max(320,root.winfo_screenwidth()-140),max(240,root.winfo_screenheight()-200)))
            photo = ImageTk.PhotoImage(image)
        except Exception as exc:
            host.picking = False
            host.note.set('Preview unavailable. '+str(exc)[:90])
            return
        win = tk.Toplevel(root)
        win.title('Select speaker name' if name else 'Select dialogue')
        win.attributes('-topmost',True)
        info = tk.StringVar(value='Drag over the name only.' if name else
                            'Drag around the dialogue only. Return to the same LOTRO window to hear it once.')
        ttk.Label(win,textvariable=info,wraplength=image.width-12).pack(pady=6)
        canvas = tk.Canvas(win,width=image.width,height=image.height,highlightthickness=0,cursor='crosshair')
        canvas.pack()
        canvas.photo = photo
        canvas.create_image(0,0,anchor='nw',image=photo)
        outline = canvas.create_rectangle(0,0,0,0,outline='#ffd768',width=3)
        anchor = None

        def cancel(*_):
            host.picking = False
            win.destroy()
            host.note.set('Selection cancelled.')

        def press(e):
            nonlocal anchor
            anchor = e.x,e.y

        def drag(e):
            if anchor:
                canvas.coords(outline,*anchor,e.x,e.y)

        def release(e):
            if not anchor:
                return
            rect = rectangle(anchor,(e.x,e.y),image.size,g[3:],name)
            if not rect:
                info.set('Area too small. Drag a larger rectangle.')
                return
            host.picking = False
            win.destroy()
            host.set_area(rect,name)
            if not name:
                host.arm_read(g)

        canvas.bind('<ButtonPress-1>',press)
        canvas.bind('<B1-Motion>',drag)
        canvas.bind('<ButtonRelease-1>',release)
        win.bind('<Escape>',cancel)
        win.protocol('WM_DELETE_WINDOW',cancel)
        ttk.Button(win,text='Cancel',command=cancel).pack(pady=5)
        win.grab_set()
        win.focus_force()
    root.after(150,wait)
