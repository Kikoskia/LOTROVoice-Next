import json
from dataclasses import replace
from pathlib import Path
import sys
import tempfile
from threading import Event
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
import wave

from dialogue import clean, pronounce, Pipeline
from runtime_state import Scans, backup_settings, read_settings
from test_learning import panel, box
from vision import Stable, detect
from voice import cached_pcm
import live_audio


class ResponseTests(TestCase):
    def test_names_and_marks(self):
        rules = {"O'Brien": "O Brian", "O'Brien Hill": "Long Hill", "Érin": "Ehrin"}
        self.assertEqual(
            pronounce("O’Brien Hill, O’Brien and E\u0301rin’s camp.", rules),
            "Long Hill, O Brian and Ehrin’s camp.",
        )

    def test_manual_completion_controls(self):
        for label in (
            "Next Objective",
            "Select a Reward",
            "Complete Quest",
            "Finish Now",
            "Continue Quest",
        ):
            self.assertEqual(
                clean("We are free!\n" + label + "\n100 gold"), "We are free!"
            )
        self.assertEqual(
            clean("Complete the task. Do not leave!"),
            "Complete the task. Do not leave!",
        )

    def test_title_before_column_heading(self):
        body = panel()[2:]
        title = box("The Road to the Village", 215, 135)
        result = detect([title] + body, (1600, 900))
        self.assertEqual(
            result.text, "We should take the long road home. Keep the lantern lit!"
        )
        self.assertTrue(
            detect([box("We must go!", 215, 135)] + body, (1600, 900)).text.startswith(
                "We must go!"
            )
        )

    def test_growing_and_changed_dialogue(self):
        first = detect(panel(), (1600, 900))
        first.text = "We need to reach the other side before the morning star fades."
        t = Stable()
        t.update(first)
        second = replace(first, text=first.text + " Go!")
        self.assertFalse(t.update(second)[0])
        self.assertTrue(t.update(second)[0])
        t.accepted(second, 5)
        changed = replace(second, text=second.text.replace("need", "need not"))
        self.assertFalse(t.update(changed, now=6)[0])
        self.assertEqual(t.update(changed, now=7), (True, True))
        self.assertFalse(
            t.update(replace(second, text=second.text.rstrip("!")), now=8)[1]
        )

    def test_scan_ownership(self):
        s = Scans()
        old = s.start()
        self.assertIsNone(s.start())
        s.deadline = 0
        self.assertTrue(s.expire())
        new = s.start()
        self.assertFalse(s.release(old))
        self.assertIs(s.owner, new)
        self.assertTrue(s.release(new))
        self.assertFalse(s.release(new))

    def test_no_unbounded_stalled_workers(self):
        s = Scans()
        for _ in range(2):
            self.assertIsNotNone(s.start())
            s.deadline = 0
            self.assertTrue(s.expire())
        self.assertIsNone(s.start())

    def test_settings_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(
                '{"narrator":-1,"assignments":{"one":2,"two":999},"studio_cast":{"da":null},"volume":[]}'
            )
            fixed, bad = read_settings(path)
            self.assertTrue(bad)
            self.assertEqual(fixed, dict(assignments={"one": 2}, studio_cast={}))
            backup_settings(path)
            self.assertEqual(
                next(path.parent.glob("settings-recovery-*")).read_bytes(),
                path.read_bytes(),
            )
            path.write_bytes(b"{")
            self.assertEqual(read_settings(path), ({}, True))
            path.write_text(json.dumps(dict(studio_cast={"a": {"actor": "Ryan"}})))
            self.assertFalse(read_settings(path)[1])

    def test_cache_format_and_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "voice.wav"
            for ch, width, hz in [
                (2, 2, 24000),
                (1, 1, 24000),
                (1, 2, 16000),
                (1, 2, 24000),
            ]:
                with wave.open(str(path), "wb") as file:
                    file.setparams((ch, width, hz, 0, "NONE", ""))
                    file.writeframes(bytes(4096))
                with patch("voice.os.utime", side_effect=OSError):
                    self.assertEqual(
                        cached_pcm(path, 1001), (ch, width, hz) == (1, 2, 24000)
                    )
            path.write_bytes(path.read_bytes()[:-2])
            self.assertFalse(cached_pcm(path, 1001))

    def test_fast_clicks_and_full_queue(self):
        started, proceed, done = Event(), Event(), Event()
        order = []

        class Engine:
            def make(self, text, *_):
                started.set()
                proceed.wait(3)
                return text

        def play(path, *args):
            order.append(path)
            if len(order) == 6:
                done.set()

        p = Pipeline(Engine(), play, lambda _: None)
        self.assertTrue(p.submit("First", 1, 1.0))
        self.assertTrue(started.wait(2))
        for i in range(5):
            self.assertTrue(p.submit(str(i), 1, 1.0))
        self.assertFalse(p.submit("Overflow", 1, 1.0))
        proceed.set()
        self.assertTrue(done.wait(3))
        self.assertEqual(order, ["First", "0", "1", "2", "3", "4"])

    def test_idle_device_reuse(self):
        api = Mock()
        api.waveOutOpen.return_value = 0
        with patch.object(live_audio.c, "WinDLL", create=True, return_value=api):
            pool = live_audio.Output()
            for output in [1, 1, 2]:
                with pool.use(output):
                    pass
            pool.close()
        self.assertEqual(api.waveOutOpen.call_count, 2)
        self.assertEqual(api.waveOutClose.call_count, 2)


@skipUnless(sys.platform == "win32", "Windows client geometry")
class WindowTests(TestCase):
    def test_monitor_bounds(self):
        from screen import spans_displays

        self.assertFalse(spans_displays((0, 0, 1920, 1080), 1920, 1080))
        for bounds in [(-1, 0, 640, 480), (1800, 0, 2500, 480), (0, 900, 800, 1400)]:
            self.assertTrue(spans_displays(bounds, 1920, 1080))
        self.assertTrue(spans_displays((0, 0, 100, 100), 0, 0))

    def test_minimized_and_null(self):
        import screen

        with patch.object(screen, "user") as user:
            for hwnd in [0, 12]:
                user.GetForegroundWindow.return_value = hwnd
                user.IsIconic.return_value = True
                self.assertIsNone(screen.game())
            user.GetWindowThreadProcessId.assert_not_called()


def audio_checks():
    """Also exercised in the packaged Windows environment with numpy installed."""
    stop = Event()
    events = []

    def delayed(**kwargs):
        stop.set()
        return bytes(200)

    api = Mock()
    stream = Mock()
    stream.blocks.get.side_effect = delayed
    live_audio._write(
        api, None, stream, lambda: 100, stop.is_set, Event(), lambda: events.append(1)
    )
    api.waveOutWrite.assert_not_called()
    assert not events
    stream = live_audio.Stream()
    stream.put(bytes(800))
    stream.finish()
    api.waveOutPrepareHeader.return_value = api.waveOutWrite.return_value = 0
    with patch("live_audio.time.monotonic", side_effect=[0, 0, 0, 18]):
        try:
            live_audio._write(
                api, None, stream, lambda: 100, lambda: False, Event(), None
            )
        except TimeoutError:
            pass
        else:
            raise AssertionError("Broken audio driver failed to time out")
    assert api.waveOutReset.call_count == 2
