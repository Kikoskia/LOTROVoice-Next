"""The main window, the playback bar and the tray icon."""
import time

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QApplication, QButtonGroup, QLabel, QMenu, QStackedWidget, QSystemTrayIcon, QWidget)

from ui import theme
from ui.cast import Cast
from ui.home import COLOURS, Home
from ui.overlay import Overlay
from ui.settings import Settings
from ui.widgets import Dot, Elided, Portrait, Slide, button, column, label, row, tool


FAST, SLOW = 50, 1000    # Milliseconds between updates while something moves, and otherwise.


def core_wants(core):
    """The button belongs on quest windows while listening is on."""
    return core.prefs['button'] and core.listening


class Bar(QWidget):
    """Always in reach: who is speaking, and the controls for it."""
    def __init__(self, host):
        super().__init__()
        self.setObjectName('bar')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedHeight(74)
        self.core = core = host.core
        self.face, self.name, self.sub = Portrait(38), Elided(), Elided('small')
        self.name.setStyleSheet('font-weight:600;')
        self.name.setFixedWidth(210)
        self.sub.setFixedWidth(210)
        self.replay = tool('replay', 'Replay the last line', lambda: core.replay(), size=21)
        self.play = tool('pause', 'Pause', self.toggle, theme.ON_GOLD, 'play', 22)
        self.halt = tool('stop', 'Stop speaking', core.stop, size=20)
        sound = QLabel()
        sound.setPixmap(theme.draw(theme.ICONS['volume'], 20, theme.MUTED))
        self.volume = Slide('Volume', 0, 100, round(core.prefs['volume']), lambda v: core.set('volume', v), 2)
        self.volume.setFixedWidth(120)
        left, right = QWidget(), QWidget()
        left.setLayout(row(self.face, column(None, self.name, self.sub, None, gap=1), None, gap=12))
        right.setLayout(row(None, sound, self.volume, gap=10))
        box = row(left, self.replay, self.play, self.halt, right, gap=12, margins=(20, 0, 24, 0))
        box.setStretch(0, 1)
        box.setStretch(4, 1)
        self.setLayout(box)
        self.refresh()

    def toggle(self):
        if self.core.current or self.core.player.paused:
            self.core.hold()
        else:
            self.core.replay()

    def refresh(self):
        core, now = self.core, self.core.current
        last = now or (core.history[0] if core.history else None)
        held = core.player.paused
        self.face.setVisible(bool(last))
        if last:
            self.face.show_name(last.name)
        self.name.setText((last.name or 'Narrator') if last else '')
        self.sub.setText(last.text if last else '')
        speaking = bool(now) and not held
        self.play.setIcon(theme.icon('pause' if speaking else 'play', theme.ON_GOLD, 22))
        tip = 'Pause' if speaking else 'Resume' if held else 'Play the last line'
        self.play.setToolTip(tip)
        self.play.setAccessibleName(tip)
        self.play.setEnabled(bool(now or held or core.history) and core.voices_ready)
        self.replay.setEnabled(bool(core.history) and core.voices_ready)
        self.halt.setEnabled(bool(now or held))


