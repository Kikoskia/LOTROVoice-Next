"""Everyone met so far, and the voice each of them uses."""
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QLineEdit, QListWidget, QListWidgetItem, QWidget

from ensemble import CASTING, FEMALE, NAMES, describe, identity
from direction import ACTORS
from ui import theme
from ui.widgets import Choice, Elided, Portrait, Slide, button, card, column, label, row, rule

NARRATOR = 'Narrator'
GROUPS = {'Any': '', 'Human': 'Human', 'Narrator': 'Reads anything without a speaker'}


def pretty(sid):
    return NAMES[sid].replace(' + ', ' and ')


class Cast(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host, self.core = host, host.core
        self.name = ''
        self.filling = False

        self.search = QLineEdit()
        self.search.setPlaceholderText('Find or add a character')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda *_: self.fill())
        self.search.returnPressed.connect(self.add)
        self.list = QListWidget()
        self.list.setAccessibleName('Characters')
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list.currentItemChanged.connect(self.picked)
        self.new = button('', self.add)
        left = QWidget()
        left.setFixedWidth(256)
        left.setLayout(column(self.search, self.new, self.list, gap=10))

        self.face, self.title, self.about = Portrait(60), Elided('title'), Elided('muted')
        self.voice_label = label('Voice')
        self.voice = Choice('Voice', [], None, self.choose)
        self.voice.setMaxVisibleItems(16)
        self.listen = button('Listen', self.audition, 'primary')
        self.listen.setIcon(theme.icon('play', theme.ON_GOLD, 16))
        self.other = button('Try another', self.another, tip='Pick a different voice that suits this character')
        self.depth = Slide('Depth', -40, 40, 0, self.deepen)
        self.depth.setObjectName('centred')
        self.depth_text = label(kind='muted')
        self.try_text = QLineEdit()
        self.try_text.setPlaceholderText('Type a line to try, or leave empty for the last one heard')
        self.try_text.returnPressed.connect(self.audition)
        self.actor_label = label('Expressive voice')
        self.actor = Choice('Expressive voice', [], None, self.act)
        self.reset = button('Back to automatic', self.release, 'plain')
        self.remove = button('Forget', self.forget, 'plain', 'Remove from this list. Meeting them again starts fresh.')
        self.detail = card(
            row(self.face, column(self.title, self.about, gap=2), gap=18), rule(),
            self.actor_label, self.actor, self.voice_label, self.voice, self.try_text, row(self.listen, self.other, None),
            row(label('Depth'), None, self.depth_text), self.depth,
            row(label('Deeper', 'small'), None, label('Lighter', 'small')), None, row(self.reset, self.remove, None), gap=13, pad=26)
        self.detail.layout().itemAt(0).layout().setStretch(1, 1)
        head = column(label('Characters', 'title'),
                      label('Voices are given out automatically and kept. Change any of them here.', 'muted', True), gap=3)
        body = row(left, self.detail, gap=22)
        body.setStretch(1, 1)
        self.setLayout(column(head, body, gap=18, margins=(32, 28, 32, 28)))
        self.layout().setStretch(1, 1)
        # Speak once the slider rests, not at every step.
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.setInterval(380)
        self.settle.timeout.connect(self.keep_depth)
        self.fill()
        self.show_name('')

    def fill(self):
        """Rebuild the list and keep the selection."""
        text = identity(self.search.text())
        rows = [dict(name='', sid=self.core.character('')['sid'])]
        rows += [c for c in self.core.characters()]
        found = [c for c in rows if text in identity(c['name'] or NARRATOR)]
        self.new.setVisible(bool(text) and not any(identity(c['name'] or NARRATOR) == text for c in rows))
        self.new.setText(f'Add “{self.search.text().strip()[:24]}”')
        self.filling = True
        self.list.clear()
        for c in found:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, c['name'])
            item.setData(Qt.ItemDataRole.AccessibleTextRole, c['name'] or NARRATOR)
            item.setSizeHint(QSize(200, 56))
            self.list.addItem(item)
            face = Portrait(34)
            face.show_name(c['name'])
            line = QWidget()
            line.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            line.setLayout(row(face, column(label(c['name'] or NARRATOR), label(pretty(c['sid']), 'small'), gap=0),
                               None, gap=11, margins=(9, 6, 8, 6)))
            self.list.setItemWidget(item, line)
            if identity(c['name']) == identity(self.name):
                self.list.setCurrentItem(item)
        self.filling = False

    def picked(self, item, _=None):
        if item and not self.filling:
            self.show_name(item.data(Qt.ItemDataRole.UserRole))

    def open(self, name):
        self.search.clear()
        self.show_name(name)
        self.fill()

    def add(self):
        name = ' '.join(self.search.text().split())
        if not name:
            return
        known = {identity(c['name']): c['name'] for c in self.core.characters()}
        if identity(name) in known or identity(name) == identity(NARRATOR):
            return self.open(known.get(identity(name), ''))
        self.name = name
        self.core.assign(name)
        self.open(name)

    def update_name(self):
        """Show what changed, unless the slider is being moved right now."""
        if not (self.depth.isSliderDown() or self.settle.isActive()):
            self.show_name(self.name)

    def show_name(self, name):
        self.name = name
        c = self.core.character(name)
        self.filling = True
        self.face.show_name(name)
        self.title.setText(c['name'] or NARRATOR)
        group = GROUPS.get(c['group'], c['group'])
        how = '' if not name else 'Voice chosen by you' if c['manual'] else 'Voice chosen automatically'
        self.about.setText(' · '.join(filter(None, [group, how])))
        self.voice.clear()
        singles = [i for i in range(28)]
        blends = [i for i in CASTING if i >= 28]
        if c['sid'] >= 28 and c['sid'] not in blends:
            blends.insert(0, c['sid'])
        for heading, ids in (('Women', [i for i in singles if i in FEMALE]), ('Men', [i for i in singles if i not in FEMALE]),
                             ('Blended women', [i for i in blends if i in FEMALE]),
                             ('Blended men', [i for i in blends if i not in FEMALE])):
            self.voice.addItem(heading.upper())
            self.voice.model().item(self.voice.count()-1).setEnabled(False)
            for i in ids:
                self.voice.addItem(f'{pretty(i)}   {describe(i).replace("Blend · ", "")}', i)
        self.voice.setCurrentIndex(self.voice.findData(c['sid']))
        self.depth.setValue(round(10*c['pitch']))
        self.say_depth()
        expressive = self.core.expressive
        for item in (self.actor, self.actor_label):
            item.setVisible(expressive)
        self.voice_label.setText('Standard voice, whenever the expressive one is not ready' if expressive else 'Voice')
        if expressive:
            self.actor.clear()
            for actor in ACTORS:
                self.actor.addItem(actor.replace('_', ' '), actor)
            self.actor.setCurrentIndex(max(0, self.actor.findData(c['actor'])))
        self.reset.setVisible(c['manual'])
        self.remove.setVisible(bool(name))
        self.listen.setEnabled(self.core.voices_ready)
        self.filling = False

    def say_depth(self):
        value = self.depth.value()/10
        way = 'deeper' if value < 0 else 'lighter'
        amount = next(text for limit, text in ((.15, 'Natural'), (1.2, 'Slightly '+way), (2.6, way.title()), (9, 'Much '+way))
                      if abs(value) <= limit)
        self.depth_text.setText(amount)

    def audition(self):
        self.core.preview(self.name, text=self.sample())

    def sample(self):
        return self.try_text.text().strip() or None

    def choose(self, sid):
        if sid is not None and not self.filling:
            self.core.assign(self.name, sid)
            self.core.preview(self.name, self.sample(), standard=True)

    def another(self):
        self.core.another(self.name)
        self.core.preview(self.name, self.sample())

    def deepen(self, _):
        self.say_depth()
        if not self.filling:
            self.settle.start()

    def keep_depth(self):
        self.core.assign(self.name, pitch=self.depth.value()/10)
        self.core.preview(self.name, self.sample())

    def act(self, actor):
        if not self.filling:
            self.core.assign(self.name, actor=actor)
            self.core.preview(self.name, text=self.sample())

    def release(self):
        self.core.release(self.name)

    def forget(self):
        name, self.name = self.name, ''
        self.core.forget(name)
