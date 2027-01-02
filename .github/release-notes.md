Version 0.9.1 finds the real quest window of the game again, fixes sound on computers where the Windows default output does not work, closes a gap that could read private chat aloud, and starts most new quests at once.

### Install

Run **LOTROVoice-Next-Setup.exe** on 64-bit Windows 10 or 11 and open LOTRO Voice Next. Prefer no installer? Extract **LOTROVoice-Next-Windows.zip** and open **Start LOTRO Voice.cmd**. Installing needs no administrator rights.

The app is not signed, so Windows may ask whether you trust it. Compare the download with `SHA256SUMS.txt` first. Coming from an earlier version? Close it. Your cast, settings and voices are kept. The quest library is downloaded once more, about 75 MB.

### New

- **A button on the quest window.** Press it to hear the quest again, or to stop.
- **Wait before reading**, or **Read only when I ask**, so that the app does not talk over what people say when you click on them.
- **Quests near you are prepared.** The app learns your level and area from the quests you read and makes the first words of those around you in quiet moments. They start almost at once, even if you have never opened them.
- **Sound test** in Settings, and a clear message when Windows does not take the sound.
- **The app tells that LOTRO is running** when the game is behind another window.
- **Copy report** in Settings, for questions about faults.
- **Opens as administrator.** Windows asks at each start. The app also works if you decline, and Settings can turn the question off.

### Fixed

- Version 0.9.0 did not recognise the usual quest window and fell back to a slow search that missed many quests, such as those of bulletin boards
- No sound at all on computers whose Windows default output is broken. Another output is used now.
- After one start as administrator, a normal start was denied access to the voices. New files no longer have this fault, and **Repair access** mends the old ones
- Chat lying over a quest could be read aloud. Only the quest's own words are spoken, or nothing.
- Names with accents, such as Ânghumu-ru, kept a quest from being recognised
- "Speaking" was shown although Windows refused the sound
- Stop and switching Listen off did not count while the voices were loading
- The same greeting from a second person was skipped
- Depth in Characters had no effect on the expressive voice, and some previews played the wrong voice

### Good to know

- This is a preview. Automated checks run it on Windows next to a stand-in for the game.
- With the expressive voice, quests near you are prepared only while the game is not in front.
- It uses about 1.3 GB of memory while you play, less on computers with little to spare.

[Guide](https://github.com/Kikoskia/LOTROVoice-Next/blob/main/companion/README.md)
