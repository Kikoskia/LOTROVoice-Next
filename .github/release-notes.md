Open it, open a quest, and listen. Version 0.9.0 sets itself up, has a new interface and starts speaking much sooner.

### Install

Run **LOTROVoice-Next-Setup.exe** on 64-bit Windows 10 or 11 and open LOTRO Voice Next. The first start downloads the voices and the quest library, about 600 MB in all. No administrator rights are needed. Prefer no installer? Extract **LOTROVoice-Next-Windows.zip** and open **Start LOTRO Voice.cmd**.

The app is not signed, so Windows may ask whether you trust it. Compare the download with `SHA256SUMS.txt` first. Coming from an earlier preview? Close it. Your cast, settings and voices are kept.

### New

- **Nothing to set up.** It fetches what it needs, opens the voices and starts listening by itself.
- **New interface.** Three pages, playback controls always in reach, and a tray icon.
- **Livelier, continuous speech.** Loudness, depth, tempo and pauses follow the mood of each sentence. Sentences no longer cut off or stall.
- **Works ahead.** It knows which lines follow in a quest and prepares them, so they start almost at once.
- **Better cast.** Characters get a male or female voice where the quest library knows their gender.

### Fixed

- About one in forty real quest lines was never read
- Quest windows were missed in front of blue sky or water
- Covering part of an open quest could start it again
- Recognition and the NVIDIA voice could stop for good during long sessions
- Changing headphones lost sound

### Good to know

- This is a preview. Automated checks run it on Windows next to a stand-in for the game. It has not been confirmed in the live game yet, nor its expressive voice on a real graphics card.
- The first line of a new quest can still take a few seconds on a slow processor, because the voice has to be made first.
- It uses about 1.3 GB of memory while you play, less on computers with little to spare.
- The learn-only and read-only modes, speaker pinning and the manual acting controls are gone. The voice list shows 53 voices. Blends you already use keep working.

[Guide](https://github.com/Kikoskia/LOTROVoice-Next/blob/main/companion/README.md) · [All changes](https://github.com/Kikoskia/LOTROVoice-Next/pull/8)