class Window(QWidget):
    PAGES = ('Now', 'now'), ('Characters', 'cast'), ('Settings', 'settings')

    def __init__(self, core, bridge, version, rebind=lambda: None):
        super().__init__()
        self.core, self.version, self.rebind = core, version, rebind
        self.leaving = False
        self.setObjectName('root')
        self.setWindowTitle('LOTRO Voice Next')
        self.setWindowIcon(theme.app_icon())
        self.setMinimumSize(900, 650)
        self.resize(1040, 740)

        mark = QLabel()
        mark.setPixmap(theme.draw(theme.MARK, 30))
        side = QWidget()
        side.setObjectName('side')
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        side.setFixedWidth(206)
        self.nav = QButtonGroup(self)
        tabs = []
        for i, (title, picture) in enumerate(self.PAGES):
            item = button('  '+title, lambda i=i: self.go(i), 'nav')
            item.setIcon(theme.icon(picture, theme.MUTED, 20))
            item.setCheckable(True)
            item.setShortcut(f'Ctrl+{i+1}')
            item.setToolTip(f'Ctrl+{i+1}')
            self.nav.addButton(item, i)
            tabs.append(item)
        tabs[0].setChecked(True)
        self.dot, self.state = Dot(), label(kind='muted', wrap=True)
        side.setLayout(column(row(mark, label('LOTRO Voice', 'brand'), None, margins=(6, 0, 0, 14)), *tabs, None,
                              row(self.dot, self.state, gap=6, margins=(6, 0, 0, 0)),
                              row(label(f'Version {version}', 'small'), margins=(6, 4, 0, 0)), gap=5, margins=(14, 22, 14, 14)))
        side.layout().itemAt(side.layout().count()-2).layout().setStretch(1, 1)

        self.overlay = Overlay(core.press, self.retire_button)
        self.home, self.cast, self.settings = Home(self), Cast(self), Settings(self)
        self.pages = QStackedWidget()
        for page in (self.home, self.cast, self.settings):
            self.pages.addWidget(page)
        self.bar = Bar(self)
        upper = row(side, self.pages, gap=0)
        upper.setStretch(1, 1)
        main = column(upper, self.bar, gap=0)
        main.setStretch(0, 1)
        self.setLayout(main)

        self.note = QLabel(self)
        self.note.setObjectName('note')
        self.note.setWordWrap(True)
        self.note.setStyleSheet(f'background:{theme.RAISED};border:1px solid {theme.GOLD};border-radius:10px;padding:11px 16px;')
        self.note.hide()
        self.note_timer = QTimer(self)
        self.note_timer.setSingleShot(True)
        self.note_timer.timeout.connect(self.note.hide)

        self.build_tray()
        bridge.news.connect(self.hear)
        # Several pieces of news in a row are shown together, and nothing is drawn while hidden.
        self.soon = QTimer(self)
        self.soon.setSingleShot(True)
        self.soon.setInterval(15)
        self.soon.timeout.connect(self.refresh)
        self.beat = QTimer(self)
        self.beat.timeout.connect(self.tick)
        self.beat.start(SLOW)
        self.ticked = self.tended = 0.
        self.fresh = True       # Nothing has been drawn yet.
        self.refresh()
        self.setFocus()

    # News from the core
    def hear(self, kind, value):
        if kind == 'line':
            self.home.line(*value)
            self.soon.start()
        elif kind == 'history':
            self.home.arrived()
            if self.pages.currentIndex() == 1:
                self.cast.fill()        # Somebody new may have spoken.
        elif kind == 'cast':
            self.cast.fill()
            self.cast.update_name()
        elif kind == 'note':
            self.toast(value)
        elif kind == 'key':
            self.key(value)
        elif kind == 'keys':
            self.settings.keys_changed(value)
        elif kind == 'show':
            self.reveal()
        elif kind == 'quest':
            self.overlay.place(value if core_wants(self.core) else None)
        else:
            self.soon.start()
            if kind == 'ready':
                self.cast.show_name(self.cast.name)

    def refresh(self):
        state, title, _ = self.core.status()
        self.overlay.show_state(bool(self.core.current or self.core.narrator.busy) and not self.core.player.paused)
        if not core_wants(self.core):
            self.overlay.hide()
        elif self.core.quest and not self.overlay.isVisible():      # Switched on while a quest is open.
            self.overlay.place(self.core.quest)
        if self.isVisible() or self.fresh:
            self.home.refresh()
            if self.pages.currentIndex() == 2 or self.fresh:
                self.settings.refresh()
            self.bar.refresh()
            self.fresh = False
        # Nothing needs to move while the game is being played and nobody speaks.
        moving = state == 'speaking' or state == 'listening' and self.isActiveWindow()
        self.beat.setInterval(FAST if moving and self.isVisible() else SLOW)
        self.dot.show_state(COLOURS[state], state in ('listening', 'speaking'))
        self.state.setText(title)
        self.tray.setToolTip('LOTRO Voice Next\n'+title)
        self.tray_listen.setChecked(self.core.listening)
        self.tray_hold.setText('Resume speech' if self.core.player.paused else 'Pause speech')
        self.tray_hold.setEnabled(bool(self.core.current or self.core.player.paused))

    def tick(self):
        now = time.monotonic()
        if self.isVisible() and not self.isMinimized():
            if self.pages.currentIndex() == 0:
                self.home.meter.tick(self.core.player.level if self.core.current else 0.)
            self.dot.tick()
            if self.pages.currentIndex() == 2 and now-self.ticked > .9:
                self.ticked = now
                self.settings.tick()
        if now-self.tended > 2.9:
            self.tended = now
            self.core.tend()

    def showEvent(self, event):
        super().showEvent(event)
        self.soon.start()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and hasattr(self, 'soon'):
            self.soon.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.soon.start()

    # Moving around
    def go(self, index):
        self.pages.setCurrentIndex(index)
        self.nav.button(index).setChecked(True)
        if index == 1:
            self.cast.fill()
            self.cast.show_name(self.cast.name)
        elif index == 2:
            self.settings.refresh()

    def open_character(self, name):
        self.go(1)
        self.cast.open(name)

    def retire_button(self):
        """It disturbed the game, so it goes for good. Settings tells why, and can bring it back."""
        self.core.set('button_why', self.overlay.fate)
        self.core.set('button', False)
        self.toast('The button on quest windows is switched off, because it disturbed LOTRO. Quests are still read. See Settings.')

    def retry(self):
        self.core.retry()

    def toast(self, text):
        self.note.setText(text)
        self.note.setFixedWidth(min(460, self.width()-240))
        self.note.adjustSize()
        self.place_note()
        self.note.show()
        self.note.raise_()
        self.note_timer.start(max(4500, 70*len(text)))

    def place_note(self):
        self.note.move(206+(self.width()-206-self.note.width())//2, self.height()-90-self.note.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.place_note()

    def key(self, index):
        """Global shortcuts, in the order of controls.ACTIONS."""
        core = self.core
        (lambda: core.watcher.ask('quest'), lambda: core.watcher.ask('ignore'), lambda: core.listen(not core.listening),
         core.replay, core.hold, lambda: core.watcher.ask('read'), self.reveal, core.stop)[index]()

    # Tray
    def build_tray(self):
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        menu = QMenu(self)
        def add(text, action, check=False):
            item = QAction(text, menu)
            item.setCheckable(check)
            item.triggered.connect(lambda *_: action())
            menu.addAction(item)
            return item
        add('Open', self.reveal)
        menu.addSeparator()
        self.tray_listen = add('Listen for quests', lambda: self.core.listen(not self.core.listening), True)
        self.tray_hold = add('Pause speech', self.core.hold)
        add('Replay the last line', self.core.replay)
        menu.addSeparator()
        add('Quit', self.leave)
        self.menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda why: self.reveal() if why in (
            QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        self.tray.show()

    def reveal(self):
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    def leave(self):
        self.leaving = True
        self.close()

    def closeEvent(self, event):
        if not self.leaving and self.core.prefs['tray'] and QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            if not self.core.prefs.get('tray_told'):
                self.core.set('tray_told', True)
                self.tray.showMessage('Still listening', 'LOTRO Voice keeps reading quests from here. Right-click to quit.',
                                      self.windowIcon(), 6000)
            return
        event.accept()
        self.overlay.hide()
        self.beat.stop()
        self.tray.hide()
        QApplication.quit()
