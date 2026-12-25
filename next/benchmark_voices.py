"""Measure actual local synthesis and cache performance with original prose."""
import argparse
import json
import os
from pathlib import Path
from time import perf_counter
import tempfile
import wave
from neural_voices import VoiceEngine

LINES = (
    "The lantern is still burning. If you wish to rest, there is a place beside the fire. Tomorrow will bring its own troubles.",
    "Wait! Something moved beyond the bridge. Stay close to me, and we will cross together when the road is clear.",
    "I am glad you came. We had scarcely enough grain for the winter, but a little kindness has carried us through.",
)


def duration(path):
    with wave.open(str(path), "rb") as recording:
        return recording.getnframes() / recording.getframerate()


def measure(engine, line):
    start = perf_counter()
    path = engine.render("Woodland Guard", "female", line)
    elapsed = perf_counter() - start
    seconds = duration(path)
    return path, {
        "synthesis_seconds": round(elapsed, 4),
        "audio_seconds": round(seconds, 4),
        "real_time_factor": round(elapsed / seconds, 4),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["kokoro", "qwen"], required=True)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--output", type=Path, default=Path("NeuralData/benchmarks"))
    args = parser.parse_args()
    os.environ["LOTRO_NEURAL_BACKEND"] = args.backend
    os.environ["LOTRO_NEURAL_DEVICE"] = args.device
    args.output.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix=args.backend + "-", dir=args.output))
    engine = VoiceEngine(root)
    engine.overrides_file.write_text(json.dumps({
        "woodland guard": {"race":"elf", "gender":"female",
            "voice":"bf_emma", "profile":"elf.female.grove_keeper", "speed":.98}
    }), encoding="utf-8")
    results = {"backend": args.backend, "device": args.device,
               "environment_note": "Cold includes model loading and possible downloads/reference design. Warm includes new text with the loaded engine.", "runs": []}
    for i, line in enumerate(LINES):
        path, data = measure(engine, line)
        results["runs"].append({"type": "cold" if i == 0 else "warm",
                               "file": path.name, **data})
    path, data = measure(engine, LINES[0])
    results["runs"].append({"type": "cache_hit", "file": path.name, **data})
    if args.device == "cuda":
        try:
            import torch
            results["torch_peak_allocated_mib"] = round(torch.cuda.max_memory_allocated() / (1024**2), 1)
        except (ImportError, RuntimeError):
            pass
    report = root / "results.json"
    report.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
    print("Saved audio and timings:", report)


if __name__ == "__main__":
    main()
