# LOTRO Voice Next — Windows community preview 0.3

Read English quest dialogue aloud with 28 local English Kokoro voices and 183 two-voice blends. Choose a narrator, cast individual characters and adjust the pace or pronunciation. No login, subscription, cloud speech service or earlier LOTROVoice installation is needed.

## Listen before installing

For a quick listen, play **LOTROVoice-12-scenes.wav**. For the full set, download **LOTROVoice-Listening-Room.zip** from [Releases](https://github.com/Kikoskia/LOTROVoice-Next/releases). Extract the entire folder and open **Listen.html** in a browser. The page works offline. Start with **Scenes** for 28 performances, then **Same voice** to compare nine deliveries of the same passage. **Originals** and **Blends** use a common line for 211 profile comparisons. Play one, choose **Pin A**, play a second, then switch between **Play A** and **Play B**. Each track is also an ordinary WAV file.

## First launch

Already using 0.2? Close the old version, back up `%LOCALAPPDATA%\LOTRO Voice Next\settings.json` and extract the new ZIP into a fresh folder. The new app uses the existing model and settings. Keep the new and old app from running at the same time. Older versions cannot read blended profile IDs.

1. On 64-bit Windows 10 or 11, extract the entire Windows ZIP to a folder you own. Keep the files together. Run **Start LOTRO Voice.cmd** and accept the first-run download. The launcher installs a private Python runtime and dependencies under your local application data. It does not change your system Python. The launcher is an unsigned, readable script.
2. Choose **Download voices**. Allow about 350 MB of network traffic for the model alone and several GB of temporary free space for all downloads, extraction and cache. Wait for **Voices ready**. You can now disconnect from the internet for narration.
3. On the **Voices** tab, choose a voice, type a sample line or keep the example and select **Play sample**. Choose **Set narrator** to make this your default.
4. Close other quest readers to prevent double playback. Use a windowed or borderless LOTRO client and open a quest. With LOTRO in front, point to the upper left of the **dialogue body** and press Ctrl+Shift+F7. Move to the lower right of the text and press the same shortcut again. Exclude titles, buttons and objectives. You do not need to click or drag.
5. Press Ctrl+Shift+F8 to read the selected area. Repeat the two-corner selection if you move or resize the quest pane or change the UI scale. This preview reads visible text. Scroll manually to read additional passages.

| Keyboard shortcut | Action |
|---|---|
| Ctrl+Shift+F6 | Mark opposite corners around a visible NPC name only (optional) |
| Ctrl+Shift+F7 | Mark one corner, then the opposite corner |
| Ctrl+Shift+F8 | Read the area now, replacing current speech |
| Ctrl+Shift+F9 | Toggle automatic reading during this session |
| Ctrl+Shift+F10 | Stop speech and clear the queue |

These shortcuts are registered while the program is open. Close conflicting tools if Windows cannot reserve one. Automatic reading starts off. It checks for two matching reads and can pick up unrelated text under the selected rectangle. Use manual reading for the most control. Switching to another application stops new scans. Audio already queued may continue. Playback volume changes apply to the next spoken segment.

## Build a cast

1. **Voices** — Enter a name, then press Enter or **Look up**. Pick a scene or type a line. Use the arrows to hear consecutive voices. Choose a role, voice category and character register, then **Suggest voice**. **Compare another** lets you try an alternative. **Save voice** stores your chosen profile, register and delivery for this character. The **Pace** and **Expression** sliders apply globally.
2. **Cast** — Search names or voices, filter saved choices, or look for **Shared** profiles. Select a row and **Edit or listen**. **Pin speaker** overrides other name sources for this session until cleared. Use this for a conversation where the game reports the wrong target. The **Forget** button on Voices releases the saved assignment. The next encounter will be cast again.
3. **In game** — For a visible name, use Ctrl+Shift+F6 on two corners of the name, excluding labels, portrait, title and quest text. This switches on name OCR. Turn it off to use the optional plugin instead. A pin has priority, then the selected name source, then the narrator. If you cannot see the name in a stable place, prefer the plugin or a pin.

New named speakers are saved automatically to local settings, including any player names or mistakes picked up from your selected area or target. If a name is wrong, forget it and adjust the area. Two characters with identical names share a profile. The optional lore guide links familiar aliases such as Strider and Aragorn and suggests voice categories from known names and role words. The choices are editorial guesses. Turn off alias linking in Cast to treat different names separately. Existing assignments are preserved. Manual saves can intentionally reuse a voice.

The automatic selector looks for unused profiles first, then considers recent voices, shared source voices, role and register. After a pool runs out, it favors less-used profiles. Unrestricted selection has 211 profiles. Voice category and British filters narrow that pool. Each blend averages two Kokoro style vectors before synthesis. Some combinations sound similar. They share the same underlying 28 English voices. No actor recordings are required.

### Direction

**Follow dialogue** uses sentence cues such as "hurry" or "farewell" and punctuation to change rate, level and pauses. It can misread tone. Choose **Natural** for steady delivery, or set a fixed tone. **Expression** at zero removes mood variation, while a character's register and the global pace still apply. This is timing and level direction with a neural voice, not a trained emotional acting model.

### Optional target plugin

The **In game** tab offers an optional **Install name plugin** button. This copies two files to the VoiceNext subfolder of your LOTRO Documents plugin directory. Restart the game if necessary and type `/plugins load VoiceNext`. Select a character again. This plugin writes selected target names, including player names, to the local Script.log. There is no upload. The last reported target may differ from the speaker. After four minutes without a log update the app falls back to the narrator.

Use **Pronunciation** to enter one substitution per line, for example `Aelwyn = Ayl win`. These are spoken spellings. Check the result with **Play sample**. No automatic rewrite of the dialogue is performed.

## Help, privacy and removal

- Missing OCR language? Install the English (United States) OCR language capability in Windows language settings. Use the same Windows account and normal privileges for the game and companion.
- Empty or garbled text? Make sure the text is visible and unobstructed, increase its size and select the dialogue rectangle again. Windows OCR and game fonts can disagree.
- The voice model and installer tool are checked against pinned SHA-256 digests. If verification fails, stop and check for a newer build.
- The app checks the foreground process name before reading the selected area. The captured pixels are processed in memory. No game memory or microphone access, automated game input, analytics, or external dialogue service is used. Other overlays visible over the area can be captured.
- The local folder contains settings, a pronunciation dictionary, any saved names, and speech WAVs with a target cache limit of 512 MiB. Others who can read the folder could listen to them. To clear audio, close the app and remove only its audio folder.
- To remove the app, close it and remove the extracted folder and `%LOCALAPPDATA%\LOTRO Voice Next`. Remove the optional `VoiceNext` plugin folder under LOTRO's Documents/Plugins if you installed it. The game manages its own Script.log.
- For a bug report include your Windows version, UI scale, chosen voice, and steps to reproduce with invented dialogue. Omit personal paths, screenshots of private chat, logs, credentials and actual quest recordings.

## Development and attribution

Run `python -m unittest discover -v` in this folder for the logic suite. On a clean Windows machine, `Start LOTRO Voice.cmd --check` installs the same runtime, opens the interface hidden, tests Windows OCR on generated text and renders four original voice samples. This downloads the model into a separate test directory. The live game and speakers still need human testing. For the full audition library use `python gallery.py 0 1` followed by `python gallery.py assemble` with dependencies installed. This takes several minutes. The release workflow renders the same set across four runners, checks signal levels, rates, duration, file counts and duplicates, and packages the listening page. Before publishing it transcribes just these original lines with a separate Parakeet recognizer. The test compares lowercase words with punctuation removed. A difference can originate in either model. Repeating the same comparison line makes the overall score optimistic for unfamiliar text. Review the Scene score separately. The [first transcription check](https://github.com/Kikoskia/LOTROVoice-Next/actions/runs/51769209789) matched 211/211 shared lines, 9/9 direction comparisons and 23/28 original scenes exactly. Compare the Captain, Baker, Sentry, Stable hand and Messenger clips by ear. One difference was the spelling of centre versus center. Word matching cannot judge emotion or naturalness. The recognizer is for developers only. It never runs in the companion.

This folder contains independently authored code under the [MIT license](LICENSE). The sibling legacy project and experimental Qwen work have separate histories and are excluded from the Windows ZIP. Credit to moveit124, ils94, and the LOTRO plugin community for pioneering this workflow. No game assets or game dialogue are included.

Third-party tools and data are downloaded separately and retain their own terms. See [uv](https://github.com/astral-sh/uv), [Python](https://www.python.org/), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), [PyWinRT](https://github.com/pywinrt/pywinrt), [NumPy](https://numpy.org/) and [Pillow](https://python-pillow.org/). Dependencies are listed in requirements.txt. Unofficial community project, unaffiliated with the game publisher and rights holders.
