Version 0.9.2 repairs the installer, which could not open the app on current versions of Windows, and no longer stays silent after speech was paused.

### Install

Run **LOTROVoice-Next-Setup.exe** on 64-bit Windows 10 or 11 and open LOTRO Voice Next. Prefer no installer? Extract **LOTROVoice-Next-Windows.zip** and open **Start LOTRO Voice.cmd**. Installing needs no administrator rights.

The app is not signed, so Windows may ask whether you trust it. Compare the download with `SHA256SUMS.txt` first. Coming from an earlier version? Quit it with a right-click on its icon near the clock, then run the installer. Your cast, settings and voices are kept.

### Fixed

- "uv trampoline failed to spawn Python child process" when the installer opened the app. The installer passed on a restriction that kept the app from its own Python. Shortcuts were not affected.
- Speech that was paused and forgotten kept later quests silent, and so could a voice sample paused in Characters. A new quest is now always read.
- A quest was skipped while a sample in Characters was using its words
- **Copy report** kept saying "Copied"
- When that Python is missing or out of reach, the app now sets it up again instead of showing an error

### New

- **Copy report** includes the last few readings, without any of their words, so that it shows why a quest stayed silent
- **The version** stands at the bottom left of the window
- **The installer notices when the app is still open**, so that the old version does not simply go on running

Everything from [0.9.1](https://github.com/Kikoskia/LOTROVoice-Next/releases/tag/v0.9.1-preview.1) is included: the button on quest windows, quests near you prepared in advance, and many fixes.

### Good to know

- This is a preview. Automated checks run it on Windows next to a stand-in for the game.
- With the expressive voice, quests near you are prepared only while the game is not in front.
- It uses about 1.3 GB of memory while you play, less on computers with little to spare.

[Guide](https://github.com/Kikoskia/LOTROVoice-Next/blob/main/companion/README.md)
