"""Draws stand-ins for the game, for tests and checks. Nothing here comes from the game."""
from PIL import Image, ImageDraw, ImageFont

WINDOW = dict(rail='#8b8b8c', dark='#05080f', line='#343436', ink='#c8c8c8')


def face(size, name='arial.ttf'):
    for option in (name, 'arial.ttf', 'DejaVuSans.ttf'):
        try:
            return ImageFont.truetype(option, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def scenery(size, kind='plain', shift=0):
    """What is behind the windows: plain ground, a blue sky, or a world that moves."""
    width, height = size
    image = Image.new('RGB', size, '#605540')
    draw = ImageDraw.Draw(image)
    if kind == 'sky':
        for y in range(0, int(height*.7), 4):
            g = y/height
            draw.rectangle((0, y, width, y+4), fill=(70+int(40*g), 110+int(40*g), 190+int(30*g)))
    elif kind == 'moving':
        for i in range(-2, width//60+2):
            for j in range(height//60+1):
                tone = 40+(i*37+j*61+i*j*13) % 110
                x = i*60+shift % 60
                draw.rectangle((x, j*60, x+59, j*60+59), fill=(tone, tone*3//4, tone//2))
    return image


def wrap(text, font, width):
    lines, line = [], ''
    for word in text.split():
        if font.getlength(line+' '+word) > width:
            lines.append(line)
            line = word
        else:
            line = (line+' '+word).strip()
    return [*lines, line]


def quest(image, text, at=(60, 70), zoom=1., size=21, font='arial.ttf', skip=0, rows=99, title='Grim Tidings', buttons=('OK',), wide=100):
    """The standard quest window, about 1000 by 740 at zoom 1. Returns the lines that show.

    Colours and proportions follow the real one: a title bar that fades from blue to
    nearly black with the name of the quest across it, silver lines, and a dark inside.
    wide: of a button. They keep their size when somebody makes the window smaller.
    """
    draw = ImageDraw.Draw(image)

    def place(x, y):
        return round(at[0]+(x-60)*zoom), round(at[1]+(y-70)*zoom)

    def box(left, top, right, bottom, colour):
        draw.rectangle([*place(left, top), *place(right, bottom)], fill=WINDOW.get(colour, colour))

    def bar(left, top, right, bottom, words, size):
        (x, y), (r, e) = place(left, top), place(right, bottom)
        for i in range(y, e+1):
            part = (i-y)/max(1, e-y)
            draw.line((x, i, r, i), fill=(round(20*(1-part))+3, round(18*(1-part))+2, round(154-147*part**1.6)))
        letters = face(max(8, round(size*zoom)))
        draw.text(((x+r)//2, y+round((e-y)*.58)), words, font=letters, fill='#c9c6b4', anchor='mm')
    box(60, 82, 1060, 805, 'rail')
    box(62, 84, 1058, 803, 'dark')
    for i in range(6):      # A faint glow in bands, as the game has it.
        box(64, 130+i*112, 1056, 180+i*112, '#0a1a30')
    box(180, 69, 910, 70, '#757499')
    bar(180, 71, 910, 88, title.upper(), 14)
    box(180, 89, 910, 91, '#8b8b8c')        # Its silver edge.
    box(76, 124, 1040, 126, 'line')
    box(716, 126, 717, 762, 'line')
    box(728, 126, 729, 762, 'line')
    for i, words in enumerate(buttons):
        middle, half = 560+round((i-(len(buttons)-1)/2)*(wide+32 if wide == 100 else wide*1.24)), wide//2
        box(middle-half-1, 773, middle+half+1, 791, '#8a8fa8')
        bar(middle-half, 774, middle+half, 790, words.upper(), 12)
    letters = face(size, font)
    lines = wrap(text, letters, 560*zoom)[skip:skip+rows]
    for i, line in enumerate(lines):
        draw.text((place(116, 162)[0], place(116, 162)[1]+i*round(size*1.42)), line, font=letters, fill=WINDOW['ink'])
    return lines


def plain(image, name, text, size=21):
    """A custom skin without the usual frame. Only the words give it away."""
    draw = ImageDraw.Draw(image)
    draw.rectangle((220, 90, 1100, 760), fill='#161e27')
    letters = face(size)
    lines = wrap(text, letters, 400)
    rows = [(270, 120, 'Quest Level: 12'), (270, 155, 'NPC: '+name), (730, 185, 'Next Objective'),
            (730, 234, 'Find the old watchtower'), (730, 320, 'Rewards'), (540, 700, 'Accept'), (730, 700, 'Decline'),
            *((270, 193+30*i, line) for i, line in enumerate(lines))]
    for x, y, words in rows:
        draw.text((x, y), words, font=letters, fill='white')
    return rows


def tooltip(image, left, top, right, bottom, text='A plain leather cap of the vale'):
    draw = ImageDraw.Draw(image)
    draw.rectangle((left, top, right, bottom), fill='#101010', outline='#888888')
    draw.text((left+12, top+10), text, font=face(18), fill='#dddddd')


def pixels(image):
    """The way a camera delivers it: blue, green, red and a spare byte."""
    import numpy as np
    return np.asarray(image.convert('RGBA'))[:, :, [2, 1, 0, 3]].copy()
