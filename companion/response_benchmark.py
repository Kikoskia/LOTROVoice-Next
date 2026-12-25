"""Developer probe. Run with the companion Python and two absolute arguments.

Pass the test version's companion folder and an existing Studio Live data folder.
Only original test lines and synthetic game panels are processed. No desktop capture.
Each row reports milliseconds from panel appearance, first capture and submission
to the first successful Windows buffer write. The app gain is zero for the test.
"""

import sys, time, tempfile, tkinter as tk, shutil, statistics, json, hashlib, os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Expected companion directory and Studio data directory")
    sys.path.insert(0, sys.argv[1])
    base = Path(sys.argv[2])
    os.environ["LOCALAPPDATA"] = str(base.parent)
    import app, screen

    print("trial", Path(sys.argv[1]).name, flush=True)
    clock = time.perf_counter
    root = tk.Tk()
    root.withdraw()
    tmp = tempfile.TemporaryDirectory()
    stage = Path(tmp.name)
    app.PREFS = stage / "settings.json"
    app.PREFS.write_text(
        json.dumps(
            {"volume": 0, "engine": "Live", "routing": "All dialogue", "lore": True}
        )
    )
    shutil.copy2(base / "reference.db", stage / "reference.db")
    Learning = app.learning.Learning
    app.learning.Learning = lambda host, _: Learning(host, stage)
    app.App.listen = lambda _: None
    screen.game = lambda: (1, 0, 0, 1600, 1000)
    screen.npc = lambda: ""
    ui = app.App(root)
    ui.engine.cache = stage / "audio"
    ui.engine.cache.mkdir()
    ui.volume = 0
    assert ui.backend.get() == "Live"
    root.after_cancel(ui.scan_id)
    ui.learning.start(True, True)
    font = ImageFont.truetype("arial.ttf", 21)
    blank = Image.new("RGBA", (1600, 1000), "#161e27")
    images = []
    for line in [
        "We should take the long road home.",
        "We shall meet again by the river.",
        "The last watch has left the tower.",
        "Keep your lantern by the window.",
    ]:
        im = blank.copy()
        d = ImageDraw.Draw(im)
        for x, y, t in [
            (270, 120, "Quest Level: 12"),
            (270, 155, "NPC: Mirabel"),
            (270, 193, line),
            (730, 185, "Next Objective"),
            (730, 234, "Find the old watchtower"),
            (730, 320, "Rewards"),
            (540, 700, "Accept"),
            (730, 700, "Decline"),
        ]:
            d.text((x, y), t, font=font, fill="white")
        images.append(im)

    def pump(until, timeout=6):
        stop = clock() + timeout
        while not until():
            root.update()
            time.sleep(0.002)
            if clock() > stop:
                raise RuntimeError(
                    (
                        ui.note.get(),
                        ui.learning.status.get(),
                        ui.learning.monitor.report(),
                    )
                )

    start = clock()
    ui.prime()
    pump(lambda: ui.studio.last_stats.get("ready"), 240)
    print("warmup", round(clock() - start, 2), flush=True)

    def trial(index, delay, uncached):
        captures = []
        played = []
        submit = []
        orig = ui.say

        def say(*args, **kw):
            submit.append(clock())
            cb = kw["on_play"]

            def first():
                played.append(clock())
                cb()

            kw["on_play"] = first
            return orig(*args, **kw)

        ui.say = say
        ui.learning.invalidate()
        t = clock() + delay / 1000

        def frame(g):
            if clock() < t:
                return blank.copy()
            captures.append(clock())
            return images[index].copy()

        screen.frame = frame
        ui.scan()
        pump(lambda: played, 35)
        root.after_cancel(ui.scan_id)
        if uncached:
            pump(lambda: len(list(ui.engine.cache.glob("*.wav"))) >= index + 1, 40)
        ui.stop()
        pump(lambda: not ui.busy)
        ui.say = orig
        assert len(submit) == 1 and len(played) == 1
        return [round(1000 * (played[0] - x)) for x in (t, captures[0], submit[0])]

    try:
        print("fresh", [trial(i, 0, True) for i in range(4)], flush=True)
        print(
            "pcm",
            sorted(
                hashlib.sha256(p.read_bytes()).hexdigest()
                for p in ui.engine.cache.glob("*.wav")
            ),
            flush=True,
        )
        results = [
            trial(i % 4, d, False)
            for i, d in enumerate(
                [270, 120, 410, 60, 330, 210, 15, 460, 175, 375, 290, 95]
            )
        ]
        print(
            "cached",
            results,
            "medians",
            list(map(statistics.median, zip(*results))),
            flush=True,
        )
    finally:
        ui.close()
        tmp.cleanup()


if __name__ == "__main__":
    main()
