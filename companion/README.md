# LOTRO Voice Next 0.9.2 preview

Reads English quest dialogue aloud while you play *The Lord of the Rings Online*. Every character gets a voice of their own and keeps it. Everything runs on your computer. There is no account, subscription or cloud speech service.

## Start

1. On 64-bit Windows 10 or 11, run **LOTROVoice-Next-Setup.exe**. Or extract **LOTROVoice-Next-Windows.zip** to a folder you own and open **Start LOTRO Voice.cmd**. In the source code that file is in the **companion** folder.
2. Wait for the first start to finish. It downloads a private Python, the libraries, the voices (about 350 MB) and an optional quest library (about 75 MB) by itself.
   At each start Windows asks whether the app may make changes, because it opens as administrator. If you answer no, it opens normally and works as well. **Start as administrator** in Settings turns the question off.
3. Play with the English client in windowed or borderless mode and open a quest.

That is all. The app starts listening when it opens, waits for the game and reads each quest once. Later starts take a second or two and work offline. The app is unsigned. Releases publish SHA-256 hashes to compare.

Coming from an earlier preview? Close it first. Your cast, settings and voices are kept.

## The window

- **Now** shows what the app is doing, the line being spoken and the lines before it. Switch **Listen** off to keep it quiet.
- **Characters** lists everyone you have met. Pick a different voice, press **Try another**, or make a voice deeper or lighter. Changes are heard and saved at once. You can also add a name before meeting them. **Narrator** is the voice for text without a speaker.
- **Settings** has the output device with a sound test, pace, expression, pronunciation, shortcuts and a few helpers for unusual interfaces. The defaults are meant to be fine.

On the quest window in the game sits a small gold button. Press it to hear the quest again, or to stop. It belongs to this app, sends nothing to the game and can be switched off in Settings.

People in the game often say something aloud when you click on them. If that gets in the way, set **Wait before reading** to a few seconds, or switch on **Read only when I ask** and use the button. The voice is prepared meanwhile. Close a quest and open it again to hear it once more.

No button to be seen? **Settings → Copy report** says what became of it. LOTRO should run windowed or in full screen (windowed), because exclusive full screen hides every other window. The shortcut **Ctrl+Alt+Shift+R** reads the open quest in any case.

The bar at the bottom replays, pauses and stops speech and sets the volume. Closing the window keeps the app in the tray. Right-click the icon there to quit.

| Shortcut | Action |
|---|---|
| Ctrl+Shift+F3 | This is dialogue: read a quest window that was missed, and remember it |
| Ctrl+Shift+F4 | Ignore this window: a correction for something that was read by mistake |
| Ctrl+Shift+F5 | Listening on or off |
| Ctrl+Shift+F6 | Replay the last line |
| Ctrl+Alt+Shift+D | Pause or resume speech |
| Ctrl+Alt+Shift+R | Read the screen now |
| Ctrl+Shift+F9 | Show this window |
| Ctrl+Shift+F10 | Stop speaking |

Change or disable any of them in Settings. They work while the app is running and never touch your game bindings.

## Voices

**Standard** works on any computer. It uses [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) with 28 English voices and 25 blends chosen from them. Blends you picked in an earlier preview keep working. New characters are matched by what is known about them: the quest library says whether most speakers are men or women, and names and titles hint at a people or a temperament. Each character also gets a small, lasting shift in depth, so two people who share a voice still differ.

The delivery follows the text. Wording and punctuation decide the mood of each sentence, and the mood changes its loudness, depth, tempo and the rest after it. **Expression** in Settings controls how strongly. It can misread a line, because it does not understand the story.

**Expressive** is an optional voice for NVIDIA cards with at least 8 GB of memory. It runs [Qwen3-TTS 1.7B CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice), which receives directions along with each line. The app offers it when your card is suitable. It is a download of about 8 GB and needs 25 GB of free disk space while installing. It loads in the background when the app opens, and the standard voice speaks until it is ready or whenever it is too slow. Switch it off in Settings to keep that graphics memory for the game.

