"""What is happening right now: the status, the line being spoken and the last few lines."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QFrame, QProgressBar, QSizePolicy, QTextEdit, QWidget

from ui import theme
from ui.widgets import Elided, Meter, Portrait, Switch, button, card, column, empty, label, row, rule, scroll, tool

COLOURS = {'problem': theme.RED, 'setup': theme.AMBER, 'held': theme.AMBER, 'speaking': theme.GOLD,
           'off': theme.FAINT, 'listening': theme.GREEN, 'waiting': theme.MUTED}


class Words(QTextEdit):
    """The dialogue, with the sentence being spoken picked out."""
    def __init__(self):
        super().__init__()
        self.showing = None
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFont(theme.serif(19))
        self.setStyleSheet('font-size:19px;')
        self.document().setDocumentMargin(0)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setAccessibleName('Dialogue')
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.document().documentLayout().documentSizeChanged.connect(self.fit)

    def fit(self, size):
        """As tall as the text, within reason. Longer quests scroll with the speech."""
        self.setFixedHeight(round(max(54, min(size.height()+4, 300))))

    def show_text(self, text, span=None):
        if (text, span) == self.showing:
            return      # Leaves a selection and the scroll position alone.
        if not self.showing or self.showing[0] != text:
            self.setPlainText(text)
        self.showing = text, span
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.SelectionType.Document)
        form = QTextCharFormat()
        form.setFontFamilies(theme.SERIF)
        form.setForeground(QColor(theme.MUTED if span else theme.TEXT))
        cursor.setCharFormat(form)
        if span:
            cursor.setPosition(span[0])
            cursor.setPosition(span[1], QTextCursor.MoveMode.KeepAnchor)
            form.setForeground(QColor(theme.TEXT))
            cursor.setCharFormat(form)
            cursor.clearSelection()
            self.setTextCursor(cursor)
            self.ensureCursorVisible()


class Entry(QWidget):
    """One earlier line."""
    def __init__(self, request, replay, change):
        super().__init__()
        face = Portrait(34)
        face.show_name(request.name)
        name = label(request.name or 'Narrator')
        name.setStyleSheet('font-weight:600;')
        said = Elided('muted')
        said.setText(request.text)
        box = row(face, gap=12, margins=(0, 7, 0, 7))
        box.addLayout(column(name, said, gap=2), 1)
        box.addWidget(button('Voice', lambda: change(request.name), 'plain', 'Change this voice'))
        box.addWidget(tool('replay', 'Replay this line', lambda: replay(request), theme.MUTED))
        self.setLayout(box)


class Home(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host, self.core = host, host.core
        self.shown = None
        self.title, self.detail = label(kind='title'), label(kind='muted', wrap=True)
        self.switch = Switch('Listening', self.core.listening, self.core.listen)
        caption = label('Listen', 'muted')
        header = row(column(self.title, self.detail, gap=3), None, caption, self.switch, gap=12)
        header.setStretch(0, 1)
        header.setStretch(1, 0)

        self.step = label(wrap=True)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.again = button('Try again', host.retry, 'primary')
        self.unlock = button('Repair access', self.core.unlock, 'primary')
        self.language = button('Open Windows settings', self.open_language, 'primary')
        self.outputs = button('Open Windows sound settings', self.open_sound, 'primary')
        self.setup = card(self.step, self.bar, row(self.unlock, self.again, self.language, self.outputs, None), gap=12)

        self.offer = card(row(
            column(label('A more expressive voice is available', 'head'),
                   label('Your NVIDIA card can run a voice model that acts out each line. It is a one-time download '
                         'of about 8 GB and needs 25 GB of free disk space. You can keep playing meanwhile.', 'muted', True), gap=4),
            button('Not now', self.decline, 'plain'), button('Install', self.accept, 'primary'), gap=12))
        self.offer.layout().itemAt(0).layout().setStretch(0, 1)

        self.face, self.name, self.voice = Portrait(48), label(kind='head'), label(kind='muted')
        self.meter = Meter()
        self.change = button('Change voice', self.change_voice, 'plain')
        self.words = Words()
        self.sample = button('Hear a sample', lambda: self.core.preview(), 'primary')
        who = row(self.face, column(self.name, self.voice, gap=1), None, self.meter, self.change, gap=14)
        self.now = card(who, self.words, row(self.sample, None), gap=14, pad=22)

        self.recent_title = label('Earlier', 'head')
        self.recent = column(gap=0)
        self.list = card(self.recent, pad=16)
        body = QWidget()
        body.setLayout(column(header, self.setup, self.offer, self.now, self.recent_title, self.list, None,
                              gap=18, margins=(32, 28, 32, 28)))
        self.setLayout(column(scroll(body), gap=0))
        self.show_history()
        self.refresh()

    def refresh(self):
        state, title, detail = self.core.status()
        if state == 'speaking':     # The card below already says who is talking.
            detail = 'Listening continues in the background.' if self.core.listening else 'Listening is off.'
        self.title.setText(title)
        self.detail.setText(detail)
        self.switch.setChecked(self.core.listening)
        step = self.core.step
        reader = state == 'problem' and 'OCR' in detail     # Windows lacks its English text reader.
        if reader:
            self.detail.setText('Windows needs one more component to read English text.')
            self.step.setText('Add English (United States) under Language, with its optional text recognition feature. '
                              'Reading begins by itself afterwards. If it does not, reopen this app.')
        elif self.core.problem:
            self.detail.setText('The voices could not be prepared.')
        silent = self.core.voices_ready and self.core.silent
        if silent and not reader:
            self.detail.setText('Quests are read, but you cannot hear them.')
            self.step.setText(silent)
        self.outputs.setVisible(bool(silent))
        self.setup.setVisible(bool(step or self.core.problem or reader or silent))
        self.language.setVisible(reader)
        self.again.setVisible(bool(self.core.problem) and not self.core.locked)
        self.unlock.setVisible(bool(self.core.problem) and self.core.locked)
        self.bar.setVisible(bool(step))
        if step:
            text, fraction = step
            if not silent:
                self.step.setText('Adding the quest library. You can already play.' if self.core.voices_ready else text)
            self.bar.setRange(0, 0 if fraction is None else 1000)
            if fraction is not None:
                self.bar.setValue(round(1000*fraction))
        elif self.core.problem:
            self.step.setText(self.core.problem)
        self.offer.setVisible(self.core.studio_state() == 'available' and self.core.voices_ready
                              and not self.core.prefs.get('offer_hidden'))
        self.sample.setEnabled(self.core.voices_ready)
        if not self.core.current and not self.core.narrator.busy:
            self.idle()

    def line(self, request, span):
        self.show_request(request, span)

    def arrived(self):
        """Show new dialogue at once, a moment before it is heard."""
        if self.core.history and not (self.core.current and self.core.prefs['policy'] == 'queue'):
            self.show_request(self.core.history[0])
        else:
            self.show_history()

    def show_request(self, request, span=None):
        if self.shown is not request:
            self.shown = request
            self.show_history()
        self.face.show_name(request.name)
        self.name.setText(request.name or 'Narrator')
        self.voice.setText(f'{request.voice}'+(' · expressive' if request.role else ''))
        self.words.show_text(request.text, span)
        self.change.setVisible(True)
        self.sample.setVisible(False)

    def idle(self):
        last = self.shown
        if last:
            self.words.show_text(last.text)
            return
        self.face.show_name('')
        self.name.setText('Welcome')
        self.voice.setText('Each character gets a voice of their own')
        self.words.show_text('Open any quest in the game and it will be read aloud. There is nothing to press. '
                             'People you meet keep the same voice from then on.')
        self.change.setVisible(False)
        self.sample.setVisible(True)

    def show_history(self):
        empty(self.recent)
        rows = [r for r in self.core.history if not self.shown or (r.text, r.name) != (self.shown.text, self.shown.name)][:12]
        for i, request in enumerate(rows):
            if i:
                self.recent.addWidget(rule())
            self.recent.addWidget(Entry(request, self.core.replay, self.host.open_character))
        self.list.setVisible(bool(rows))
        self.recent_title.setVisible(bool(rows))

    def change_voice(self):
        if self.shown:
            self.host.open_character(self.shown.name)

    def open_language(self):
        QDesktopServices.openUrl(QUrl('ms-settings:regionlanguage'))

    def open_sound(self):
        QDesktopServices.openUrl(QUrl('ms-settings:sound'))

    def accept(self):
        self.core.install_expressive()

    def decline(self):
        self.core.set('offer_hidden', True)
