"""Preferences. Everything here already works with its default."""
import threading

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QLineEdit, QMessageBox, QPushButton, QWidget

import controls
import live_audio
import screen
from ui import theme
from ui.picker import Picker
from ui.widgets import Choice, Segments, Slide, Switch, button, card, column, empty, label, row, rule, scroll, tool


class KeyButton(QPushButton):
    """Press it, then press the new shortcut."""
    chosen = Signal(str)

    def __init__(self, name, value):
        super().__init__(value)
        self.value = value
        self.setCheckable(True)
        self.setMinimumWidth(190)
        self.setAccessibleName('Shortcut for '+name)
        self.toggled.connect(lambda on: self.setText('Press the keys…' if on else self.value))

    def keyPressEvent(self, event):
        if not self.isChecked():
            return super().keyPressEvent(event)
        key = event.key()
        if key == Qt.Key.Key_Escape:
            return self.setChecked(False)
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            return self.take('Off')
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta):
            return
        held = event.modifiers()
        mods = '+'.join(n for n, m in (('Ctrl', Qt.KeyboardModifier.ControlModifier), ('Alt', Qt.KeyboardModifier.AltModifier),
                                       ('Shift', Qt.KeyboardModifier.ShiftModifier)) if held & m)
        name = f'F{key-Qt.Key.Key_F1+1}' if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F11 else chr(key) if 65 <= key <= 90 else ''
        combo = f'{mods}+{name}'
        if combo in controls.OPTIONS:
            self.take(combo)
        else:
            self.setText('Use Ctrl, Alt or Shift, two of them, with a letter or F1 to F11')

    def take(self, value):
        self.value = value
        self.setChecked(False)
        self.setText(value)
        self.chosen.emit(value)

    def focusOutEvent(self, event):
        self.setChecked(False)
        super().focusOutEvent(event)


def line(title, detail, control):
    """One setting: what it is on the left, its control on the right."""
    words = column(label(title), *([label(detail, 'muted', True) if isinstance(detail, str) else detail] if detail else []), gap=2)
    box = row(words, control, gap=24)
    box.setStretch(0, 1)
    return box


def section(title, *items):
    parts = []
    for item in items:
        if parts:
            parts.append(rule())
        parts.append(item)
    return column(label(title, 'head'), card(*parts, gap=14), gap=9)


