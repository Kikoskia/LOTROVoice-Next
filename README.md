# LOTRO Voice Next

A free Windows companion that reads quest dialogue aloud in *The Lord of the Rings Online*. Open it, open a quest, and listen. Every character gets a voice and keeps it. Speech runs on your own computer. No account, paid API or subscription.

![The companion while it reads a quest](companion/screenshot.png)

**[Get version 0.9.0](#get-it) · [Guide](companion/README.md) · [0BSD-licensed companion](companion/)**

## Get it

For 64-bit Windows 10 and 11.

1. [Download the installer](https://github.com/Kikoskia/LOTROVoice-Next/releases/download/v0.9.0-preview.1/LOTROVoice-Next-Setup.exe) and run it.
2. Open **LOTRO Voice Next** and wait for the first start to finish.
3. Open a quest in the game.

The first start downloads about 600 MB and needs no administrator rights. Settings, cast and voices of earlier previews are kept. The installer is not signed, so Windows may ask whether you trust it. The [release](https://github.com/Kikoskia/LOTROVoice-Next/releases/tag/v0.9.0-preview.1) has checksums to compare, a ZIP for use without installing, and what is new.

## What it does

- **Starts by itself.** The first start fetches what it needs. After that it opens ready and listening. There is nothing to configure.
- **Finds quests on screen** in the English client, in windowed or borderless mode, and reads each one once.
- **Speaks with expression.** Loudness, depth, tempo and pauses follow the mood of each sentence. Cards from NVIDIA with 8 GB or more can add a voice model that acts out each line.
- **Keeps a cast.** 53 English voices, matched to each character and easy to change.
- **Works ahead.** It knows which lines follow in a quest and prepares them. Such a line starts one to two tenths of a second after its window opens. A line it could not see coming takes longer, because the voice has to be made first.
- **Stays out of the way.** It lives in the tray and keeps talking when you look at another window. When you open the next quest, the old line fades out between two words.

## Listen first

[Play the 107-second sampler of the expressive voice](https://raw.githubusercontent.com/Kikoskia/LOTROVoice-Next/main/samples/LOTROVoice-Live.mp3) · [Track list and test notes](samples/) · [248 recordings of the standard voices](https://github.com/Kikoskia/LOTROVoice-Next/releases/tag/v0.3.0-preview.1). These were recorded with earlier previews.

## Status

This is an unsigned preview. Automated checks on Windows install it, run it next to a stand-in for the game and measure how long a player waits. Version 0.9.0 has not been confirmed in the live game yet, nor its expressive voice on a real graphics card. Reports from real play are the most useful contribution.

### Contributors

The [companion](companion/) is the current Windows preview. To contribute, run its unit tests, use original text for samples, and describe your test environment in a pull request. Please keep private logs, quest recordings, personal settings, credentials and game assets out of contributions.

The [research prototype](next/) contains the experimental Qwen3-TTS design workflow and the earlier Kokoro implementation. Its 31 character descriptions are separate from the voices in the Windows companion. The root Python scripts belong to the historical project. Please use the companion launcher for the current preview.

### Credits and licensing

Thanks to [moveit124](https://github.com/moveit124/LOTROtoSpeech-moveit), ils94 and the LOTRO plugin community for the earlier narration tools. See the [upstream README](next/UPSTREAM-README.md). The independently developed companion directory is under [0BSD](companion/LICENSE): do anything you like with it, no credit needed. Prior work, third-party software and model weights retain their respective terms.

This is an unofficial fan project. It is unaffiliated with Standing Stone Games or the game's rights holders.
