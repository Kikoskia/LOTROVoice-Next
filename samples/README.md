# Studio Live • 0.5

[Listen to the 107-second MP3](https://raw.githubusercontent.com/Kikoskia/LOTROVoice-Next/main/samples/LOTROVoice-Live.mp3) · [Scripts and benchmark](../companion/live_benchmark.py) · [Earlier comparison](LOTROVoice-Studio.mp3)

All 30 performances use original lines, synthetic speakers and local inference. The MP3 has a small reduction in gain for encoding. The two performances of each changing scene play consecutively. The other takes have half-second gaps. Each label describes the requested direction. You may hear a different effect.

| Start | What to listen for |
|---|---|
| 0:00 | Ryan repeats “I thought I had lost you.” Natural at 0:00, relieved at 0:02, angry at 0:06, hushed at 0:08, sorrowful at 0:12 and joyful at 0:15. |
| 0:18 | Aiden as a Ranger, Serena as an Elf, Uncle_Fu as a Dwarf and Vivian as a Hobbit. |
| 0:34 | Dylan as a Rider, Sohee as a worried town resident, Eric as a Wizard, Ono_Anna as a Hobbit, Aiden as an Orc and Ryan as an Elf. |
| 0:55 | Ryan gives the same warning as a watchful guide, a grieving traveller and a commander. |
| 1:09 | Vivian delivers the same greeting with warmth, relief and sadness. |
| 1:18 | Aiden changes from a hushed warning to an urgent command. |
| 1:22 | Serena moves from fear to relief. |
| 1:26 | Same words, Ryan, Human, Natural, same seed. Compare Worn, Silver and Brass. |
| 1:38 | Aiden gives a longer whispered warning. Listen for continuity across audio packets. |

### Measurement notes

The first 16 lines use the 0.4 scripts. After one warm-up, Studio Live generated 46.99 seconds of audio in 29.93 seconds on an RTX 5080 Laptop GPU. Median first packet generation was 0.607 seconds, ranging from 0.549 to 0.750 seconds. The median whole-take render took 1.82 seconds. Initial load plus graph preparation took about 57 seconds in this run. The same 1.7B weights, bfloat16 precision and 24 kHz sample rate were retained. The sampling and decoding implementations differ, so the takes are not identical.

The remaining 14 sections went through the desktop worker with the same GPU. For a separate hidden Windows app test, a simulated quest triggered a saved character via a name alias. The first audio reached the playback routine in 0.55 seconds after warm-up and cached replay in 0.010 seconds. Windows audio was tested with silent output. These times exclude game capture, OCR and speaker latency. The GPU benchmarks used PyTorch 2.10 with CUDA 13.0. The installer uses PyTorch 2.10 with CUDA 12.8. Windows CI has no GPU. Live LOTRO performance depends on available GPU resources and is still unverified.

The offline Parakeet CTC recognizer matched 27/30 sections exactly after punctuation and case normalization, including 15/16 of the original comparisons. Check “You found” at 0:30, “a place” at 1:09 and “feared” at 1:22. Both generation and recognition can introduce differences. These small comparisons cannot establish equal naturalness or reliably estimate accuracy across game dialogue.

---

# Studio audition

[Play the full MP3](https://raw.githubusercontent.com/Kikoskia/LOTROVoice-Next/main/samples/LOTROVoice-Studio.mp3) · [Source lines and benchmark](../companion/studio_benchmark.py)

These are synthetic performances of original lines. No LOTRO recordings, player dialogue, microphone input or imitations of specific actors were used. Each label describes the requested performance. Listen for whether a change in emotion is convincing, whether the person still sounds like the same speaker and whether the words are clear.

## One voice, six directions

Ryan says “I thought I had lost you.” The text, actor, role and random seed stay fixed. The instruction changes the neural performance. The companion also adjusts level and trailing space.

| Start | Direction |
|---|---|
| 0.00 s | Natural |
| 2.49 s | Relieved |
| 5.22 s | Angry |
| 7.87 s | Hushed |
| 11.21 s | Sorrowful |
| 13.52 s | Joyful |

## Ten scenes

| Start | Speaker | Role | Direction |
|---|---|---|---|
| 16.47 s | Aiden | Ranger | Hushed |
| 20.29 s | Serena | Elf | Sorrowful |
| 24.18 s | Uncle_Fu | Dwarf | Resolute |
| 29.27 s | Vivian | Hobbit | Joyful |
| 33.82 s | Dylan | Rider | Urgent |
| 37.05 s | Sohee | Human | Afraid |
| 40.33 s | Eric | Wizard | Ominous |
| 46.28 s | Ono_Anna | Hobbit | Warm |
| 50.29 s | Aiden | Orc | Angry |
| 53.26 s | Ryan | Elf | Curious |

## What we measured

The 16 first takes were generated locally with Qwen3-TTS CustomVoice 1.7B, PyTorch 2.10 and the Windows NVIDIA SDPA backend. The sampler includes all 16, in order, with half-second gaps and a small level reduction before MP3 encoding. Audio is mono at 24 kHz.

An offline Parakeet CTC transcription matched 14 of the 16 source lines after removing punctuation and case. Listen to “remember” at 20.29 s and “You found” at 29.27 s. The recognizer returned “rememember” and “You've found” respectively. Either system can make mistakes. Six clips repeat one sentence, so this is a small test of word accuracy. Emotional delivery and accent still need human judgment.

On one RTX 5080 Laptop GPU under load, the benchmark took 104 seconds to load and 130 seconds to generate the first line. The other 15 generated 47.8 seconds of audio in 368.5 seconds with a median of 27 seconds per take. Peak PyTorch allocation was 4,150 MiB. In a separate test through the desktop worker with CUDA 12.8, a three-second line took 88 seconds including startup, then the cache returned the file in 11 milliseconds before playback. Timing varies with drivers, hardware and concurrent use. These are desktop measurements without a live game.

The test used the [pinned model](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice/tree/0c0e3051f131929182e2c023b9537f8b1c68adfe). To reproduce the test, see the [companion guide](../companion/README.md#development-and-attribution).
