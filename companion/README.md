# LOTRO Voice Next 0.9.6 preview

Reads English quest dialogue aloud while you play *The Lord of the Rings Online*. Every character gets a voice and a temperament of their own and keeps them. Everything runs on your computer. There is no account, subscription or cloud speech service.

## Start

1. On 64-bit Windows 10 or 11, run **LOTROVoice-Next-Setup.exe**. Or extract **LOTROVoice-Next-Windows.zip** to a folder you own and open **Start LOTRO Voice.cmd**. In the source code that file is in the **companion** folder.
2. Wait for the first start to finish. It downloads a private Python, the libraries, the voices (72 MB) and an optional quest library (76 MB) by itself, about 300 MB in all.
   At each start Windows asks whether the app may make changes, because it opens as administrator. If you answer no, it opens normally and works as well. **Start as administrator** in Settings turns the question off.
3. Play with the English client in windowed or borderless mode and open a quest.

That is all. The app starts listening when it opens, waits for the game and reads each quest once. Later starts work offline. The app is unsigned. Releases publish SHA-256 hashes to compare.

You need a processor with AVX2. Nearly all computers made since about 2015 have it. The app tells you if yours does not. A graphics card is not used for the voices.

**Coming from an earlier version?** Quit it with a right-click on its icon near the clock, then run the installer. It goes over the old version and keeps your settings and cast. All voices are new, so everybody you have met sounds different from before. They keep their name, people and mood. Voices and depths that you had picked by hand, also for the narrator, have to be picked again. The first page offers to delete the old voices, which nothing uses any more. They stay until you click.

## The window

- **Now** shows what the app is doing, the line being spoken and the lines before it. Switch **Listen** off to keep it quiet.
- **Characters** lists everyone you have met. Pick a different voice, press **Try another**, or make a voice deeper or lighter. Changes are heard and saved at once. You can also add a name before meeting them. **Narrator** is the voice for text without a speaker.
- **Settings** has the output device with a sound test, pace, expression, pronunciation, shortcuts and a few helpers for unusual interfaces. The defaults are meant to be fine.

On the quest window in the game sits a small gold button. Press it to hear the quest again, or to stop. It belongs to this app, sends nothing to the game and can be switched off in Settings.

People in the game often say something aloud when you click on them. If that gets in the way, set **Wait before reading** to a few seconds, or switch on **Read only when I ask** and use the button. Close a quest and open it again to hear it once more.

Play in a window or in **Full Screen (Windowed)**, see the graphics options of LOTRO, to have the button. In plain Full Screen the game has the screen for itself, and Windows would minimize it if another window appeared. So the button stays away there. The shortcut **Ctrl+Alt+Shift+Q** does the same as the button in every mode: it reads the open quest, or stops. Under **Settings → Shortcuts** it can also be button 4 or 5 of your mouse. Choose one that LOTRO does not use, because the game gets the click as well.

No button to be seen in the other modes? **Settings → Copy report** says what became of it.

The bar at the bottom replays, pauses and stops speech and sets the volume. Closing the window keeps the app in the tray. Right-click the icon there to quit.

| Shortcut | Action |
|---|---|
| Ctrl+Shift+F3 | This is dialogue: read a quest window that was missed, and remember it |
| Ctrl+Shift+F4 | Ignore this window: a correction for something that was read by mistake |
| Ctrl+Shift+F5 | Listening on or off |
| Ctrl+Shift+F6 | Replay the last line |
| Ctrl+Alt+Shift+D | Pause or resume speech |
| Ctrl+Alt+Shift+Q | Read the open quest, or stop: the same as the gold button. Can be a mouse button |
| Ctrl+Alt+Shift+R | Read the screen now |
| Ctrl+Shift+F9 | Show this window |
| Ctrl+Shift+F10 | Stop speaking |

Change or disable any of them in Settings. They work while the app is running and never touch your game bindings.

## Voices

