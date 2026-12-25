"""Generate original synthetic reference voices ahead of gameplay."""
import argparse
from pathlib import Path
from casting_catalog import CATALOG
from qwen_backend import QwenBackend

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    parser.add_argument("--lineage", choices=["dwarf", "elf", "hobbit", "human", "orc", "unknown"])
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    profiles = [p for p in CATALOG.values() if not args.lineage or p.lineage == args.lineage]
    if args.list:
        for p in profiles:
            print(p.id, "-", p.description)
        return
    QwenBackend(Path("NeuralData"), args.device).prepare_catalog(profiles)

if __name__ == "__main__":
    main()
