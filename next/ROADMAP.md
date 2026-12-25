# LOTRO Voice Next - development roadmap

Mission: make unvoiced quest dialogue feel like acted fantasy dialogue while respecting player accessibility, game performance, and the original work of the LOTRO creators and community.

## Milestone 1 - development preview
- [x] Deterministic character casting; manual per-NPC override.
- [x] Fast Kokoro backend; local cached synthesis.
- [x] Optional Qwen3-TTS design-then-clone backend using newly synthesized speaker references, not game recordings or actor samples.
- [x] Catalog of original archetypal profiles and separate batch preparation utility.
- [x] Backend-specific cache invalidation and atomic output.
- [x] Unit tests and CI workflow for pure software logic.
- [x] Separate bounded generation/playback queues, deduplication and epoch-based stop.
- [x] Capture display selected from foreground game window geometry; multi-monitor tests for geometry only.
- [ ] Install dependencies and verify GPU/CPU inference on Windows; compare with original LOTROVoice.
- [ ] In-game end-to-end tests, latency and memory profiling.

## Milestone 2 - production audio pipeline
- Verify the bounded work queue and stop behavior against real audio generation and gameplay; add cooperative inference cancellation if supported.
- Incremental playback while subsequent paragraphs generate; no abrupt truncation.
- Speaker persistence and profile editor, voice audition, pronunciation dictionaries.
- Distinct voice identities and style variants; tests for actor consistency.
- Context-aware expression from punctuation, dialogue type and quest context; validate emotion control by ear.
- Benchmark quality, synthesis time, first-audio latency, CPU/GPU consumption, gaming FPS and 1% lows.

## Milestone 3 - reliable game integration
- Compare safe plugin/log integration, OCR and user-authorized quest matching.
- Validate multiple monitors, display scaling, accessibility, and English quest coverage.
- Use conservative NPC matching; community metadata with provenance and license review.
- Respect new quest windows and stop/playback controls; no process injection, game memory reading, automation of gameplay or game-file modification.

## Milestone 4 - community release
- Standalone Windows installer with model download consent and transparent storage requirements.
- No API keys required by default; optional models separately installed.
- Local logs with opt-in redacted bug reports; no automatic telemetry or game dialogue upload.
- Maintain attribution, dependency and model license notices.
- User-submitted original voice profiles and accessibility feedback.
- Public pre-release only after audio, game, security and license validation.

## Release criteria
Correct speaker identity and text, no deadlocks or duplicated playback; consistent voice from one quest to the next; intelligible, natural speech with low latency. Validate actual performance on representative low-end and high-end hardware before publishing performance claims.
