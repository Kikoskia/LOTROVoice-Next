from pathlib import Path
import screen
from unittest.mock import patch
from test_response import audio_checks

audio_checks()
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
editor = ui.edit_keys()
editor.destroy()
ui.learning.debug.set(True)
ui.learning.explain('Quest buttons', 'Follow the trail.')
assert 'Follow the trail' in ui.learning.preview.get()
ui.learning.debug.set(False)
assert not ui.learning.preview.get()
ui.set_area([.15,.2,.45,.5],False)
assert ui.prefs['region']==[.15,.2,.45,.5]
ui.arm_read()
assert ui.pending_read
ui.stop()
assert not ui.pending_read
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
window = (100,0,0,1600,1000)
with patch.object(screen,'game',return_value=window):
    # A late result cannot start narration or release a newer scan.
    ticket = ui.scans.start()
    ui.learning.ticket = ticket
    ui.learning.window = window
    epoch = ui.learning.epoch
    generation = ui.generation
    ui.learning.pause()
    new = ui.scans.start()
    ui.events.put(('scene',((epoch,generation),window,False,None,None,None,
                        (None,False,.2,0,ticket,0,None))))
    ui.process_events()
    assert ui.scans.owner is new
    ui.scans.release(new)
assert ui.learning.paused
ui.learning.end()
for target in [None,(100,0,0,1920,1080),(101,0,0,1600,1000)]:
    with patch.object(screen,'game',return_value=target), patch.object(ui,'say') as say:
        ticket = ui.scans.start()
        ui.events.put(('ocr',(ticket,window,ui.generation,True,('Wait for the others.','Scout'))))
        ui.process_events()
        assert not ui.busy
        say.assert_not_called()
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
    # Run actual Windows OCR on the neutral dialogue channel with a colored footer.
    import quest_panel
    card = Image.new("RGBA",(900,450),"#0b1823")
    draw = ImageDraw.Draw(card)
    font = ImageFont.truetype("arial.ttf",26)
    draw.text((38,60),"Take the northern road.",font=font,fill="#c0c0c0")
    draw.text((38,120),"Quest notice",font=font,fill="yellow")
    panel = quest_panel.Panel((26,35,700,380),(420,405,480,434),1)
    page = quest_panel.prepare(card,panel)
    boxes = asyncio.run(screen.recognize(page,True))
    scene,reason = quest_panel.extract(boxes,card.size,panel,page.size)
    assert scene and scene.category=="quest" and "road" in scene.text.lower(),reason
    assert "notice" not in scene.text.lower()
    print("Windows quest body OCR passed")
except RuntimeError as problem:
    if 'Enable English OCR' not in str(problem):
        raise
    print('Windows OCR language unavailable on this runner')
audition(Path('check'), Path('auditions'))

from voice import Engine, NAMES
probe = Engine(Path('check'))
for sid in [28, 129, len(NAMES)-1, 26]:
    print('Checking', NAMES[sid], probe.make('We will keep the fire lit.', sid))
