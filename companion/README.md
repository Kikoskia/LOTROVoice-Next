# LOTRO Voice Next 0.8.0 preview

Reads English quest dialogue aloud while you play *The Lord of the Rings Online*. Every character gets a voice of their own and keeps it. Everything runs on your computer. There is no account, subscription or cloud speech service.

## Start

1. On 64-bit Windows 10 or 11, run **LOTROVoice-Next-Setup.exe**, or extract the ZIP to a folder you own and open **Start LOTRO Voice.cmd**.
2. Wait for the first start to finish. It downloads a private Python, the libraries, the voices (about 350 MB) and an optional quest library (about 75 MB) by itself.
3. Play with the English client in windowed or borderless mode and open a quest.

That is all. The app starts listening when it opens, waits for the game and reads each quest once. Later starts take a few seconds and work offline. Both downloads are unsigned, so check the published SHA-256 hashes.

Coming from an earlier preview? Close it first. Your cast, settings and voices are kept.

## The window

- **Now** shows what the app is doing, the line being spoken and the lines before it. Switch **Listen** off to keep it quiet.
- **Characters** lists everyone you have met. Pick a different voice, press **Try another**, or make a voice deeper or lighter. Changes are heard and saved at once. You can also add a name before meeting them. **Narrator** is the voice for text without a speaker.
- **Settings** has the output device, pace, expression, pronunciation, shortcuts and a few helpers for unusual interfaces. The defaults are meant to be fine.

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

If a name is pronounced wrong, add it under **Settings → Pronunciation**, such as `Aelwyn` as `Ayl win`.

## How quests are found

While LOTRO is in front, the app looks at the visible game window in memory. It looks for the quest frame, or for text beside quest buttons, and uses the text reader that is built into Windows. A quest is read after two looks agree. Chat in its default corner is masked and windows with private text are skipped. Nothing is captured while another program is in front.

The quest library comes from [LOTRO Companion](https://github.com/LotroCompanion/lotro-data/tree/b843503d2f66153d7a20493a2e45c0e8b94f8556/lore) and is checked against fixed SHA-256 hashes. It supplies speaker names and corrects reading mistakes.

It can still miss custom skins, partly covered windows and very short pages. Books, cinematics and speech bubbles are not supported. If your interface confuses it:

- Use the two correction shortcuts above. The app remembers the outline of the window, never its text.
- **Settings → Fixed reading area** lets you drag around the dialogue on a still picture of the game. Only that area is read from then on.
- **Settings → Speaker names from the game** installs a small add-on that reports who you have selected. Load it in LOTRO with `/plugins load VoiceNext`. It writes selected names, including those of players, to the local Script.log.

## Help

- **Cannot read the game.** Windows needs English (United States) with its text recognition feature, under language settings. Run the game and this app with the same user and the same privileges.
- **Wrong speaker.** Change or forget the character in Characters. Two people with identical names share a voice.
- **No sound.** Check the output device in Settings. The app keeps trying while a device is missing and carries on when it returns.
- **Expressive does not install.** Close the game and other programs that use the graphics card, update the driver and try again. Details are in `Studio-setup.log` in the data folder.
- **Anything else.** The data folder (Settings → Open data folder) has `companion.log` with errors of the program itself. It contains no dialogue.

## Privacy and removal

No dialogue, screenshot or name is sent anywhere. The app connects to the internet only for the downloads named above. Your data folder, `%LOCALAPPDATA%\LOTRO Voice Next`, holds the settings with the names of characters you met, spoken audio up to 512 MB, window outlines in `learning/`, and the downloads. The list of earlier lines exists only while the app is open.

To remove the app use Windows Installed apps or delete the extracted folder, then delete the data folder. If you installed the add-on, remove `VoiceNext` from the LOTRO plugins folder in Documents.

## Development

| File | Role |
|---|---|
| `app.py`, `ui/`, `hotkeys.py` | Window, tray, shortcuts |
| `core.py` | Startup, settings, characters. No interface code |
| `watcher.py` | Watches the game. Uses `screen.py`, `vision.py`, `quest_panel.py`, `quest_index.py` |
| `narration.py`, `performance.py`, `direction.py` | Turns text into directed sentences |
| `voice.py`, `studio.py`, `acting_worker.py` | The two voices |
| `player.py`, `live_audio.py` | One continuous audio output |

Run `python -m unittest discover -v` in this folder. With the dependencies installed this also drives the interface without a screen. `Start LOTRO Voice.cmd --check` sets up a clean runtime, starts the real app, shows it drawn quest windows, reads them with Windows and reports the time from the quest appearing to the first spoken word. It saves pictures of the interface in `shots`. `gallery.py`, `sampler.py` and `intelligibility.py` build and check the public voice samples. `studio_benchmark.py` and `live_benchmark.py` need an NVIDIA card.

Automated checks cannot judge a performance or your game. Reports about real play are the most useful contribution. Please use invented dialogue in them, and leave out private chat, logs and quest recordings.

This folder is independent code under the [MIT license](LICENSE). Credit to moveit124, ils94 and the LOTRO plugin community for pioneering this workflow. No game assets or dialogue are included. Third-party parts keep their own terms: [uv](https://github.com/astral-sh/uv), [Python](https://www.python.org/), [Qt for Python](https://doc.qt.io/qtforpython-6/) (LGPL), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS), [faster-qwen3-tts](https://github.com/andimarafioti/faster-qwen3-tts), [PyTorch](https://pytorch.org/), [PyWinRT](https://github.com/pywinrt/pywinrt), [NumPy](https://numpy.org/) and [Pillow](https://python-pillow.org/). The quest library keeps its original rights. Unofficial community project, unaffiliated with the game publisher and rights holders.
