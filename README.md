# LOTRO Voice Next

A free Windows companion that reads quest dialogue aloud in *The Lord of the Rings Online*. Open it, open a quest, and listen. Every character gets a voice and keeps it. Speech runs on your own computer. No account, paid API or subscription.

![The companion while it reads a quest](companion/screenshot.png)

**[Download the community preview](https://github.com/Kikoskia/LOTROVoice-Next/releases) · [Guide](companion/README.md) · [MIT-licensed companion](companion/)**

## What it does

- **Starts by itself.** The first start fetches what it needs. After that it opens ready and listening. There is nothing to configure.
- **Finds quests on screen** in the English client, in windowed or borderless mode, and reads each one once.
- **Speaks with expression.** Loudness, depth, tempo and pauses follow the mood of each sentence. Cards from NVIDIA with 8 GB or more can add a voice model that acts out each line.
- **Keeps a cast.** 53 English voices, matched to each character and easy to change.
- **Stays out of the way.** It lives in the tray, keeps talking when you look at another window and lets a sentence finish before moving on.

To run this branch from source, extract the ZIP, open **companion** and start **Start LOTRO Voice.cmd**.

## Listen first

[Play the 107-second sampler of the expressive voice](https://raw.githubusercontent.com/Kikoskia/LOTROVoice-Next/main/samples/LOTROVoice-Live.mp3) · [Track list and test notes](samples/) · [248 recordings of the standard voices](https://github.com/Kikoskia/LOTROVoice-Next/releases/tag/v0.3.0-preview.1). These were recorded with earlier previews.

## Status

This is an unsigned preview for 64-bit Windows 10 and 11. Automated checks on Windows cover installation, the interface, text recognition on drawn quest windows, synthesis and timing. Real play, sound devices and graphics cards vary, so reports are welcome.

### Contributors

The [companion](companion/) is the current Windows preview. To contribute, run its unit tests, use original text for samples, and describe your test environment in a pull request. Please keep private logs, quest recordings, personal settings, credentials and game assets out of contributions.

The [research prototype](next/) contains the experimental Qwen3-TTS design workflow and the earlier Kokoro implementation. Its 31 character descriptions are separate from the 211 English profiles in the Windows download. The root Python scripts belong to the historical project. Please use the companion launcher for the current preview.

### Credits and licensing

Thanks to [moveit124](https://github.com/moveit124/LOTROtoSpeech-moveit), ils94 and the LOTRO plugin community for the earlier narration tools. See the [upstream README](next/UPSTREAM-README.md). MIT applies only to the independently developed companion directory. Prior work, third-party software and model weights retain their respective terms.

This is an unofficial fan project. It is unaffiliated with Standing Stone Games or the game's rights holders.
