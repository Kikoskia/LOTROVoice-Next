from pathlib import Path
import screen
from PIL import Image, ImageDraw, ImageFont
from voice import audition
import asyncio
import tkinter as tk

root = tk.Tk()
root.withdraw()
import app
app.ROOT = Path('check')
app.PREFS = app.ROOT / 'settings.json'
app.App.listen = lambda self: None
ui = app.App(root)
ui.speaker.set("Strider")
ui.lookup()
assert ui.role.get() == 'Ranger'
assert ui.actors['role'].get() == 'Ranger'
ui.actors['colour'].set('Worn')
ui.actors['actor'].set('Aiden')
ui.actors['mode'].set('Hushed')
ui.save_actor()
ui.selected.set('George + Lewis')
ui.mode.set('Hushed')
ui.bind()
ui.speaker.set("Aragorn")
ui.lookup()
assert ui.actors['actor'].get() == 'Aiden' and ui.actors['mode'].get() == 'Hushed'
assert ui.actors['colour'].get() == 'Worn' and ui.backend.get() == 'Classic'
assert ui.selected.get() == 'George + Lewis' and ui.mode.get() == 'Hushed'
ui.roster.selection_set(ui.roster.get_children()[0])
ui.pin()
assert ui.locked.get() == 'Strider'
ui.pin(True)
ui.quest = ('Stay close.','Aragorn')
ui.recall_quest()
assert ui.script.get('1.0','end-1c') == 'Stay close.' and ui.actors['actor'].get() == 'Aiden'
ui.search.set('strider')
assert len(ui.entries) == 1
ui.scene.set('Scout')
ui.choose_scene()
assert ui.mode.get() == 'Urgent'
ui.bind(True)
assert not ui.prefs.get('assignments') and not ui.prefs.get('studio_cast')
ui.speaker.set('')
ui.lookup()
root.update()
ui.book.select(ui.learning.tab)
ui.learning.start(False,True)
assert ui.learning.active and not ui.learning.reading
ui.learning.pause()
assert ui.learning.paused
ui.learning.end()
assert not ui.learning.active
assert ui.learning.monitor.path.is_file() and ui.learning.monitor.state=="ended"
ui.save()
assert app.PREFS.exists()
root.destroy()
print("Windows UI smoke passed")
img = Image.new('RGBA', (1100, 160), 'white')
ImageDraw.Draw(img).text((30, 35), 'The road is clear ahead.', fill='black',
                         font=ImageFont.truetype('arial.ttf', 56))
try:
    result = asyncio.run(screen.recognize(img))
    assert 'road' in result.lower(), result
    positioned = asyncio.run(screen.recognize(img,True))
    assert any('road' in word[0].lower() for word in positioned)
    print('Windows OCR smoke passed:', result)
except RuntimeError as problem:
    if 'Enable English OCR' not in str(problem):
        raise
    print('Windows OCR language unavailable on this runner')
audition(Path('check'), Path('auditions'))

from voice import Engine, NAMES
probe = Engine(Path('check'))
for sid in [28, 129, len(NAMES)-1, 26]:
    print('Checking', NAMES[sid], probe.make('We will keep the fire lit.', sid))