The depth of a character applies to both voices. In Characters, **Listen** always plays the voice you will hear in the game.

If a name is pronounced wrong, add it under **Settings → Pronunciation**, such as `Aelwyn` as `Ayl win`.

## How fast it is

Three things take time: finding and reading the window, speaking, and the sound device.

- **Reading** takes about a tenth of a second, from the window appearing to knowing its text.
- **Speaking** is the slow part, because the voice model has to make the first sentence. On the slow machine that runs the automated checks a short line starts after about two seconds and a long opening sentence after three to five. Faster processors need less.
- So the app works ahead, in quiet moments. Once it knows a quest, it prepares the lines that follow, and those of the quest after it. From the last quests you read it also knows your level and area, and prepares the first words of the quests around you: a few hundred, 30 to 120 MB. How far it has come is shown under **Settings → Prepare quests near you**, where you can switch it off. A prepared line starts one to two tenths of a second after its window appears, even in a quest that you have never opened. Everything spoken is also kept on disk, so a second character hears it at once. On computers with four or more processor threads and 6 GB of free memory, a small second copy of the voice model does this work, so that it does not hold up a line you open. Together they use about 1.3 GB while you play.

With the standard voice this goes on while you play, on a fraction of the processor, and can take an hour for a new area. The expressive voice needs the graphics card, so quests around you are prepared only while the game is not in front, such as before you start it.

Your character's name appears in many lines. The app picks it up from the quests you read, so that those lines can be prepared as well. It is forgotten when the app closes.

## How quests are found

While LOTRO is in front, the app looks at the visible game window in memory, many times a second. Most looks cover only a sliver of the screen where quest windows open, so they cost next to nothing. When a quest window appears, its text goes to the text reader that is built into Windows, and a second picture makes sure that the text had settled. Windows without the usual frame are found by the words beside their quest buttons. Chat in its default corner is masked there, and windows with private text are skipped. If another window lies over a quest that the library knows, only the quest's own words are read, or nothing at all. Press **Read the screen now** when the app holds back a quest that you want to hear. Nothing is captured while another program is in front.

