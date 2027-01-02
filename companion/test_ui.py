"""The interface, driven without a screen, a sound device or the game."""
import importlib.util
import os
import pathlib
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import zipfile

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
HAVE = importlib.util.find_spec('PySide6') is not None


class Sink:
    def write(self, pcm):
        time.sleep(len(pcm)/48000/20)

    def close(self):
        pass


@unittest.skipUnless(HAVE, 'PySide6 is not installed')
class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        cls.app = app
        from PySide6.QtWidgets import QApplication
        cls.qt = QApplication.instance() or app.application(['test'])

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.core, self.window = self.app.build(pathlib.Path(self.folder.name), Sink)
        self.core.voices_ready = True
        self.core.engine.speech = self.speech
        self.core.engine.live = lambda *what, **_: iter([self.speech(*what)])
        self.made = []
        self.core.player.start()
        self.window.show()

    def tearDown(self):
        self.window.beat.stop()
        self.window.tray.hide()
        self.window.hide()
        self.core.close()
        self.pump(.05)
        self.window.deleteLater()
        self.pump(.02)
        self.folder.cleanup()

    def speech(self, text, sid, *_, **__):
        self.made.append((text, sid))
        return b'\x10\x00'*12000

    def pump(self, seconds=.1, until=lambda: False):
        end = time.monotonic()+seconds
        while time.monotonic() < end and not until():
            self.qt.processEvents()
            time.sleep(.004)

    def test_dialogue_shows_up_everywhere(self):
        self.core.dialogue('Well met. The road is long.', 'Halbarad', False, time.monotonic())
        home = self.window.home
        self.qt.processEvents()
        self.assertEqual(home.words.toPlainText(), 'Well met. The road is long.')     # Before any sound.
        self.pump(3, lambda: self.core.current)
        self.pump(.05)
        self.assertEqual(home.name.text(), 'Halbarad')
        self.assertEqual(home.words.toPlainText(), 'Well met. The road is long.')
        self.assertEqual(self.window.bar.name.full, 'Halbarad')
        self.pump(4, lambda: not self.core.current)
        self.assertIn('Halbarad', [c['name'] for c in self.core.characters()])
        home.change_voice()
        self.assertEqual(self.window.pages.currentIndex(), 1)
        self.assertEqual(self.window.cast.title.full, 'Halbarad')

    def test_the_button_sits_on_the_quest_window(self):
        button = self.window.overlay
        self.core.listening = True
        self.core.event('quest', (300, 100, 1400, 900))
        self.pump(.1)
        self.assertTrue(button.isVisible())
        self.assertGreater(button.x(), 300)
        self.assertLess(button.x()+button.width(), 400)
        self.assertEqual(button.picture, 'play')
        self.core.dialogue('The gate is open.', '', False, time.monotonic())
        self.pump(3, lambda: button.picture == 'stop')
        self.assertEqual(button.picture, 'stop')
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.pump(1, lambda: button.picture == 'play')
        self.assertFalse(self.core.narrator.busy)
        self.core.event('quest', None)
        self.pump(.1)
        self.assertFalse(button.isVisible())
        self.core.set('button', False)
        self.core.event('quest', (300, 100, 1400, 900))
        self.pump(.1)
        self.assertFalse(button.isVisible())

    def desk(self, mode=''):
        """Windows, as the button sees it."""
        desk = Mock(**{'mode.return_value': mode, 'front.return_value': 77, 'minimized.return_value': False,
                       'leaving.return_value': False, 'kind.return_value': 'Game'})
        button = self.window.overlay
        desk.at.side_effect = lambda x, y: int(button.winId())
        button.desk, self.core.listening = desk, True
        return desk, button

    def test_the_button_stays_away_from_a_game_that_has_the_screen_for_itself(self):
        desk, button = self.desk('own')
        self.core.event('quest', (300, 100, 1400, 900))
        self.pump(.3)
        self.assertFalse(button.isVisible())
        desk.float_above.assert_not_called()        # Not for a moment.
        self.window.settings.refresh()
        self.assertIn('full screen', self.window.settings.spot_text.text())
        self.assertIn(self.core.prefs['shortcuts'][8], self.window.settings.spot_text.text())
        desk.mode.return_value = ''                 # Changed in the options of the game.
        self.window.refresh()
        self.pump(.1)
        self.assertTrue(button.isVisible())
        desk.mode.return_value = 'own'
        button.stay()
        self.assertFalse(button.isVisible())

    def test_a_button_that_puts_the_game_away_is_not_shown_in_that_mode_again(self):
        desk, button = self.desk('full 94')
        quest = lambda: (self.core.event('quest', (300, 100, 1400, 900)), self.pump(.1))
        quest()
        self.assertTrue(button.isVisible())
        desk.minimized.return_value = True
        self.pump(.5, lambda: not button.isVisible())
        self.assertFalse(button.isVisible())
        self.assertEqual(self.core.prefs['button_shy'], ['full 94'])
        desk.minimized.return_value = False
        self.window.refresh()
        quest()
        self.assertFalse(button.isVisible())
        self.assertTrue(self.core.prefs['button'])
        desk.mode.return_value = ''                 # In a window it is there as ever.
        quest()
        self.assertTrue(button.isVisible())
        desk.minimized.return_value = True          # Somebody minimized it. That is not the button's doing.
        self.pump(.3)
        self.assertEqual(self.core.prefs['button_shy'], ['full 94'])
        desk.minimized.return_value, desk.mode.return_value = False, 'full 94'
        self.window.settings.show_button(True)      # Asked for by hand it may try once more.
        self.core.event('quest', None)
        self.pump(.1)
        quest()
        self.assertTrue(button.isVisible())

    def test_the_keyboard_goes_back_to_the_game(self):
        desk, button = self.desk()
        self.core.event('quest', (300, 100, 1400, 900))
        self.pump(.03)
        desk.front.return_value = int(button.winId())
        self.pump(.3)
        desk.give_back.assert_called_once_with(77)
        self.assertTrue(button.isVisible())

    def test_leaving_the_game_is_not_held_against_the_button(self):
        desk, button = self.desk('full 94')
        self.core.event('quest', (300, 100, 1400, 900))
        self.pump(.1)
        desk.leaving.return_value = desk.minimized.return_value = True      # Alt and Tab.
        self.pump(.3)
        self.assertFalse(self.core.prefs.get('button_shy'))

    def test_a_mouse_button_as_a_shortcut(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        key = self.window.settings.keys[8]
        QTest.mouseClick(key, Qt.MouseButton.ForwardButton)
        self.assertNotEqual(self.core.prefs['shortcuts'][8], 'Mouse 5')     # Only while it asks for one.
        QTest.mouseClick(key, Qt.MouseButton.LeftButton)
        QTest.mouseClick(key, Qt.MouseButton.ForwardButton)
        self.assertEqual(self.core.prefs['shortcuts'][8], 'Mouse 5')
        self.assertEqual(key.text(), 'Mouse 5')
        with patch.object(self.core, 'press') as press:
            self.window.key(8)
        press.assert_called_once_with()

    def test_the_button_does_not_fight_the_game_for_ever(self):
        desk, button = self.desk()
        self.core.event('quest', (300, 100, 1400, 900))
        self.pump(.1)
        desk.at.side_effect = lambda x, y: 77
        before = desk.float_above.call_count
        for _ in range(9):
            button.stay()
        self.assertLessEqual(desk.float_above.call_count-before, 3)
        self.assertFalse(button.guard.isActive())
        self.assertIn('stays there', button.describe())

    def test_what_comes_off_the_screen_is_never_interpreted(self):
        """Other players choose some of the names. A picture in one could make Windows call on a foreign computer."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel, QTextEdit
        name, text = '<img src="file:////stranger/share/x.png"><b>Mallory</b>', '<h1>Huge</h1> <a href="file:///x">Click here.</a>'
        self.core.dialogue(text, name, True, time.monotonic())
        self.pump(.3)
        self.window.go(1)
        self.window.cast.open(name)
        self.window.toast(name)
        self.pump(.1)
        labels = self.window.findChildren(QLabel)
        self.assertTrue(any(name[:20] in item.text() for item in labels))
        for item in labels:
            self.assertTrue(item.textFormat() == Qt.TextFormat.PlainText or not Qt.mightBeRichText(item.text())
                            if hasattr(Qt, 'mightBeRichText') else item.textFormat() == Qt.TextFormat.PlainText or '<' not in item.text())
            self.assertNotIn('<img', item.toolTip())
        self.assertIn(text, [item.toPlainText() for item in self.window.findChildren(QTextEdit)])

    def test_thousands_of_characters(self):
        import ensemble
        people = {}
        for n in range(3000):
            ensemble.remember(f'Somebody {n}', people)
        self.core.prefs.update(people)
        self.window.go(1)
        began = time.monotonic()
        for _ in range(5):
            self.window.hear('history', None)
            self.qt.processEvents()
        self.assertLess(time.monotonic()-began, 2.5)        # It took minutes once.
        cast = self.window.cast
        self.assertEqual(cast.list.count(), 3001)
        cast.open('Somebody 2999')
        self.pump(.1)
        self.assertTrue(cast.list.viewport().rect().intersects(cast.list.visualItemRect(cast.list.currentItem())))
        place = cast.list.verticalScrollBar().value()
        cast.fill()
        self.assertEqual(cast.list.verticalScrollBar().value(), place)

    def test_missing_sound_is_explained(self):
        home, settings = self.window.home, self.window.settings
        self.core.event('audio_error', 'Windows audio error 2')
        self.pump(.1)
        self.assertEqual(home.title.text(), 'No sound')
        self.assertTrue(home.outputs.isVisible())
        self.assertIn('error 2', home.step.text())
        self.window.go(2)
        self.assertIn('error 2', settings.sound_text.text())
        self.core.test_sound()
        self.pump(3, lambda: self.core.testing == 'passed')
        self.pump(.1)
        self.assertIn('took the sound', settings.sound_text.text())
        self.window.go(0)
        self.assertFalse(home.outputs.isVisible())
        settings.copy_report()
        self.assertIn('version: ', self.qt.clipboard().text())
        self.assertEqual(settings.copy.text(), 'Copied')
        self.pump(3, lambda: settings.copy.text() == 'Copy report')
        self.assertEqual(settings.copy.text(), 'Copy report')
        with patch('ui.settings.open_by_windows') as opened:
            settings.details.click()
        folder = self.core.root/'reports'
        self.assertEqual(pathlib.Path(opened.call_args.args[0]), folder)
        with zipfile.ZipFile(*folder.iterdir()) as pack:
            self.assertIn('button on the quest: ', pack.read('report.txt').decode())
        self.assertEqual(settings.details.text(), 'Saved')
        self.pump(3, lambda: settings.details.text() == 'Save details')
        self.assertEqual(settings.details.text(), 'Save details')
        with patch.object(self.core, 'save_report', side_effect=OSError('disk full')):
            settings.details.click()
        self.assertIn('disk full', self.window.note.text())
        self.assertEqual(settings.details.text(), 'Save details')
        from PySide6.QtWidgets import QLabel
        self.assertIn(f'Version {self.window.version}', [item.text() for item in self.window.findChildren(QLabel)])

    def test_a_voice_change_is_kept_and_heard(self):
        self.core.assign('Broin')
        self.pump()
        self.window.open_character('Broin')
        cast = self.window.cast
        cast.choose(24)
        self.pump(2, lambda: self.made)
        self.assertEqual(self.core.character('Broin')['sid'], 24)
        self.assertEqual(self.made[-1][1], 24)
        self.assertTrue(cast.reset.isVisibleTo(self.window))
        seen = {24}
        for _ in range(5):
            cast.another()
            sid = self.core.character('Broin')['sid']
            self.assertNotIn(sid, seen)
            seen.add(sid)
        cast.release()
        self.assertFalse(self.core.character('Broin')['manual'])

    def test_characters_can_be_found_added_and_forgotten(self):
        cast = self.window.cast
        for name in ('Broin', 'Lobelia'):
            self.core.assign(name)
        self.pump()
        self.assertEqual(cast.list.count(), 3)
        cast.search.setText('lob')
        self.assertEqual(cast.list.count(), 1)
        cast.search.setText('Gloin of Erebor')
        self.assertTrue(cast.new.isVisibleTo(cast))
        cast.add()
        self.pump()
        self.assertEqual(cast.title.full, 'Gloin of Erebor')
        cast.forget()
        self.pump()
        self.assertEqual(cast.list.count(), 3)
        self.assertEqual(cast.title.full, 'Narrator')

    def test_setup_progress_and_trouble(self):
        home = self.window.home
        self.core.voices_ready = False
        self.core.progress('Downloading voices', .5)
        self.pump()
        self.assertTrue(home.setup.isVisibleTo(self.window))
        self.assertEqual(home.bar.value(), 500)
        self.assertFalse(home.sample.isEnabled())
        self.core.step, self.core.problem = None, 'No connection.'
        self.window.refresh()
        self.assertTrue(home.again.isVisibleTo(self.window))
        self.core.problem, self.core.voices_ready = '', True
        self.window.refresh()
        self.assertFalse(home.setup.isVisibleTo(self.window))

    def test_old_voices_can_be_deleted_or_kept(self):
        home, old = self.window.home, self.core.root/'studio-model'
        shown = lambda: home.offer.isVisibleTo(self.window)
        self.assertFalse(shown())
        self.core.leftovers = 8_300_000_000
        self.window.refresh()
        self.assertTrue(shown())
        self.assertIn('8.3 GB', home.old.text())
        home.decline()
        self.pump()
        self.assertFalse(shown())
        self.assertTrue(self.core.prefs['keep_old'])
        self.core.set('keep_old', False)
        self.pump()
        self.assertTrue(shown())
        old.mkdir()
        (old/'model.bin').write_bytes(b'x'*1000)
        from PySide6.QtWidgets import QPushButton
        next(b for b in home.offer.findChildren(QPushButton) if b.text() == 'Delete old voices').click()
        self.pump(3, lambda: not self.core.leftovers)
        self.pump(.05)
        self.assertFalse(old.exists())
        self.assertFalse(shown())

    def test_shortcuts(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        import controls
        key = self.window.settings.keys[0]
        key.setChecked(True)
        QTest.keyClick(key, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
        self.assertEqual(self.core.prefs['shortcuts'][0], 'Ctrl+Alt+G')
        other = self.window.settings.keys[1]
        other.setChecked(True)
        QTest.keyClick(other, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
        self.assertEqual(self.core.prefs['shortcuts'][1], controls.DEFAULT[1])
        for index in range(len(controls.ACTIONS)):
            self.window.key(index)

    def test_closing_hides_to_the_tray_when_there_is_one(self):
        from PySide6.QtWidgets import QSystemTrayIcon
        with patch.object(QSystemTrayIcon, 'isSystemTrayAvailable', return_value=True):
            self.window.close()
            self.assertFalse(self.window.isVisible())
            self.assertTrue(self.window.beat.isActive())
            self.window.reveal()
            self.assertTrue(self.window.isVisible())
            self.core.set('tray', False)
            self.window.close()
            self.assertFalse(self.window.beat.isActive())

    def test_marking_an_area(self):
        from PIL import Image
        import screen
        from ui.picker import Picker
        picker = Picker(self.window)
        game = (1, 0, 0, 1920, 1080)
        with patch.object(screen, 'game', return_value=game), \
                patch.object(screen, 'frame', return_value=Image.new('RGBA', (1920, 1080))):
            picker.begin()
            self.pump(1.5, picker.isVisible)
        self.assertTrue(picker.isVisible())
        picker.finish((10, 10), (12, 12), (960, 540))
        self.assertNotIn('region', self.core.prefs)
        picker.finish((96, 54), (480, 270), (960, 540))
        self.assertEqual(self.core.prefs['region'], [.1, .1, .5, .5])
        self.assertEqual(self.core.watcher.region, [.1, .1, .5, .5])

    def test_settings_reach_the_core(self):
        page = self.window.settings
        page.pace(110)
        page.word.setText('Eärendil')
        page.sound.setText('Eh-aren-dil')
        page.add_word()
        self.assertEqual(self.core.prefs['speed'], 1.1)
        self.assertEqual(self.core.narrator.rules, {'Eärendil': 'Eh-aren-dil'})
        page.drop_word('Eärendil')
        self.assertEqual(self.core.narrator.rules, {})
        self.window.bar.volume.setValue(40)
        self.assertEqual(self.core.player.volume, 40)


if __name__ == '__main__':
    unittest.main()
