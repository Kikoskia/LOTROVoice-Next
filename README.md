# LOTRO Voice Next

A free Windows companion for reading English quest dialogue aloud in *The Lord of the Rings Online*. It works locally with 28 Kokoro voices, a pronunciation dictionary, manual or automatic reading and individual character assignments.

**[Get the latest community preview](https://github.com/Kikoskia/LOTROVoice-Next/releases) · [Setup and keyboard guide](companion/README.md) · [MIT-licensed companion source](companion/)**

Extract **LOTROVoice-Next-Windows.zip** and double-click **Start LOTRO Voice.cmd**. Approve setup, then select **Download voices** in the app. No prior LOTROVoice installation, account or paid API is needed. If you want to listen first, download **Voice-auditions.zip** from the release page.

### What works in the preview

The Windows test workflow installs a private runtime, opens the desktop interface, checks OCR with generated English text and produces four original speech samples. The app starts speaking in short passages so it can prepare the rest of a quest during playback. The optional plugin provides names, and players can correct the casting.

Live quest detection, interaction with the game, actual speaker output and frame rates still need playtesting. The companion reads a rectangle that you select with two hotkey presses. It does not automatically locate every quest window. Voice auditions and community feedback will guide future changes.

### Contributors

The [companion](companion/) is the current Windows preview. To contribute, run its unit tests, use original text for samples, and describe your test environment in a pull request. Please keep private logs, quest recordings, personal settings, credentials and game assets out of contributions.

The [research prototype](next/) contains the experimental Qwen3-TTS design workflow and the earlier Kokoro implementation. Its 31 character descriptions are separate from the 28 English voice choices in the Windows download. The root Python scripts belong to the historical project. Please use the companion launcher for the current preview.

### Credits and licensing

Thanks to [moveit124](https://github.com/moveit124/LOTROtoSpeech-moveit), ils94 and the LOTRO plugin community for the earlier narration tools. See the [upstream README](next/UPSTREAM-README.md). MIT applies only to the independently developed companion directory. Prior work, third-party software and model weights retain their respective terms.

This is an unofficial fan project. It is unaffiliated with Standing Stone Games or the game's rights holders.
