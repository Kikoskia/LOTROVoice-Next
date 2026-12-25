# LOTRO Voice Next — Windows community preview

Read English quest dialogue aloud with 28 local Kokoro voices. Choose a narrator, cast individual characters and adjust the pace or pronunciation. No login, subscription, cloud speech service or earlier LOTROVoice installation is needed.

## First launch

1. On 64-bit Windows 10 or 11, extract the entire Windows ZIP to a folder you own. Keep the files together. Run **Start LOTRO Voice.cmd** and accept the first-run download. The launcher installs a private Python runtime and dependencies under your local application data. It does not change your system Python. The launcher is an unsigned, readable script.
2. Choose **Download voices**. Allow about 350 MB of network traffic for the model alone and several GB of temporary free space for all downloads, extraction and cache. Wait for **Voices ready**. You can now disconnect from the internet for narration.
3. On the **Voices** tab, choose a voice, type a sample line or keep the example and select **Play sample**. Choose **Use for unnamed dialogue** to make this your default.
4. Close other quest readers to prevent double playback. Use a windowed or borderless LOTRO client and open a quest. With LOTRO in front, point to the upper left of the **dialogue body** and press Ctrl+Shift+F7. Move to the lower right of the text and press the same shortcut again. Exclude titles, buttons and objectives. You do not need to click or drag.
5. Press Ctrl+Shift+F8 to read the selected area. Repeat the two-corner selection if you move or resize the quest pane or change the UI scale. This preview reads visible text. Scroll manually to read additional passages.

| Keyboard shortcut | Action |
|---|---|
| Ctrl+Shift+F7 | Mark one corner, then the opposite corner |
| Ctrl+Shift+F8 | Read the area now, replacing current speech |
| Ctrl+Shift+F9 | Toggle automatic reading during this session |
| Ctrl+Shift+F10 | Stop speech and clear the queue |

These shortcuts are registered while the program is open. Close conflicting tools if Windows cannot reserve one. Automatic reading starts off. It checks for two matching reads and can pick up unrelated text under the selected rectangle. Use manual reading for the most control. Switching to another application stops new scans. Audio already queued may continue. Playback volume changes apply to the next spoken segment.

## Character voices

The **In game** tab offers an optional **Install name plugin** button. This copies two files to the VoiceNext subfolder of your LOTRO Documents plugin directory. Restart the game if necessary and type `/plugins load VoiceNext`. Select a character again. This plugin writes selected target names, including player names, to the local Script.log. There is no upload. The last reported target may differ from the speaker. After four minutes without a log update the app falls back to the narrator.

Group and voice filters guide automatic casting. They do not identify the character's actual gender or ancestry. To correct a voice, open **Voices**, enter or check the character's name, choose a voice and select **Save voice**. **Forget** restores automatic casting. Recurring names share one assignment.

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

Run `python -m unittest discover -v` in this folder for the logic suite. On a clean Windows machine, `Start LOTRO Voice.cmd --check` installs the same runtime, opens the interface hidden, tests Windows OCR on generated text and renders four original voice samples. This downloads the model into a separate test directory. The live game and speakers still need human testing.

This folder contains independently authored code under the [MIT license](LICENSE). The sibling legacy project and experimental Qwen work have separate histories and are excluded from the Windows ZIP. Credit to moveit124, ils94, and the LOTRO plugin community for pioneering this workflow. No game assets or game dialogue are included.

Third-party tools and data are downloaded separately and retain their own terms. See [uv](https://github.com/astral-sh/uv), [Python](https://www.python.org/), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), [PyWinRT](https://github.com/pywinrt/pywinrt), [NumPy](https://numpy.org/) and [Pillow](https://python-pillow.org/). Dependencies are listed in requirements.txt. Unofficial community project, unaffiliated with the game publisher and rights holders.
