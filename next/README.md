# LOTRO Voice Next

An experimental community-driven modernization of LOTRO Voice, an unofficial quest narration companion for *The Lord of the Rings Online*.

The objective is original, expressive, consistent voice acting for unvoiced NPC dialogue, with local neural audio generation and an emphasis on accessibility and immersion.

## Development preview - not a stable release

- **Kokoro:** lightweight neural voices for CPU-first narration.
- **Qwen3-TTS:** optional GPU-oriented quality mode using original text-designed archetypes. Each synthetic reference is stored locally and reused to preserve speaker identity.
- **Voice profiles:** deterministic per-name selection with configurable ancestry/role, gender and explicit overrides.
- **Privacy:** speech models run locally after installation; no automatic quest text or recording uploads.
- **Integration:** existing screen capture and NPC-name plugin/log workflow. No game memory scanning or automated gameplay.
- **Responsiveness:** OCR and neural generation run independently; bounded queues and stop invalidation prevent stale dialogue from playing. Capture selects the monitor with greatest overlap with the foreground game window.

Both backends are implemented as prototypes. The model weights and actual inference, live game integration, performance, and voice quality have not been validated yet.

## Installation for development
Requires Python 3.11/3.12, an existing LOTROVoice installation and its plugin, and Tesseract OCR. Copying assets at setup is intentional: do not publish installed game assets, caches, credentials or private configuration.

1. Run Setup-Neural.ps1 from a user-writable directory.
2. For Kokoro, run Preview-Voices.cmd and Launch-Neural.cmd.
3. Optional Qwen quality backend: run Setup-Neural.ps1 -Cuda -Qwen, then Prepare-Qwen-Voices.cmd to generate the reference catalog. Use Launch-Neural.cmd qwen. Model downloads and reference generation may take substantial time and disk space. Actual VRAM requirements/compatibility are untested.
4. Override a specific NPC in NeuralData/voice_overrides.json:

```json
{
  "Example woodland guard": {
    "race": "elf",
    "gender": "male",
    "profile": "elf.male.woodland_guard"
  }
}
```

Run Prepare-Qwen-Voices.cmd --list for profile IDs. The same override can optionally specify a Kokoro voice ID and speed.

## Quality and performance evaluation

After installing the optional dependencies, run from the `next` directory:

```powershell
.\.venv\Scripts\python.exe benchmark_voices.py --backend kokoro --device cpu
.\.venv\Scripts\python.exe benchmark_voices.py --backend qwen --device cuda
```

Each run writes original sample audio and a JSON report containing first-run, warmed, and cached synthesis times, audio durations and real-time factors. Qwen's first run may include reference creation and model swapping; GPU memory is reported as PyTorch peak allocated memory, not total system VRAM. Listen to the samples and compare with in-game FPS measurements before choosing a production default.

## Credits and rights
The parent project is [moveit124/LOTROtoSpeech-moveit](https://github.com/moveit124/LOTROtoSpeech-moveit), described by its author as open to modification, and originally based on [ils94/LOTROToSpeech](https://github.com/ils94/LOTROToSpeech). Preserve prior attribution and history. The parent repository does not display a formal SPDX license; review all inherited code and asset permissions before distributable releases. No blanket license claim is made over inherited material.

See [Kokoro](https://github.com/hexgrad/kokoro) and [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) for their respective software and model terms. The new archetypes are original descriptions, not attempts to reproduce identifiable actors or existing game voice performances. Game names and references are descriptive; this is an unofficial fan project and is not affiliated with the game publisher or rights holders.

See ROADMAP.md for release criteria.
