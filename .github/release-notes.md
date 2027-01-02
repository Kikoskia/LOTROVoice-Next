Version 0.9.6 repairs what 0.9.5 had not: changing the text size could still start a quest again, and words were misread in very small or very large letters.

- **Changing the text size does not start the quest again.** The app now goes by the title of the quest window, which stays the same whatever the size. If smaller letters bring more of a long text into view, only that part is read, after what is being said.
- **Fewer misread words.** Quests from the library are spoken in the words of the library, even when the letters on screen are hard to read. Other quests are read twice when a word looks odd, such as a name that begins with a 7.
- **Very large letters** are made smaller before they are read.

- **Tasks on a board** that differ in a word or two are told apart, and quests on very wide screens are found.
- **Quests that speak of whispers, a password or a vault** were sometimes held back, because the app took them for chat or a menu. It now looks at the shape of the text. Chat is still never read.

**Before this version the app was broken on purpose**, for hours and in every way we could think of. What gave way was repaired:

- A damaged voice file silenced the app for good. It now fetches the file again by itself.
- Everybody's voice could be forgotten when another program held the settings file for a moment.
- People added by hand often got a voice of the wrong gender.
- The depth slider could change the wrong person. "Listen" stopped in the middle of a sentence.
- The window froze for seconds when somebody had met thousands of people.
- A full disk silenced the app. A new quest waited for speech that nobody wanted any more.

**Safer**

- Names and text from the screen are only ever shown, never interpreted. Before, a specially made name could have made Windows call on a stranger's computer.
- Every package of the setup is checked by its fingerprint. Files that somebody puts next to the app can no longer stand in for parts of Python or Windows.
- Copy report and Save details leave out your Windows name and what looks like private chat. Still look at the pictures before you send them.

Quit the app and run the installer over it. A setup window appears once and checks the packages. Your characters keep their voices.

## What 0.9.5 brought

- **A shortcut that does the same as the gold button.** It reads the open quest, or stops. It works in every screen mode, also in plain Full Screen, where the button cannot be shown. It is **Ctrl+Alt+Shift+Q**. Under Settings → Shortcuts you can change it, also to button 4 or 5 of your mouse. Those work only while LOTRO is in front, and the game gets the click as well.
- **Quests are no longer read again** when you come back to the game after Alt+Tab.
- **The button is always there in a window.** In 0.9.4 it could switch itself off for good.

For the button, play in **Full Screen (Windowed)**. It fills the screen like Full Screen and can be chosen in the graphics options of LOTRO.

## What 0.9.4 brought

- Quests with two wide buttons, such as Accept and Decline, stayed silent in smaller quest windows. They are read now.
- LOTRO was minimized when a quest was read if the game ran in plain Full Screen.

## What 0.9.3 brought

New voices for everybody. Quests are also read that used to stay silent or stop after the first sentence, above all on bulletin boards.

**Coming from 0.9.1 or older, expect everyone to sound different.** Each character you have met gets one of the new voices, once. They keep their name, people and mood. If you had picked a voice or a depth by hand, also for the narrator, pick it again in Characters.

### Install

Run **LOTROVoice-Next-Setup.exe** on 64-bit Windows 10 or 11 and open LOTRO Voice Next. Prefer no installer? Extract **LOTROVoice-Next-Windows.zip** and open **Start LOTRO Voice.cmd**. Installing needs no administrator rights.

Coming from an earlier version? Quit it with a right-click on its icon near the clock, then run the installer over it. Your settings and cast are kept, and the new voices are downloaded, 72 MB. The app is not signed, so Windows may ask whether you trust it. Compare the download with `SHA256SUMS.txt` first.

The voices need a processor with AVX2. Nearly all computers made since about 2015 have it, and the app tells you if yours does not.

### New voices

- **51 characters** for dwarves, elves, hobbits, humans, rangers, riders of Rohan, wizards, orcs, ents and children
- **Voices that fit the place.** The app works out somebody's people from where they are met and how their name sounds. So someone in the Shire gets a hobbit's voice and someone in Thorin's Gate a dwarf's. That covers about 7 in 10 quest lines. Everybody else gets one of the human voices, and you can change any choice in Characters.
- **The same for everybody.** They run on the processor and need no graphics card. The separate Expressive voice for NVIDIA cards, with its download of 8 GB, is gone.
- **Temperament.** Each character has their own way of showing feelings, their own pace and their own rests, and keeps them.
- **Feelings that last.** They build up, linger and fade across a quest. When the same person speaks again within three minutes, they go on from there.
- **Fewer jumps in pitch.** Several takes are made of each passage, and the one that follows on best is kept.
- **Rests that follow the punctuation.** Short at a comma, clear between sentences, longest between paragraphs, and none in the middle of a phrase.
- **Names.** Hundreds of names, such as Aughaire, Forochel and Celeborn, are spoken closer to how they should sound. Your own pronunciations still come first.
- **The narrator** reads boards, letters and signs
- **No preparing.** Speech begins while the rest is still being made, so "Prepare quests near you" is gone.
- The first page offers to delete the old voices, which nothing uses any more. They stay until you click.

### Also new since 0.9.1

- **Save details** in Settings makes a file with pictures and the text of the last few quests, for when one stays silent. It stays on your computer until you send it.
- **The version** stands at the bottom left of the window
- **The app opens as administrator.** Windows asks at each start. If you decline, it works as well, and Settings turns the question off.
- **Repair access** opens the app's own files again when Windows has closed them
- **The installer notices when the app is still open**, from this version on. Version 0.9.1 and older have to be quit by hand first.

### Fixed since 0.9.1

- Quests stayed silent when names from the world shone through the quest window, above all near bulletin boards
- Quests that differ in a single word, as on boards, were taken for each other
- Going back to a quest you had just left was silent, or stopped after one sentence
- A quest that is closed and opened again is read again
- Wide quest windows were often not recognised at 2560 by 1600 and some other sizes
- The button on quest windows could stay invisible. It is now bright gold and comes back when the game moves in front of it.
- Speech that was paused and forgotten, or a sample playing in Characters, kept new quests silent
- A piece of text that cannot be spoken no longer ends the whole quest
- "uv trampoline failed to spawn Python child process" when the installer opened the app
- The app could not be set up from a folder with brackets or an ampersand in its name

### Good to know

- This is a preview. It is tested next to a stand-in for the game. The new voices have only had a first short try in the real game, so please tell how they sound there.
- Moods are taken from the words. The app does not understand the story and can misread a line.

The voices are made by [Gradium](https://gradium.ai/phonon): [Phonon 31M](https://huggingface.co/gradium/phonon-31m-en) with its [voices](https://huggingface.co/gradium/phonon-voices), both under Apache-2.0.

[Guide](https://github.com/Kikoskia/LOTROVoice-Next/blob/main/companion/README.md)
