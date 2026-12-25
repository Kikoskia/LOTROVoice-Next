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
ui = app.App(root)
root.update()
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