The quest library comes from [LOTRO Companion](https://github.com/LotroCompanion/lotro-data/tree/b843503d2f66153d7a20493a2e45c0e8b94f8556/lore) and is checked against fixed SHA-256 hashes. It supplies speaker names, corrects reading mistakes and knows which lines come next in a quest.

It can still miss custom skins, partly covered windows and very short pages. Books, cinematics and speech bubbles are not supported. If your interface confuses it:

- Use the two correction shortcuts above. The app remembers the outline of the window, never its text.
- **Settings → Fixed reading area** lets you drag around the dialogue on a still picture of the game. Only that area is read from then on.
- **Settings → Speaker names from the game** installs a small add-on that reports who you have selected. Load it in LOTRO with `/plugins load VoiceNext`. It writes selected names, including those of players, to the local Script.log.

## Help

- **Cannot read the game.** Windows needs English (United States) with its text recognition feature, under language settings. Run the game and this app with the same user and the same privileges.
- **Wrong speaker.** Change or forget the character in Characters. Two people with identical names share a voice.
- **No sound.** The first page says so when Windows does not take the sound. **Settings → Test sound** plays two notes and tells whether they went through. The app follows when you plug in headphones, and uses another output when the Windows default does not work.
- **Which version is this?** It stands at the bottom left of the window. To update, run the new installer. It keeps everything and tells you when the old version is still open.
- **"uv trampoline failed to spawn Python child process".** The installers of 0.9.0 and 0.9.1 could show this when they opened the app. The app was installed all the same and opens from its shortcut.
- **Windows denies access to the voices.** That happens when a copy of the app was once started as administrator. Press **Repair access** and confirm once. It can also come from a security program, which then has to allow this app.
- **Waiting for the game.** Quests are read only while LOTRO is the window in front. When the game runs behind other windows, the app says that LOTRO is running.
- **The picture of the game is black.** Set LOTRO to windowed or full screen (windowed). Exclusive full screen hides the game from other programs.
- **Expressive pauses between phrases.** The game leaves the graphics card too little time. Limit the frame rate in the game, lower its settings or switch Expressive off. As administrator the voice goes before the game.
- **Expressive does not install.** Close the game and other programs that use the graphics card, update the driver and try again. Details are in `Studio-setup.log` in the data folder.
- **A quest stays silent or stops early.** Press **Settings → Save details** right after it happened. This makes a zip file in `reports` in the data folder, with pictures of the game and the text of the last few quests. Look through it and send it along with your question.
- **Anything else.** The data folder (Settings → Open data folder) has `companion.log` and `crash.log` with errors of the program itself. They contain no dialogue. **Settings → Copy report** collects what the app can see of the game and your sound devices, to send along with a question.

## Privacy and removal

No dialogue, screenshot or name is sent anywhere. The app connects to the internet only for the downloads named above. Your data folder, `%LOCALAPPDATA%\LOTRO Voice Next`, holds the settings with the names of characters you met and the numbers of the last eight quests, the voices chosen for people nearby, spoken audio up to 1 GB, window outlines in `learning/`, the files you made with **Save details** in `reports/`, and the downloads. The list of earlier lines and the last eight readings exist only while the app is open.

To remove the app use Windows Installed apps or delete the extracted folder, then delete the data folder. If you installed the add-on, remove `VoiceNext` from the LOTRO plugins folder in Documents.

## Development

| File | Role |
|---|---|
| `app.py`, `ui/`, `hotkeys.py` | Window, tray, shortcuts |
| `core.py` | Startup, settings, characters. No interface code |
| `watcher.py` | Watches the game. Uses `screen.py`, `vision.py`, `quest_panel.py`, `quest_index.py` |
| `narration.py`, `performance.py`, `direction.py` | Turns text into directed sentences |
| `voice.py`, `studio.py`, `acting_worker.py`, `depth.py` | The two voices, and how deep they sound |
| `stock.py` | Prepares the quests around the player |
| `access.py` | Windows permissions, and starting as administrator |
| `priority.py` | Asks Windows not to slow the voices down during a game |
| `player.py`, `live_audio.py` | One continuous audio output |
| `stage.py`, `fake_game.py`, `smoke.py` | The stand-in game and the full check |

Run `python -m unittest discover -v` in this folder. With the dependencies installed this also drives the interface without a screen. `Start LOTRO Voice.cmd --check` sets up a clean runtime, starts the real app next to a stand-in for the game with a moving world and drawn quest windows, and reports the time from a window appearing to the first spoken word. It saves pictures of the interface in `shots`. `python smoke.py soak 120` plays hectically for two minutes and watches for missed quests and anything that wears out. `gallery.py`, `sampler.py` and `intelligibility.py` build and check the public voice samples. `studio_benchmark.py` and `live_benchmark.py` need an NVIDIA card.

The workflow in GitHub's Actions tab starts by hand and builds the package and the installer. With a version number it publishes them, and with **check** it runs everything on Windows first.

Automated checks cannot judge a performance or your game. Reports about real play are the most useful contribution. Please use invented dialogue in them, and leave out private chat, logs and quest recordings.

This folder is independent code under [0BSD](LICENSE), so you can do anything you like with it, no credit needed. Credit to moveit124, ils94 and the LOTRO plugin community for pioneering this workflow. No game assets or dialogue are included. Third-party parts keep their own terms: [uv](https://github.com/astral-sh/uv), [Python](https://www.python.org/), [Qt for Python](https://doc.qt.io/qtforpython-6/) (LGPL), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS), [faster-qwen3-tts](https://github.com/andimarafioti/faster-qwen3-tts), [PyTorch](https://pytorch.org/), [PyWinRT](https://github.com/pywinrt/pywinrt), [NumPy](https://numpy.org/) and [Pillow](https://python-pillow.org/). The quest library keeps its original rights. Unofficial community project, unaffiliated with the game publisher and rights holders.
