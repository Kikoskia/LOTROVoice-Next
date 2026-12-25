# LOTRO Voice Neural - experimental personal-use fork

This is a separate source build, not an update to the installed EXE. Based on moveit124's public LOTRO Voice source (https://github.com/moveit124/LOTROtoSpeech-moveit), whose README explicitly permits modification. Original LOTROToSpeech by ils94. The original program, plugin, and saved audio remain untouched. The existing game plugin must be installed and loaded. The asset files are pulled only from the already-installed copy during setup.

## What changed
- Kokoro-82M local neural TTS replaces Edge and Google TTS. 17 curated male/female English voice IDs, plus a neutral fallback pool; stable hash-based casting by NPC name, gender, and optional race. No random extreme pitches or loudness shifts.
- Restrained speed changes, paragraph-aware text normalization, no invented words or actor imitation.
- Per-NPC override file, including explicit race and speed. The shipped NPC database only reliably identifies gender; race is not generally known.
- Cache includes model/version, voice, speed and text. Old MP3s are not reused.
- Retains quest-window detection, existing NPC log interface, tray controls, optional popup and book-only filter. Narration detection runs when the LOTRO game window is in front. Existing screenshot template logic may need adjustment for display scaling; the new geometry selector chooses the monitor containing most of the foreground game window; live multi-monitor testing is pending.
- New original sample lines, offline casting unit tests. No network API calls during speech after model and voice weights download.

## Setup
1. Install official 64-bit Python 3.11 (with the launcher) if needed. Install Tesseract OCR and a standalone Python environment for normal use. The code has passed local logic tests; model installation and inference still need validation.
2. Extract this folder to a user-writable location. Open PowerShell in the folder; run `powershell -NoProfile -ExecutionPolicy Bypass -File .\Setup-Neural.ps1`. This uses a project-local venv and downloads packages. If phonemization fails, install eSpeak NG from its official release and ensure it is discoverable.
3. Run `Preview-Voices.cmd` to download the model and audition five original fantasy character samples. Cache/model download can take time. CPU mode is the default to avoid GPU/game contention.
4. Exit the old LOTROVoice tray app; do not uninstall it. Launch `Launch-Neural.cmd`, then open a quest in LOTRO. Ctrl+Alt+Space toggles pause; Ctrl+Tab stops and clears queued playback. Exit from tray.
5. For optional GPU mode, run Setup-Neural.ps1 with -Cuda (CUDA 12.8 PyTorch wheel), then run Launch-Neural.cmd gpu. Verify CUDA first. Kokoro is lightweight and CPU mode may be preferable while gaming.
6. To roll back, exit the neural app and open the original application.

After initial launch edit NeuralData/voice_overrides.json, e.g.
```json
{
  "Example NPC name": {"gender":"male","race":"dwarf","voice":"bm_lewis","speed":0.94}
}
```
Changes are read before synthesis. Supported voice IDs are declared in neural_voices.py. Quest dialogue language is currently English only. NPC recognition depends on the game's existing Script.log and can be stale or missing; unknown names are handled with fallback casting. Race mappings are heuristics, not a complete NPC database. In-game/inference testing is pending; the code was assembled from a public snapshot and the original install was not modified. Quality and latency must be evaluated on the actual game.