There are 51 voices for dwarves, elves, hobbits, humans, rangers, riders of Rohan, wizards, orcs, ents and children. Twelve are designed characters. The others are blends: two voices mixed into a third person. The voices were made by [Gradium](https://gradium.ai/phonon), see the [credits](#credits-and-licences).

- **Who gets which voice.** The app works out somebody's people from where they are met in the game and how their name sounds. So someone in the Shire gets a hobbit's voice and someone in Thorin's Gate a dwarf's. About 7 in 10 quest lines are matched that way, and everybody else gets one of the human voices. The quest library also says whether most speakers are men or women, and a title hints at a manner. If a guess is wrong, change the voice in Characters. Each character also gets a small, lasting shift in depth, so two people who share a voice still differ.
- **Temperament.** Everybody has a lasting one: how openly they show their feelings, how fast they speak and how long they rest. It follows from who they are. Hobbits are quick and cheerful, ents take their time, and two bakers are still not the same baker.
- **Feelings.** They come from the words and the punctuation. A feeling builds up, lingers and fades from one passage to the next. When the same person speaks again within three minutes, they go on from the mood they were in. **Expression** in Settings controls how much of it is heard. The app does not understand the story, so it can misread a line.
- **Takes.** While you listen, several takes of the next passage are made. The one that follows on best in pitch, loudness and pace is kept, and one that rests in the wrong places is passed over.
- **Rests** follow the punctuation: short at a comma, clear between sentences, longest between paragraphs.
- **Boards, letters and signs** are read by the narrator.
- **Names.** Hundreds of names of Middle-earth, such as Aughaire, Forochel and Celeborn, are spelled for the voice so that they come out closer to how they should sound. If a name is still wrong, add your own under **Settings → Pronunciation**, such as `Aelwyn` as `Ayl win`. Yours always wins. The text on screen stays as it is.

## How fast it is

- **Reading** takes about a tenth of a second, from the window appearing to knowing its text.
- **Speaking** begins while the rest of the passage is still being made. On the test machine, with four processor cores, the first word came about 0.3 seconds after the quest window appeared, and up to one second for some characters. The app listens to several beginnings in that time and keeps the one that suits the character.
- **Read only when I ask** and **Wait before reading** give it time to choose the beginning. Then the voice follows the button in less than a tenth of a second.

These are measurements on a Linux machine without the game. Your computer will differ. **Settings → Copy report** says how fast voices are made on yours.

Nothing has to be prepared in advance, so the option to prepare quests near you is gone. The app used 0.3 to 0.5 GB of memory in the same test.

## How quests are found

While LOTRO is in front, the app looks at the visible game window in memory, many times a second. Most looks cover only a sliver of the screen where quest windows open, so they cost next to nothing. When a quest window appears, its text goes to the text reader that is built into Windows, and a second picture makes sure that the text had settled. Windows without the usual frame are found by the words beside their quest buttons. Chat in its default corner is masked there, and windows with private text are skipped. If another window lies over a quest that the library knows, only the quest's own words are read, or nothing at all. Press **Read the screen now** when the app holds back a quest that you want to hear. Nothing is captured while another program is in front.

The quest library comes from [LOTRO Companion](https://github.com/LotroCompanion/lotro-data/tree/b843503d2f66153d7a20493a2e45c0e8b94f8556/lore) and is checked against fixed SHA-256 hashes. It supplies speaker names and corrects reading mistakes: what the library knows is spoken in its words, even if the letters on screen are tiny. A quest that it does not know is read twice when a word looks odd, and the reading that makes more sense is taken.

The title bar tells the app which quest is open. So changing the text size does not start it again. If smaller letters bring more of a long text into view, only that part is read.

It can still miss custom skins, partly covered windows and very short pages. Books, cinematics and speech bubbles are not supported. If your interface confuses it:

- Use the two correction shortcuts above. The app remembers the outline of the window, never its text.
- **Settings → Fixed reading area** lets you drag around the dialogue on a still picture of the game. Only that area is read from then on.
- **Settings → Speaker names from the game** installs a small add-on that reports who you have selected. Load it in LOTRO with `/plugins load VoiceNext`. It writes selected names, including those of players, to the local Script.log.

## Help

- **Everyone sounds different since the update.** That is meant to be. Version 0.9.3 has all new voices, and the old ones are gone. Change any of them in Characters.
- **The voices need a processor with AVX2.** Without it this version cannot speak, and no setting changes that.
- **Cannot read the game.** Windows needs English (United States) with its text recognition feature, under language settings. Run the game and this app with the same user and the same privileges.
- **Wrong speaker.** Change or forget the character in Characters. Two people with identical names share a voice.
- **No sound.** The first page says so when Windows does not take the sound. **Settings → Test sound** plays two notes and tells whether they went through. The app follows when you plug in headphones, and uses another output when the Windows default does not work.
- **Which version is this?** It stands at the bottom left of the window. To update, quit the app and run the new installer. From 0.9.3 on it tells you when the app is still open.
- **"uv trampoline failed to spawn Python child process".** The installers of 0.9.0 and 0.9.1 could show this when they opened the app. The app was installed all the same and opens from its shortcut.
- **Windows denies access to the voices.** That happens when a copy of the app was once started as administrator. Press **Repair access** and confirm once. It can also come from a security program, which then has to allow this app.
- **Waiting for the game.** Quests are read only while LOTRO is the window in front. When the game runs behind other windows, the app says that LOTRO is running.
- **The picture of the game is black.** Set LOTRO to windowed or full screen (windowed). Exclusive full screen hides the game from other programs.
- **A quest stays silent or stops early.** Press **Settings → Save details** right after it happened. This makes a zip file in `reports` in the data folder, with pictures of the game and the text of the last few quests. Recognised chat is left out, but it can still be seen in a picture when it lies over a quest. So look through the file before you send it along with your question.
- **Anything else.** The data folder (Settings → Open data folder) has `companion.log` and `crash.log` with errors of the program itself. They contain no dialogue. **Settings → Copy report** collects what the app can see of the game and your sound devices, to send along with a question.

## Privacy and removal

No dialogue, screenshot or name is sent anywhere. The app connects to the internet only for the downloads named above, which come from GitHub, PyPI and Hugging Face. Your data folder, `%LOCALAPPDATA%\LOTRO Voice Next`, holds the settings with the names of characters you met, spoken audio up to 1 GB, window outlines in `learning/`, the files you made with **Save details** in `reports/`, and the downloads. The list of earlier lines and the last eight readings exist only while the app is open.

To remove the app use Windows Installed apps or delete the extracted folder, then delete the data folder. If you installed the add-on, remove `VoiceNext` from the LOTRO plugins folder in Documents.

## Credits and licences

**The voices are the work of [Gradium](https://gradium.ai/phonon).**

- [Phonon 31M](https://huggingface.co/gradium/phonon-31m-en), the speech model, by Gradium. Apache-2.0. It builds on [Pocket TTS](https://github.com/kyutai-labs/pocket-tts) and the Mimi codec by Kyutai.
- [Phonon voices](https://huggingface.co/gradium/phonon-voices), by Gradium. Apache-2.0. The app uses the twelve designed characters and thirteen more voices, and mixes blends from them. The page has a sample of each.
- [ptts](https://github.com/gradium-ai/xn-ptts), the program that runs the model, by Laurent Mazare and Gradium. MIT or Apache-2.0.

Model and voices are downloaded from their makers at the first start and checked against fixed SHA-256 hashes, and again at each start. Python packages are checked the same way. They are not part of this repository.

Credit also to moveit124, ils94 and the LOTRO plugin community for pioneering this workflow. Other third-party parts keep their own terms: [uv](https://github.com/astral-sh/uv), [Python](https://www.python.org/), [Qt for Python](https://doc.qt.io/qtforpython-6/) (LGPL), [PyWinRT](https://github.com/pywinrt/pywinrt), [NumPy](https://numpy.org/) and [Pillow](https://python-pillow.org/). The quest library keeps its original rights.

This folder is independent code under [0BSD](LICENSE), so you can do anything you like with it, no credit needed. No game assets or dialogue are included. Unofficial community project, unaffiliated with the game publisher and rights holders.

## Development

| File | Role |
|---|---|
| `app.py`, `ui/`, `hotkeys.py`, `controls.py` | Window, tray, shortcuts |
| `core.py`, `runtime_state.py` | Startup, settings, characters. No interface code |
| `watcher.py` | Watches the game. Uses `screen.py`, `vision.py`, `quest_panel.py`, `quest_index.py`, `dialogue.py` |
| `ensemble.py`, `peoples.py` | Who speaks with which voice, and which people somebody belongs to |
| `feelings.py`, `performance.py` | Temperament, feelings, and how each passage is to be spoken |
| `names.py`, `names.txt` | Names that a voice would read wrongly. One word and its plain spelling per line, with a tab between them |
| `narration.py` | Turns text into speech, passage by passage |
| `troupe.py`, `voice.py` | The voices and their blends, and the speech kept on disk |
| `director.py`, `depth.py` | Chooses between takes, and how deep a voice sounds |
| `player.py`, `live_audio.py` | One continuous audio output |
| `access.py`, `priority.py` | Windows permissions, starting as administrator, and no power saving during a game |
| `stage.py`, `fake_game.py`, `smoke.py` | The stand-in game and the full check |
| `check_installer.py` | Opens the app from its own installer. Only for a GitHub machine |

Voices are numbered by their place in `troupe.ROLES`, and settings store these numbers. Add new ones at the end.

Run `python -m unittest discover -v` in this folder. With the dependencies installed this also drives the interface without a screen. `Start LOTRO Voice.cmd --check` sets up a clean runtime, starts the real app next to a stand-in for the game with a moving world and drawn quest windows, and reports the time from a window appearing to the first spoken word. It saves pictures of the interface in `shots`. `python smoke.py soak 120` plays hectically for two minutes and watches for missed quests and anything that wears out.

The workflow in GitHub's Actions tab starts by hand and builds the package and the installer. With a version number it publishes them, and with **check** it runs everything on Windows first.

Automated checks cannot judge a performance or your game. Reports about real play are the most useful contribution. Please use invented dialogue in them, and leave out private chat, logs and quest recordings.