class Settings(QWidget):
    plugged = Signal(str)

    def __init__(self, host):
        super().__init__()
        self.host, self.core = host, host.core
        prefs, put = self.core.prefs, self.core.set

        self.devices = Choice('Output device', [], None, lambda name: put('studio_device', name))
        self.devices.setMinimumWidth(250)
        self.fill_devices()
        self.pace_text = label(kind='muted')
        pace = Slide('Pace', 75, 130, round(100*prefs['speed']), self.pace)
        self.pace_text.setText(f'{pace.value()}%')
        self.depth_text = label(kind='muted')
        drama = Slide('Expression', 0, 100, round(prefs['intensity']), self.drama)
        self.depth_text.setText(f'{drama.value()}%')
        for slide in (pace, drama):
            slide.setFixedWidth(210)
        for text in (self.pace_text, self.depth_text):
            text.setFixedWidth(42)
        policy = Segments([('switch', 'Move on to it'), ('queue', 'Finish everything first')], prefs['policy'])
        policy.picked.connect(lambda key: put('policy', key))

        self.ask_text, self.spot_text = label(kind='muted', wrap=True), label(kind='muted', wrap=True)
        ask = line('Read only when I ask', self.ask_text,
                   Switch('Read only when I ask', prefs['ask'], lambda on: put('ask', on)))
        self.wait_text = label(f'{prefs["wait"]:g} s')
        self.wait_text.setFixedWidth(42)
        seconds = Slide('Wait before reading', 0, 16, round(2*prefs['wait']), self.wait)
        seconds.setFixedWidth(210)
        pause = line('Wait before reading', 'Leaves time for what people say aloud when you click on them.',
                     self.wrap(seconds, self.wait_text))
        spot = line('Button on quest windows', self.spot_text,
                    Switch('Button on quest windows', prefs['button'], lambda on: put('button', on)))

        self.sound_text = label(kind='muted', wrap=True)
        sound = row(column(label('Output device'), self.sound_text, gap=2), self.devices,
                    button('Test sound', self.core.test_sound), gap=12)
        sound.setStretch(0, 1)

        self.expressive_text = label(kind='muted', wrap=True)
        self.expressive = Switch('Expressive voice', prefs['quality'] == 'Automatic',
                                 lambda on: put('quality', 'Automatic' if on else 'Standard'))
        self.expressive_install = button('Install', self.core.install_expressive)
        expressive = row(column(label('Expressive voice'), self.expressive_text, gap=2),
                         self.expressive_install, self.expressive, gap=24)
        expressive.setStretch(0, 1)

        self.ahead_text = label(kind='muted', wrap=True)
        ahead = row(column(label('Prepare quests near you'), self.ahead_text, gap=2),
                    Switch('Prepare quests near you', prefs['prepare'], lambda on: put('prepare', on)), gap=24)
        ahead.setStretch(0, 1)

        self.word, self.sound = QLineEdit(), QLineEdit()
        self.word.setPlaceholderText('Written, such as Eärendil')
        self.sound.setPlaceholderText('Spoken, such as Eh-aren-dil')
        for box in (self.word, self.sound):
            box.returnPressed.connect(self.add_word)
        self.words = column(gap=6)
        words = column(label('Pronunciation'),
                       label('Teach it how to say a name. What you read on screen stays as written.', 'muted', True),
                       row(self.word, self.sound, button('Listen', self.hear_word), button('Add', self.add_word), gap=8),
                       self.words, gap=8)

        self.keys = [KeyButton(name, key) for name, key in zip(controls.ACTIONS, prefs['shortcuts'])]
        for key in self.keys:
            key.chosen.connect(lambda *_: self.keep_keys())
        self.key_note = label('Click one, then press the new keys. Backspace turns it off.', 'muted', True)
        keys = column(self.key_note, *(line(name, '', key) for name, key in zip(controls.ACTIONS, self.keys)), gap=8)

        self.area_text = label(kind='muted', wrap=True)
        self.area_switch = Switch('Fixed reading area', prefs['use_region'], lambda on: put('use_region', on))
        self.area_name = button('Mark the name', lambda: self.pick(True), 'plain')
        area = row(column(label('Fixed reading area'), self.area_text, gap=2), self.area_name,
                   button('Mark the text', lambda: self.pick(False)), self.area_switch, gap=12)
        area.setStretch(0, 1)
        self.learn_text, self.scan_text = label(kind='muted', wrap=True), label(kind='muted', wrap=True)
        self.learned = button('Clear', self.clear_layouts)
        learn = row(column(label('Remembered windows'), self.learn_text, gap=2), self.learned,
                    Switch('Remember windows', prefs['learning'], lambda on: put('learning', on)), gap=12)
        learn.setStretch(0, 1)
        self.plug_text = label('A small add-on for the game that reports who you have selected. '
                               'After installing it, load VoiceNext from the plugin manager in LOTRO.', 'muted', True)
        plug = row(column(label('Speaker names from the game'), self.plug_text, gap=2), button('Install', self.plug), gap=24)
        plug.setStretch(0, 1)

        self.copy, self.details = button('Copy report', self.copy_report), button('Save details', self.save_details)
        self.copied, self.stored = QTimer(self), QTimer(self)
        for timer, item in (self.copied, self.copy), (self.stored, self.details):
            timer.setSingleShot(True)
            timer.setInterval(2000)
            timer.timeout.connect(lambda item=item, text=item.text(): item.setText(text))
        body = QWidget()
        body.setLayout(column(
            column(label('Settings', 'title'), label('Changes apply at once.', 'muted'), gap=3),
            section('General',
                    line('Start listening when this app opens', '', Switch('Start listening', prefs['listen'], lambda on: put('listen', on))),
                    line('Keep running in the tray when closed', 'Quests are still read while the window is hidden.',
                         Switch('Keep in tray', prefs['tray'], lambda on: put('tray', on))),
                    line('Start as administrator', 'Windows asks for your confirmation at each start. Without it the app works as well.',
                         Switch('Start as administrator', prefs['admin'], lambda on: put('admin', on))),
                    ask, pause, spot,
                    line('When a new quest opens mid-speech', 'Speech fades out between two words, never in the middle of one.', policy)),
            section('Voice',
                    sound,
                    line('Pace', '', self.wrap(pace, self.pace_text)),
                    line('Expression', 'How much mood changes the delivery.', self.wrap(drama, self.depth_text)),
                    expressive, ahead, words),
            section('Shortcuts', keys),
            section('Reading the game', self.scan(), area, learn, plug),
            section('About', line(f'LOTRO Voice Next {host.version}', 'Free and open source. Nothing you read or hear leaves this computer.',
                                  button('Open data folder', self.folder)),
                    line('Something does not work?', 'Copy report takes what the app can see of the game and your sound devices, without '
                         'dialogue and names. Save details makes a file that also holds pictures of the game and the text of the last '
                         'few quests. It stays on this computer until you send it.', self.wrap(self.copy, self.details))),
            None, gap=24, margins=(32, 28, 32, 28)))
        self.setLayout(column(scroll(body), gap=0))
        self.plugged.connect(self.plug_text.setText)
        self.show_words()
        self.refresh()

    @staticmethod
    def wrap(*items):
        box = QWidget()
        box.setLayout(row(*items, gap=12))
        return box

    def scan(self):
        return column(label('Last look at the screen'), self.scan_text, gap=2)

    def sound_state(self):
        """What is known about the way from a line to the speakers."""
        core = self.core
        if core.testing == 'running':
            return 'Playing two notes…'
        if core.silent or core.testing == 'failed':
            return core.silent or 'Windows did not take the sound.'
        if core.testing == 'passed':
            return ('Windows took the sound. If you heard nothing, look at the volume of this app in the Windows volume mixer, '
                    'or choose another device.')
        return {'': 'Two notes show whether sound comes out.', 'read': 'Last line: read, and its voice is being made.',
                'made': 'Last line: voice made, not yet played.', 'played': 'Last line: read, spoken and taken by Windows.'}[core.stage]

    def refresh(self):
        key = self.core.prefs['shortcuts'][5]
        self.ask_text.setText('Press the gold button on the quest window'+(f', or {key} in the game.' if key != 'Off' else '.'))
        self.spot_text.setText('LOTRO has the screen for itself, so the button cannot be shown. Choose full screen (windowed) in its '
                               'graphics options.' if self.host.overlay.alone else
                               'Starts and stops the reading of the quest it sits on.')
        core = self.core
        self.sound_text.setText(self.sound_state())
        state = core.studio_state()
        self.expressive_text.setText({
            'unsupported': 'A voice model that acts out each line. It needs an NVIDIA graphics card with 8 GB of memory.',
            'available': f'Your {core.gpu[0] if core.gpu else "graphics card"} can run a voice model that acts out each line. '
                         'One download of about 8 GB, with 25 GB of free disk space.',
            'installing': core.studio_text or 'Installing. You can keep playing.',
            'loading': 'Loading on your graphics card. The standard voice fills in until it is ready.',
            'ready': 'Ready on your graphics card.'+(' While you play, the game leaves it too little time, so there are pauses between '
                     'phrases. Limiting the frame rate of the game helps.' if (core.studio.pace or 2) < .95 else ''),
            'failed': 'It could not start, so the standard voice is used. '+core.studio.problem,
            'off': 'Off. The standard voice is used.' if core.prefs['quality'] == 'Standard' else
                   'Resting. It loads again with the next quest.'}[state])
        self.expressive_install.setVisible(state in ('available', 'failed'))
        self.expressive_install.setText('Install' if state == 'available' else 'Repair')
        self.expressive.setVisible(state not in ('available', 'unsupported', 'installing'))
        region = core.prefs.get('region')
        self.area_text.setText('Quests are found anywhere on screen without this. Use it only if your interface confuses detection.'
                               if not region else 'Only the marked text is read.' if core.prefs['use_region'] else
                               'Saved, but not in use.')
        self.area_switch.setVisible(bool(region))
        self.area_name.setVisible(bool(region))
        self.area_switch.setChecked(bool(core.prefs['use_region']))
        self.tick()

    def tick(self):
        watcher = self.core.watcher
        heard = screen.addon()
        if heard != 'missing':
            self.plug_text.setText(
                'Installed. In LOTRO, open the plugin manager and load VoiceNext.' if heard == 'silent' else
                'Connected. It last reported '+('a moment ago.' if heard < 90 else f'{heard//60} minutes ago.' if heard < 7200 else
                                                 'some time ago. Load VoiceNext in the plugin manager if it is not running.'))
        self.scan_text.setText(watcher.problem or watcher.detail)
        self.ahead_text.setText(self.core.stock.describe())
        count = len(watcher.memory.items) if watcher.memory else 0
        self.learn_text.setText('It learns what your quest windows look like, as plain outlines without text. '
                                f'{count or "None"} saved.')
        self.learned.setVisible(bool(count or watcher.problem))

    def fill_devices(self):
        try:
            names = [n.split(' · ', 1)[-1] for n in live_audio.devices()]
        except (OSError, AttributeError):
            names = []
        names = list(dict.fromkeys(['Windows default', *names]))
        saved = (self.core.prefs.get('studio_device') or 'Windows default').split(' · ', 1)[-1]
        if saved not in names:
            names.append(saved)
        self.devices.clear()
        for name in names:
            self.devices.addItem(name, name)
        self.devices.setCurrentIndex(self.devices.findData(saved))

    def showEvent(self, event):
        self.fill_devices()     # Headphones may have been plugged in since.
        super().showEvent(event)

    def wait(self, value):
        self.wait_text.setText(f'{value/2:g} s')
        self.core.set('wait', value/2)

    def pace(self, value):
        self.pace_text.setText(f'{value}%')
        self.core.set('speed', value/100)

    def button_state(self):
        return 'button on the quest: '+(self.host.overlay.describe() if self.core.prefs['button'] else 'switched off')

    def copy_report(self):
        QApplication.clipboard().setText(self.core.report(self.host.version)+'\n'+self.button_state())
        self.copy.setText('Copied')
        self.copied.start()

    def save_details(self):
        try:
            path = self.core.save_report(self.host.version, self.button_state())
        except OSError as exc:
            return self.host.toast('The details could not be saved. '+str(exc))
        self.folder(path.parent)
        self.details.setText('Saved')
        self.stored.start()

    def drama(self, value):
        self.depth_text.setText(f'{value}%')
        self.core.set('intensity', value)

    # Pronunciation
    def add_word(self):
        word, sound = self.word.text().strip(), self.sound.text().strip()
        if word and sound:
            self.core.set('words', {**self.core.prefs.get('words', {}), word: sound})
            self.word.clear()
            self.sound.clear()
            self.word.setFocus()
            self.show_words()

    def hear_word(self):
        text = self.sound.text().strip() or self.word.text().strip()
        if text:
            self.core.preview(text=text+'.')

    def drop_word(self, word):
        self.core.set('words', {k: v for k, v in self.core.prefs.get('words', {}).items() if k != word})
        self.show_words()

    def show_words(self):
        empty(self.words)
        for word, sound in self.core.prefs.get('words', {}).items():
            box = QWidget()
            box.setLayout(row(label(word), label(sound, 'muted'), None,
                              tool('close', f'Remove {word}', lambda word=word: self.drop_word(word), theme.MUTED, size=16)))
            self.words.addWidget(box)

    # Shortcuts
    def keep_keys(self):
        keys = [key.value for key in self.keys]
        if controls.valid(keys):
            self.core.set('shortcuts', keys)
            self.host.rebind()
        else:
            self.key_note.setText('Two actions share the same shortcut. Change one of them to save.')

    def keys_changed(self, failed):
        self.key_note.setText('Another program already uses '+', '.join(failed)+'. Pick different keys.' if failed else
                              'Click one, then press the new keys. Backspace turns it off.')

    # Reading the game
    def pick(self, name):
        Picker(self.host, name).begin()

    def clear_layouts(self):
        if QMessageBox.question(self, 'Clear remembered windows',
                                'It will learn your windows again as you play. Clear them?') == QMessageBox.StandardButton.Yes:
            try:
                self.core.watcher.clear()
            except OSError as exc:
                self.host.toast('They could not be cleared. '+str(exc))
            self.tick()

    def plug(self):
        def work():
            try:
                screen.install_plugin()
                self.plugged.emit('Installed. In LOTRO, open the plugin manager and load VoiceNext.')
            except OSError as exc:
                self.plugged.emit(str(exc))
        threading.Thread(target=work, daemon=True).start()

    def folder(self, path=None):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path or self.core.root)))
