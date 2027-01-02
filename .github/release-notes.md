Version 0.9.2 reads quests that used to stay silent or stop after the first sentence, above all on bulletin boards, and repairs the installer, which could not open the app on current versions of Windows.

### Install

Run **LOTROVoice-Next-Setup.exe** on 64-bit Windows 10 or 11 and open LOTRO Voice Next. Prefer no installer? Extract **LOTROVoice-Next-Windows.zip** and open **Start LOTRO Voice.cmd**. Installing needs no administrator rights.

The app is not signed, so Windows may ask whether you trust it. Compare the download with `SHA256SUMS.txt` first. Coming from an earlier version? Quit it with a right-click on its icon near the clock, then run the installer. Your cast, settings and voices are kept.

### Fixed

- "uv trampoline failed to spawn Python child process" when the installer opened the app. The installer passed on a restriction that kept the app from its own Python. Shortcuts were not affected.
- Quests stayed silent when names from the world shone through the quest window, above all near bulletin boards. Only the quest's own bright letters are read now.
- Going back to a quest you had just left was silent, or stopped after one sentence, because the app believed it was still being read
- Quests that differ in a single word, as on boards, were taken for each other
- A piece of text that cannot be spoken no longer ends the whole quest
- Wide quest windows were often not recognised at 2560 by 1600 and some other sizes
- The expressive voice broke up when the game kept the graphics card busy. It now asks Windows for priority, and when that is not enough it pauses between phrases instead of within words.
- The expressive voice changed between the parts of a quest. There are fewer parts now, and each character starts them all the same way.
- Watching the screen while a quest is open takes half as much of the processor
- The button on quest windows could stay invisible. It is now bright gold, a plain window without transparency, and comes back when the game moves in front of it.
- A quest that is closed and opened again is read again. Trying several times used to keep it silent.
- Speech that was paused and forgotten kept later quests silent, and so could a voice sample paused in Characters. A new quest is now always read.
- A quest was skipped while a sample in Characters was using its words
- The app could not be set up from a folder with brackets or an ampersand in its name
- **Copy report** kept saying "Copied"
- When that Python is missing or out of reach, the app now sets it up again instead of showing an error

### New

- **Copy report** includes the last few decisions, without any words of the game, and what became of the button
- **Save details** in Settings makes a file with pictures and the text of the last few quests, for when one stays silent. It stays on your computer until you send it.
- **The version** stands at the bottom left of the window
- **The installer notices when the app is still open**, so that the old version does not simply go on running

Everything from [0.9.1](https://github.com/Kikoskia/LOTROVoice-Next/releases/tag/v0.9.1-preview.1) is included: the button on quest windows, quests near you prepared in advance, and many fixes.

### Good to know

- This is a preview. It is tested next to a stand-in for the game, so the real one can still surprise it.
- With the expressive voice, quests near you are prepared only while the game is not in front.
- It uses about 1.3 GB of memory while you play, less on computers with little to spare.

[Guide](https://github.com/Kikoskia/LOTROVoice-Next/blob/main/companion/README.md)
