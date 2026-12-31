# LOTRO Voice Next — Windows community preview 0.7.0

Read English quest dialogue aloud with 28 local English Kokoro voices and 183 two-voice blends. Choose a narrator, cast individual characters and adjust the pace or pronunciation. No login, subscription, cloud speech service or earlier LOTROVoice installation is needed.

## Test this preview

Close the previous companion. Extract to a fresh folder and double-click **Learn-LOTRO.cmd** (inside **companion** in a source archive). This starts Read + learn. The normal **Start LOTRO Voice.cmd** starts with scanning off. Existing voice models, cast and Studio preferences are reused. First-time setup requires internet access. Check that the title says **0.7.0 preview**.

Open an unobstructed quest with the English client in front. Leave it open for two scans. Enable **Learn → Diagnostics** before switching to the game to view the last scan, its decision, elapsed scan time and up to 86 characters of approved dialogue on return. Disable it before sharing your screen. This preview is held in memory. **Queued** counts submitted narration, and **Started** counts audio accepted by Windows. Use **Acting → Play take** with your own text to test the selected output independently.

## Listen before installing

Try [30 takes in Studio Live](https://raw.githubusercontent.com/Kikoskia/LOTROVoice-Next/main/samples/LOTROVoice-Live.mp3). This sampler uses original scripts and synthetic speech. See the [track list and test notes](https://github.com/Kikoskia/LOTROVoice-Next/tree/main/samples).

For a quick listen to Standard, play **LOTROVoice-12-scenes.wav**. For the full set, download **LOTROVoice-Listening-Room.zip** from [the earlier listening room](https://github.com/Kikoskia/LOTROVoice-Next/releases/tag/v0.3.0-preview.1). Extract the entire folder and open **Listen.html** in a browser. The page works offline. Start with **Scenes** for 28 performances, then **Same voice** to compare nine deliveries of the same passage. **Originals** and **Blends** use a common line for 211 profile comparisons. Play one, choose **Pin A**, play a second, then switch between **Play A** and **Play B**. Each track is also an ordinary WAV file.

## First launch

Already using an older version? Close the old version, back up `%LOCALAPPDATA%\LOTRO Voice Next\settings.json` and run the new installer or extract the ZIP into a fresh folder. The new app uses the existing model and settings. Keep the new and old app from running at the same time. Older versions cannot read blended profile IDs.

1. On 64-bit Windows 10 or 11, run **LOTROVoice-Next-Setup.exe** and open LOTRO Voice Next from Start. Alternatively, extract the entire ZIP to a folder you own and run **Start LOTRO Voice.cmd**. Both downloads are unsigned. Verify the published SHA-256 hashes before use. Accept the first-run download. The launcher installs a private Python runtime and dependencies under your local application data. It does not change your system Python. The launcher is an unsigned, readable script.
2. Choose **Download voices**. Allow about 350 MB of network traffic for the model alone and several GB of temporary free space for all downloads, extraction and cache. Wait for **Voices ready**. You can now disconnect from the internet for narration.
3. On the **Voices** tab, choose a voice, type a sample line or keep the example and select **Play sample**. Choose **Set narrator** to make this your default.
4. For automatic detection, open **Learn** and choose **Read + learn**. The two-corner method below is optional.

## Hands-free quests

Use a windowed or borderless English client and close other quest readers. **Get quest index** optionally downloads about 75 MB of English quest and speaker data from [LOTRO Companion](https://github.com/LotroCompanion/lotro-data/tree/b843503d2f66153d7a20493a2e45c0e8b94f8556/lore). Both files are checked against fixed SHA-256 hashes. The offline index has 42,242 distinct text and speaker pairs. No game dialogue is bundled in the installer. Game texts retain their original rights. The approach was informed by [LOTRO Spoken's public description](https://www.lotrointerface.com/downloads/info1367). This implementation is independent.

- **Read + learn** reads likely quest dialogue and learns from normal play. **Learn silently** saves layouts without synthesizing speech. **Read only** uses existing corrections without saving new layouts. All three modes end when you close the app. **End** stops scanning and playback. **Pause** on Learn pauses scanning. The bottom Pause controls audio only.
- Keep the quest open for two scans. The default skin detector checks the title strip, vertical borders, two panes and bottom buttons, including single-button reminders. It enlarges neutral text from the left pane for OCR and removes strongly colored instruction rows. It can miss custom skins, colored story text or partly covered panels. Close Help first. When no frame is identified, Windows OCR looks for a cluster of text beside quest controls and excludes nearby objectives, rewards and many other interface elements. Reference matches can supply a speaker and correct closely matching full passages. Partial matches keep the visible text. A pinned speaker takes priority. Other fallbacks include the optional VoiceNext plugin, a recognized speaker heading and the narrator.
- For feedback, use **Ctrl+Shift+F3** on a missed dialogue panel or **Ctrl+Shift+F4** to ignore a false positive while it remains visible. These optional corrections require a learning session. **Ctrl+Shift+F5** pauses or resumes. **F10** with the same modifiers stops queued speech. Review diagrams with **Previous** and **Next**. **Dialogue** and **Ignore** change a label. **Delete** removes one example. **Clear all** ends scanning and deletes the learning set. A complete multi-line quotation without recognizable buttons can be confirmed explicitly. Only similar quoted layouts can reuse this correction. Unmarked ordinary paragraphs, chat and blocked interfaces still require a safer selection or remain silent.
- While enabled, the app processes visible pixels within the foreground LOTRO client in memory. It masks the default lower-left chat area and bottom strip before OCR. Moved chat and overlays may still be visible. Pause before displaying private information. No microphone or system audio is captured. Scanning sends no data out.
- Existing v1 layouts are copied on first launch. Clear all deletes both versions. The file `learning/layouts-v2.json` under the app data folder contains normalized row and control rectangles, scale, aspect ratio, flags, source category and labels. No screenshot, transcript or NPC name goes into it. A rolling limit of 120 automatic and 50 corrected examples per class keeps at most 510. Corrections influence closely matching layouts immediately. Three nearby reference-confirmed layouts can help recognize a partly obscured quest. This is a small local nearest-neighbour classifier for screen layouts. Voice models stay unchanged. Cast settings, the speech cache and `reference.db` are separate. Close the app to remove the optional reference file.
- This experimental detector can miss short or fast-changing pages, read unrelated text, pick a wrong speaker or repeat a line after scrolling. It targets quest panels. Ambient speech bubbles, books and cinematics have no dedicated support. Keep other overlays hidden and switch to the manual fallback as needed.

### Check collection while playing

The **Learn** tab shows scans, verified saves, total layouts, accepted speech requests, audio starts and errors. A scan may reuse a confirmed unchanged frame for up to 2.5 seconds. The first two observations of a dialogue are read independently. Repeated examples are deduplicated. Each new layout write is checked by reading the file back. When scrolling through a named speaker's text, an exact overlap of eight or more words can be skipped.

During learning, `learning/session.json` contains the current or most recent session's aggregate counters, heartbeat, timing medians and health warnings. It has no speaker names, images, OCR text or gameplay history. The heartbeat refreshes about every four seconds. Switching to another app puts the scanner in waiting mode. **Clear all** removes both the diagrams and session report. Read only does not start a new report.

- **Scans** with no new saves can mean a known layout, an empty scene, an unsupported window or an unstable panel. Try leaving a quest open for a couple of seconds.
- **Verified saves** includes corrections and removals. The total can differ from the number of stored layouts.
- **Queued** counts accepted requests. **Started** means the first buffer or clip was accepted by Windows. It cannot establish audibility. The report separates time from the first matching capture (`first_frame_to_playback_median_ms`) from time after submission (`to_playback_median_ms`). Both end when Windows accepts audio. Neither includes waiting for the next poll before the first capture.
- If scanning stalls or repeats errors, check windowed mode, OCR availability and the active window. A long streak without readable text can also occur in cinematics. Low disk space or a damaged layout file can prevent learning. A damaged file is left in place until you choose **Clear all**.
- Ctrl+Shift+F9 with no region set starts hands-free read-only mode. Use **End** on Learn to stop it.

### Response time in 0.6.2

Complete-looking dialogue gets an earlier second scan. A changing word restarts confirmation. Unfinished text gets longer to settle. Studio can prepare the Windows output in parallel with synthesis and reuse it for ten seconds between lines. Stop still invalidates queued audio. A minimized, moved or resized client invalidates pending captures.

On one RTX 5080 Laptop GPU, a controlled comparison with 0.6.1 measured the following medians from simulated panel appearance to the first accepted Windows buffer. Four previously uncached English lines with a warmed Studio Live model took 1.34 s before and 0.73 s after. Twelve cached trials with varying popup timing took 1.19 s before and 0.58 s after. The four rendered WAV files had matching digests across the comparison. The fixture used 1600 × 1000 images, Windows OCR, a temporary profile and zero app volume. This excludes desktop pixel acquisition, live game load, cold loading and physical speaker latency. These are small-sample measurements. Reproduce the comparison with the developer script [response_benchmark.py](https://github.com/Kikoskia/LOTROVoice-Next/blob/main/companion/response_benchmark.py).

## Manual fallback

1. Open a quest. Choose **Learn → Select text** or **In game → Select text**, then switch to LOTRO within 20 seconds. The preview is a temporary, masked screenshot held in memory. Drag around just the dialogue, excluding the title, buttons, objectives and chat. Escape cancels. Saving a region ends hands-free learning.
2. Return to the same game window within 20 seconds to hear it once. Use **In game → Read once** to repeat. Choose **Learn → Read + learn** again to resume automatic detection. Use **Select name** for an optional speaker region in manual mode.
3. Alternatively, point at two opposite corners and press Ctrl+Alt+Shift+D at each corner. Ctrl+Alt+Shift+R reads the area. Reselect after moving or resizing the panel.
4. In **Learn → Shortcuts**, pick a combination or **Off** for each action. **Apply** saves and registers the changes immediately. Unavailable keys are listed on **In game**. The previous F7 and F8 bindings are off by default. These shortcuts are global while the app runs. No game bindings are modified.

| Keyboard shortcut | Action |
|---|---|
| Ctrl+Shift+F6 | Mark opposite corners around a visible NPC name only (optional) |
| Ctrl+Alt+Shift+D | Mark one corner, then the opposite corner |
| Ctrl+Alt+Shift+R | Read the area now, or scan for a panel if no region is saved |
| Ctrl+Shift+F9 | Toggle manual-region reading, or pause active hands-free detection |
| Ctrl+Shift+F10 | Stop speech and clear the queue |

These shortcuts are registered while the program is open. Close conflicting tools if Windows cannot reserve one. Automatic reading starts off. It checks for two matching reads and can pick up unrelated text under the selected rectangle. Use manual reading for the most control. Switching to another application stops new scans. Audio already queued may continue. Playback volume changes apply to the next spoken segment.

## Studio acting on NVIDIA GPUs

Studio gives the model a description of the role, situation, pace and emotion alongside the dialogue. It uses [Qwen3-TTS 1.7B CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) with nine built-in speakers and English dialogue. It does not clone actors or send your script to a service. Try Ryan and Aiden for English first. Other speakers can have noticeable accents. Roles such as Ranger, Hobbit and Elf are requests for a performance. The model can ignore them or change the words. Use the [audition guide](https://github.com/Kikoskia/LOTROVoice-Next/tree/main/samples) to hear how it handles a range of lines.

1. Install Standard first for ordinary play. Close games for Studio setup. Allow about 8 GB of additional downloads and 25 GB of free disk. Use a recent NVIDIA GPU with a current CUDA 12.8 compatible driver and at least 6 GB of **free** video memory. The Windows Studio worker has been tested on an RTX 5080 Laptop GPU. Other hardware may need more headroom.
2. Choose **Acting → Install Studio**. With Studio 0.4, select **Upgrade Studio** to reuse the existing runtime and weights and add the accelerator. Leave the app open. Setup creates a separate Python environment, installs PyTorch and its dependencies, resumes partial model downloads, verifies model files and checks that the model loads offline. On failure, open **Pronunciation → Open local data** and check `Studio-setup.log`. Try setup again with other GPU workloads closed.
3. Enter a name and choose **Look up**. Leave the name blank for narration. Check **Studio output** and select **Warm up**. The Windows default is preferred. If the mapper is unavailable the first available device is selected. Confirm the output before listening. Restart after changing devices. Choose a speaker, vocal style, role and mood. Type an optional note such as *You are reassuring a child while listening for footsteps outside*. Only the first 200 characters of the note are used. The expression and pace sliders on Voices set the overall direction.
4. Choose **Play take** with the same sentence for several moods. **Another take** changes the random seed. **Save actor** stores the current choice, seed variation and direction for this name. Try **Follow dialogue** for a character who will encounter different situations. A fixed mood stays in effect across lines. The wording is processed separately from the direction.
5. Set **In game** on the Acting tab. **Standard** is the fast default. **Saved only** gives Studio to characters you explicitly save here. **All dialogue** automatically casts other speakers, balancing use within the available voice category. The nine voices will recur. **Remove actor** removes the Studio choice and retains the Standard assignment. **Forget** on Voices clears both for a named character.

To try a scene after reading it with Standard, choose **Last quest** on Acting. This loads the most recently accepted passage and speaker from memory for this session. Check the words and name before playing. The app never saves a transcript history.

### Choose a playback mode

- **Live** uses [faster-qwen3-tts 0.3.0](https://github.com/andimarafioti/faster-qwen3-tts/tree/v0.3.0) and CUDA graphs to run the same 1.7B model at its existing precision. It sends approximately 0.8 seconds of speech at a time to Windows. A single gain setting applies across the line. Live stores the same PCM samples for replay.
- **Buffered** uses the same acceleration and waits for a whole section before playback. Use it if a busy GPU causes gaps or for whole-line leveling.
- **Classic** uses the 0.4 inference path. Select this if graph capture fails or you prefer its delivery. Each mode can interpret a prompt differently, even with the same seed.

Press **Warm up** once before a session. This silently generates a short line to prepare the model and graphs. Startup can take minutes. The app displays the first packet generation time and audio duration divided by render time for the last section. A figure above 1× means faster than playback. Timing excludes model loading, OCR, device latency and queued lines. **Stop** cancels pending speech and may discard an active worker. **Release GPU** stops Studio immediately. It also unloads after ten idle minutes. Switching between Classic and accelerated playback requires a fresh model load.

The automatic casting system rotates 16 vocal styles for each of the nine speakers, prioritizing unused combinations and suitable character registers. These are performance instructions, so the same actor may still sound similar. Earlier saved characters keep **Original** unless edited. The director considers short questions and gratitude in the context of the preceding sentence and can switch from fear to relief or a whisper to alarm. Choose a fixed mood to override this.

The dialogue director uses English phrase and punctuation cues and can carry an emotion into a short following sentence. It cannot see quest history or infer a character's intentions reliably. Studio supports natural, warm, urgent, hushed, sorrowful, resolute, joyful, curious, ominous, afraid, angry and relieved performances. A performance can sound different across GPUs and runtime versions. All controls are local.

## Build a cast

1. **Voices** — Enter a name, then press Enter or **Look up**. Pick a scene or type a line. Use the arrows to hear consecutive voices. Choose a role, voice category and character register, then **Suggest voice**. **Compare another** lets you try an alternative. **Save voice** stores your chosen profile, register and delivery for this character. The **Pace** and **Expression** sliders apply globally.
2. **Cast** — Search names or voices, filter saved choices, or look for **Shared** profiles. Select a row and **Edit or listen**. **Pin speaker** overrides other name sources for this session until cleared. Use this for a conversation where the game reports the wrong target. The **Forget** button on Voices releases the saved assignment. The next encounter will be cast again.
3. **In game** — For a visible name, use Ctrl+Shift+F6 on two corners of the name, excluding labels, portrait, title and quest text. This switches on name OCR. Turn it off to use the optional plugin instead. A pin has priority, then the selected name source, then the narrator. If you cannot see the name in a stable place, prefer the plugin or a pin.

New named speakers are saved automatically to local settings, including any player names or mistakes picked up from your selected area or target. If a name is wrong, forget it and adjust the area. Two characters with identical names share a profile. The optional lore guide links familiar aliases such as Strider and Aragorn and suggests voice categories from known names and role words. The choices are editorial guesses. Turn off alias linking in Cast to treat different names separately. Existing assignments are preserved. Manual saves can intentionally reuse a voice.

The automatic selector looks for unused profiles first, then considers recent voices, shared source voices, role and register. After a pool runs out, it favors less-used profiles. Unrestricted selection has 211 profiles. Voice category and British filters narrow that pool. Each blend averages two Kokoro style vectors before synthesis. Some combinations sound similar. They share the same underlying 28 English voices. No actor recordings are required.

### Standard direction

**Follow dialogue** uses sentence cues such as "hurry" or "farewell" and punctuation to change rate, level and pauses. It can misread tone. Choose **Natural** for steady delivery, or set a fixed tone. **Expression** at zero removes mood variation, while a character's register and the global pace still apply. For instruction-based neural acting, use the Acting tab.

### Optional target plugin

The **In game** tab offers an optional **Install name plugin** button. This copies two files to the VoiceNext subfolder of your LOTRO Documents plugin directory. Restart the game if necessary and type `/plugins load VoiceNext`. Select a character again. This plugin writes selected target names, including player names, to the local Script.log. There is no upload. The last reported target may differ from the speaker. After four minutes without a log update the app falls back to the narrator.

Use **Pronunciation** to enter one substitution per line, for example `Aelwyn = Ayl win`. These are spoken spellings. Check the result with **Play sample**. No automatic rewrite of the dialogue is performed.

## Help, privacy and removal

- Missing OCR language? Install the English (United States) OCR language capability in Windows language settings. Use the same Windows account and normal privileges for the game and companion.
- Empty or garbled text? Make sure the text is visible and unobstructed, increase its size and select the dialogue rectangle again. Windows OCR and game fonts can disagree.
- The voice model and installer tool are checked against pinned SHA-256 digests. If verification fails, stop and check for a newer build.
- The app checks the foreground process name before reading the game client or selected area. The captured pixels are processed in memory. No game memory or microphone access, automated game input, analytics, or external dialogue service is used. Other overlays visible over the area can be captured.
- The local folder contains settings, a pronunciation dictionary, any saved names, and speech WAVs with a target cache limit of 512 MiB. Others who can read the folder could listen to them. To clear audio, close the app and remove only its audio folder.
- To remove the app, close it and use Windows Installed apps or delete the extracted ZIP folder. The uninstaller leaves models, the runtime, settings and audio in place. To erase these, delete `%LOCALAPPDATA%\LOTRO Voice Next`. Remove the optional `VoiceNext` plugin folder under LOTRO's Documents/Plugins if you installed it. The game manages its own Script.log.
- For a bug report include your Windows version, UI scale, chosen voice, and steps to reproduce with invented dialogue. Omit personal paths, screenshots of private chat, logs, credentials and actual quest recordings.

## Development and attribution

Run `python -m unittest discover -v` in this folder for the logic suite. On a clean Windows machine, `Start LOTRO Voice.cmd --check` installs the same runtime, opens the interface hidden, tests Windows OCR on generated text and renders four original voice samples. This downloads the model into a separate test directory. The live game and speakers still need human testing. For the full audition library use `python gallery.py 0 1` followed by `python gallery.py assemble` with dependencies installed. This takes several minutes. The 0.3 workflow rendered the same set across four runners, checks signal levels, rates, duration, file counts and duplicates, and packages the listening page. Before publishing it transcribes just these original lines with a separate Parakeet recognizer. The test compares lowercase words with punctuation removed. A difference can originate in either model. Repeating the same comparison line makes the overall score optimistic for unfamiliar text. Review the Scene score separately. The [first transcription check](https://github.com/Kikoskia/LOTROVoice-Next/actions/runs/51769209789) matched 211/211 shared lines, 9/9 direction comparisons and 23/28 original scenes exactly. Compare the Captain, Baker, Sentry, Stable hand and Messenger clips by ear. One difference was the spelling of centre versus center. Word matching cannot judge emotion or naturalness. The recognizer is for developers only. It never runs in the companion.

To benchmark Studio, use the installed Studio Python to run `live_benchmark.py MODEL_FOLDER OUTPUT_FOLDER` from this directory. Choose the installed `studio-model` and an empty output folder. The script prints load time, render time and PyTorch peak memory, and generates the 30 Live audition takes. Windows CI tests the routing and cache with a simulated worker and verifies the installer. It does not have an NVIDIA test device.

This folder contains independently authored code under the [MIT license](LICENSE). The sibling legacy project and experimental voice-design prototype have separate histories and are excluded from the Windows ZIP. Credit to moveit124, ils94, and the LOTRO plugin community for pioneering this workflow. No game assets or game dialogue are included.

Third-party tools and data retain their own terms. The Windows packages include uv and its MIT notice. Optional model files and the other dependencies are downloaded separately. See [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) and [PyTorch](https://pytorch.org/). See [uv](https://github.com/astral-sh/uv), [Python](https://www.python.org/), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M), [PyWinRT](https://github.com/pywinrt/pywinrt), [NumPy](https://numpy.org/) and [Pillow](https://python-pillow.org/). Dependencies are listed in requirements.txt. Unofficial community project, unaffiliated with the game publisher and rights holders.
