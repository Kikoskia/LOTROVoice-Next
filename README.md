# LOTRO Voice Next

A free Windows companion that reads quest dialogue aloud in *The Lord of the Rings Online*. Open it, open a quest, and listen. Every character gets a voice and keeps it. Speech runs on your own computer. No account, paid API or subscription.

![The companion while it reads a quest](companion/screenshot.png)

**[Get it](#get-it) · [Guide](companion/README.md) · [0BSD-licensed companion](companion/)**

## Get it

For 64-bit Windows 10 and 11, on a processor with AVX2. Nearly all computers made since about 2015 have it. A graphics card is not used for the voices.

1. Download **LOTROVoice-Next-Setup.exe** from the newest version on the [releases page](https://github.com/Kikoskia/LOTROVoice-Next/releases) and run it.
2. Open **LOTRO Voice Next** and wait for the first start to finish.
3. Open a quest in the game.

The first start downloads about 300 MB, of which the voices are 72 MB. The app asks to open as administrator, which you can decline or switch off in Settings. To update, run the new installer over the old version. Settings and cast are kept. The installer is not signed, so Windows may ask whether you trust it. Each release has checksums to compare, a ZIP for use without installing, and what is new.

## What it does

- **Starts by itself.** The first start fetches what it needs. After that it opens ready and listening. There is nothing to configure.
- **Finds quests on screen** in the English client, in windowed or borderless mode, and reads each one once.
- **Keeps a cast.** 51 voices for dwarves, elves, hobbits, humans, rangers, riders of Rohan, wizards, orcs, ents and children, matched by where somebody is met and how their name sounds. You can change any of them.
- **Speaks with feeling.** Every character has a lasting temperament. A feeling builds up, lingers and fades across a quest, and carries on when the same person speaks again soon.
- **Knows its names.** Hundreds of names of Middle-earth are spoken closer to how they should sound. You can add your own.
- **Answers quickly.** You hear the beginning while the rest is still being made.
- **Stays out of the way.** It lives in the tray and keeps talking when you look at another window. When you open the next quest, the old line fades out between two words.

## Status

This is an unsigned preview. It is tested next to a stand-in for the game. First tests in the live game are under way, and the voices of 0.9.3 have not been tried there yet. Reports from real play are the most useful contribution.

### Contributors

The [companion](companion/) is the current Windows preview. To contribute, run its unit tests, use original text for samples, and describe your test environment in a pull request. Please keep private logs, quest recordings, personal settings, credentials and game assets out of contributions.

The [research prototype](next/) is an early experiment with its own voices. The [samples](samples/) are recordings of voices from earlier previews. The root Python scripts belong to the historical project. None of these are part of the companion.

### Credits and licensing

**The voices are the work of [Gradium](https://gradium.ai/phonon).** The speech model is [Phonon 31M](https://huggingface.co/gradium/phonon-31m-en) and the characters come from, or are blended from, its [Phonon voices](https://huggingface.co/gradium/phonon-voices), where you can listen to them. Both are under Apache-2.0. The [ptts](https://github.com/gradium-ai/xn-ptts) library runs them, under MIT or Apache-2.0.

Thanks to [moveit124](https://github.com/moveit124/LOTROtoSpeech-moveit), ils94 and the LOTRO plugin community for the earlier narration tools. See the [upstream README](next/UPSTREAM-README.md). Quest and speaker names come from [LOTRO Companion](https://github.com/LotroCompanion/lotro-data).

The independently developed companion directory is under [0BSD](companion/LICENSE): do anything you like with it, no credit needed. Prior work, third-party software, model weights and voices retain their respective terms. The [guide](companion/README.md#credits-and-licences) lists them.

This is an unofficial fan project. It is unaffiliated with Standing Stone Games or the game's rights holders.
