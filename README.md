# LOTRO Voice Next

A free Windows companion that reads visible English quest dialogue aloud in *The Lord of the Rings Online*. Choose a cast, listen to different performances and keep the same voice when a character returns. Speech runs locally after setup. No paid API, subscription or previous LOTROVoice installation is needed.

**[Download the community preview](https://github.com/Kikoskia/LOTROVoice-Next/releases) · [Installation and keyboard guide](companion/README.md) · [MIT-licensed companion](companion/)**

## Hands-free quests in preview 0.7.0

For this development build, extract the source ZIP, open **companion** and run **Learn-LOTRO.cmd**. The title bar should show **0.7.0 preview**. Previous installed launchers still start their original copy.

The reader looks for the quest frame, separates the dialogue from the objective column and filters colored system instructions. Use **Learn → Diagnostics** to inspect the latest scan. Open **Shortcuts** to rebind or disable keys.

For normal startup open **Learn**, choose **Get quest index** for optional offline NPC matching, then **Read + learn**. Play with the English client in windowed or borderless mode. No rectangle selection is required. **Learn silently** collects layout examples without speaking. **Read only** leaves the training set untouched. The local classifier saves text-free diagrams, learns from matched quest panels and accepts optional corrections. The live counters distinguish verified layout saves from queued lines and playback starts. Press Ctrl+Shift+F5 to pause detection. [How it works, privacy and limits](companion/README.md#hands-free-quests).

## Listen to Studio

[Play the 107-second Live sampler](https://raw.githubusercontent.com/Kikoskia/LOTROVoice-Next/main/samples/LOTROVoice-Live.mp3) · [Track list and test notes](samples/)

The first six takes use the same words and voice. Listen for changes in breath, timing and emphasis, then skip to 1:18 for a whisper turning into an alarm or 1:26 to compare vocal styles. Some directions work better than others.

The **Acting** tab adds optional Qwen3-TTS CustomVoice on NVIDIA GPUs. Choose from nine speakers, direct the emotion and character, try another take and save your choice for that NPC. **Saved only** keeps faster Standard voices for everyone else. In **Studio Live**, install or upgrade the accelerator, check Studio output and press **Warm up**. The 0.5 desktop test on one RTX 5080 Laptop produced 47 seconds of audio in 30 seconds after warm-up. The median time to generate the first audio packet was 0.61 seconds. Performance during gameplay remains unverified. [Read the requirements](companion/README.md#studio-acting-on-nvidia-gpus).

## Explore the Standard voices

From the [0.3 listening room](https://github.com/Kikoskia/LOTROVoice-Next/releases/tag/v0.3.0-preview.1), try **LOTROVoice-12-scenes.wav**. For the full library, extract **LOTROVoice-Listening-Room.zip** and open **Listen.html**. Compare 28 original character scenes, nine deliveries by one speaker and a common line spoken by all 211 profiles. Pin one performance and switch between two recordings. The gallery works offline and includes 248 WAV files.

## Play with a consistent cast

Run **LOTROVoice-Next-Setup.exe** and open LOTRO Voice Next from Start, or extract **LOTROVoice-Next-Windows.zip** and launch **Start LOTRO Voice.cmd**. Approve setup and select **Download voices**. Existing users can reuse their model. See the [upgrade guide](companion/README.md#first-launch) before switching versions.

- Assign a recurring voice automatically from 28 English Kokoro voices and 183 two-voice blends. Each blend combines learned styles before speech synthesis. Similar profiles can sound alike.
- Pick a scene, adjust the pace, try a character register and save a performance. The Cast tab lets you find shared voices, change an assignment or pin a speaker.
- For the manual fallback, choose **Select text** and drag inside the preview, or mark opposite corners with Ctrl+Alt+Shift+D twice. Select an optional name area with Ctrl+Shift+F6 twice, or use the name plugin. Press Ctrl+Alt+Shift+R to read. Ctrl+Shift+F10 stops speech.
- Let punctuation and phrase cues shape pauses, speed and emphasis. The app preserves the wording apart from text cleanup and your pronunciation substitutions.

This unsigned preview supports Windows x64 with English OCR. The Windows checks exercise a clean installation, UI interactions, text recognition and Standard synthesis. GPU testing is separate. Live gameplay, audio-device compatibility, name accuracy, performance and subjective delivery still need listener testing.

### Contributors

The [companion](companion/) is the current Windows preview. To contribute, run its unit tests, use original text for samples, and describe your test environment in a pull request. Please keep private logs, quest recordings, personal settings, credentials and game assets out of contributions.

The [research prototype](next/) contains the experimental Qwen3-TTS design workflow and the earlier Kokoro implementation. Its 31 character descriptions are separate from the 211 English profiles in the Windows download. The root Python scripts belong to the historical project. Please use the companion launcher for the current preview.

### Credits and licensing

Thanks to [moveit124](https://github.com/moveit124/LOTROtoSpeech-moveit), ils94 and the LOTRO plugin community for the earlier narration tools. See the [upstream README](next/UPSTREAM-README.md). MIT applies only to the independently developed companion directory. Prior work, third-party software and model weights retain their respective terms.

This is an unofficial fan project. It is unaffiliated with Standing Stone Games or the game's rights holders.
