import json
from pathlib import Path
import sys
import tempfile
from unittest import TestCase, skipUnless
from unittest.mock import patch
import wave

from dialogue import clean, pronounce
from runtime_state import backup_settings, read_settings
from test_learning import panel, box
from vision import Heard, detect
from voice import read_pcm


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
        heard = Heard()
        heard.fresh(first.text, "", 0)
        # Only what was added is new.
        longer = first.text + " Go!"
        self.assertIsNone(heard.find(longer, 1))
        self.assertEqual(heard.fresh(longer, "", 1), "Go!")
        self.assertTrue(heard.find(longer.rstrip("!"), 2))
        changed = longer.replace("need", "need not")
        self.assertIsNone(heard.find(changed, 3))

    def test_misread_words_are_put_right(self):
        import vision
        known = {"still", "trying", "gather", "ferryman", "the", "there", "something", "with"}
        knows = lambda word: word.strip(".,!?").casefold() in known
        place = lambda words, k=1: [(w, 60*i*k, 0, (60*i+50)*k, 20*k) for i, w in enumerate(words)]
        read = lambda first, second: [w[0] for w in vision.mend(place(first), place(second, 1.35), 1.35, knows)]
        # A name that no quest holds comes from the cleaner of two readings.
        self.assertEqual(read(["7awulf", "trying"], ["Vawulf", "trying"]), ["Vawulf", "trying"])
        self.assertEqual(read(["7wulf"], ["Vawulf,"]), ["Vawulf,"])
        self.assertEqual(read(["7awulf"], ["7awulf"]), ["Vawulf"])
        self.assertEqual(read(["stili", "sti1l", "s0mething"], ["stili", "sti1l", "s0mething"]), ["still", "still", "something"])
        # What is right, or cannot be known, stays as it is.
        for word in ("2nd", "12", "1420s", "Mirabel", "Ghash-hai", "ferryman"):
            self.assertEqual(read([word], ["Something"]), [word])

    def test_the_library_puts_words_right(self):
        from quest_index import repaired
        line = "Have you seen Vawulf, ${PLAYER}? He went to the Ghâsh-hai camp, and he has not come back. I fear the worst."
        seen = "Have you seen 7awulf, Felipa? He went to Ghash-ha1 carnp, and he has not corne back."
        self.assertEqual(repaired(seen, line), "Have you seen Vawulf, Felipa? He went to the Ghâsh-hai camp, and he has not come back.")
        self.assertEqual(repaired("went to the Ghash-ha: camp, and he has n0t come", line), "went to the Ghâsh-hai camp, and he has not come")

    def test_the_same_page_in_another_size(self):
        """Less of it is in view, and the reader drops and misreads other words of it."""
        page = ("The ferryman has not been seen since the great storm, and his boat lies empty among the reeds. Would you ask "
                "old Mother Tansy at the mill whether she has heard from him? I would go myself, but the ford is flooded.")
        words = page.split()
        heard = Heard()
        heard.fresh(page, "", 0)
        for seen in (page, " ".join(words[:25]), " ".join(words[:12]+words[13:25]), " ".join([*words[:9], "starm,", *words[10:20]])):
            self.assertTrue(heard.find(seen, 1), seen)
        # What is added at the end is new, and so is a page that only begins alike.
        for seen in (page+" Will you help me then?", " ".join(words[:12])+" but his cousin came back from the hills this morning."):
            self.assertIsNone(heard.find(seen, 1), seen)

    def test_settings_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(
                '{"narrator":-1,"assignments":{"one":2,"two":999},"cast":"new","keep_old":1,"volume":[]}'
            )
            fixed, bad = read_settings(path)
            self.assertTrue(bad)
            self.assertEqual(fixed, dict(assignments={"one": 2}))
            backup_settings(path)
            self.assertEqual(
                next(path.parent.glob("settings-recovery-*")).read_bytes(),
                path.read_bytes(),
            )
            path.write_bytes(b"{")
            self.assertEqual(read_settings(path), ({}, True))
            good = dict(cast=3, keep_old=True, cast_notes={"a": {"name": "A", "pitch": -1}})
            path.write_text(json.dumps(good))
            self.assertEqual(read_settings(path), (good, False))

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
                good = (ch, width, hz) == (1, 2, 24000)
                self.assertEqual(read_pcm(path), bytes(4096) if good else None)
            path.write_bytes(path.read_bytes()[:-2])
            self.assertIsNone(read_pcm(path))
            self.assertIsNone(read_pcm(Path(tmp) / "gone.wav"))


@skipUnless(sys.platform == "win32", "Windows client geometry")
class WindowTests(TestCase):
    def test_camera_reuses_its_sheet(self):
        import screen

        camera = screen.Camera()
        big = camera.grab(0, 0, 320, 200)
        self.assertEqual(big.shape, (200, 320, 4))
        sheet = camera.sheet
        self.assertEqual(camera.grab(10, 10, 100, 80).shape, (80, 100, 4))
        self.assertEqual(camera.sheet, sheet)
        camera.grab(-50, -50, 400, 300)  # Past the edge of the desktop.
        self.assertNotEqual(camera.sheet, sheet)
        camera.close()

    def test_minimized_and_null(self):
        import screen

        with patch.object(screen, "user") as user:
            for hwnd in [0, 12]:
                user.GetForegroundWindow.return_value = hwnd
                user.IsIconic.return_value = True
                self.assertIsNone(screen.game())
            user.GetWindowThreadProcessId.assert_not_called()
