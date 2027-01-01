"""Draws stand-ins for the game, for tests and checks. Nothing here comes from the game."""
from PIL import Image, ImageDraw, ImageFont

WINDOW = dict(cap='#171795', rail='#aaaaaa', dark='#091525', line='#343434', button='#1717aa', ink='#c8c8c8')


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


def quest(image, text, at=(60, 70), zoom=1., size=21, font='arial.ttf', skip=0, rows=99):
    """The standard quest window, about 1000 by 740 at zoom 1. Returns the lines that show."""
    draw = ImageDraw.Draw(image)

    def box(left, top, right, bottom, colour):
        draw.rectangle([round(v) for v in (at[0]+(left-60)*zoom, at[1]+(top-70)*zoom,
                                           at[0]+(right-60)*zoom, at[1]+(bottom-70)*zoom)], fill=WINDOW[colour])
    box(60, 80, 1060, 805, 'rail')
    box(63, 83, 1057, 802, 'dark')
    box(180, 70, 910, 82, 'cap')
    box(76, 124, 1040, 126, 'line')
    box(716, 126, 717, 762, 'line')
    box(728, 126, 729, 762, 'line')
    box(516, 774, 604, 786, 'button')
    letters = face(size, font)
    lines = wrap(text, letters, 560*zoom)[skip:skip+rows]
    for i, line in enumerate(lines):
        draw.text((at[0]+56*zoom, at[1]+92*zoom+i*round(size*1.42)), line, font=letters, fill=WINDOW['ink'])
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
