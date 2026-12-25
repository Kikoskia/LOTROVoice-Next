"""Stable character casting and local Kokoro synthesis, no API key needed."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import os
import re
import tempfile
import threading
import unicodedata

# Curated, distinct speakers rather than pitch-shifted variants.
POOLS = {
    "male": ("bm_george", "bm_fable", "bm_lewis", "bm_daniel", "am_michael", "am_fenrir", "am_puck", "am_onyx"),
    "female": ("bf_emma", "bf_isabella", "bf_alice", "bf_lily", "af_heart", "af_bella", "af_sarah", "af_kore", "af_nova"),
    "unknown": ("bm_george", "bf_emma", "bm_fable", "bf_isabella"),
}
ROLES = {
    ("dwarf","male"): ("bm_lewis", "am_onyx", "bm_daniel"),
    ("dwarf","female"): ("bf_lily", "af_kore"),
    ("elf","male"): ("bm_george", "bm_fable"),
    ("elf","female"): ("bf_emma", "bf_isabella", "af_heart"),
    ("hobbit","male"): ("am_puck", "bm_fable"),
    ("hobbit","female"): ("bf_alice", "af_bella"),
    ("human","male"): POOLS["male"],
    ("human","female"): POOLS["female"],
}
VOICE_IDS = frozenset(v for pool in POOLS.values() for v in pool)
VERSION = "kokoro-82m-v1-casting-1"

def normalize(name):
    return " ".join(unicodedata.normalize("NFKC", str(name)).casefold().split())

def hash_value(s):
    return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:8], "big")

@dataclass(frozen=True)
class Casting:
    voice: str
    speed: float
    race: str

def cast(name, gender, overrides=None):
    name = normalize(name) or "unknown npc"
    gender = normalize(gender)
    if gender not in ("male", "female"):
        gender = "unknown"
    overrides = overrides or {}
    rule = overrides.get(name, {})
    if not isinstance(rule, dict):
        rule = {}
    race = normalize(rule.get("race", "unknown"))
    if race == "unknown":
        # Only infer when the NPC label itself explicitly says the race.
        match = re.search(r"\b(dwarf|elf|hobbit|human)\b", name)
        race = match.group(1) if match else "unknown"
    g = normalize(rule.get("gender", gender))
    gender = g if g in POOLS else gender
    choice = ROLES.get((race, gender), POOLS[gender])
    voice = rule.get("voice") or choice[hash_value(name + "|" + gender + "|" + race) % len(choice)]
    if voice not in VOICE_IDS:
        raise ValueError("Unknown Kokoro voice: " + str(voice))
    speed = round(0.94 + (hash_value(name + "|speed") % 9) / 100, 2)
    if race == "dwarf":
        speed = min(speed, .97)
    speed = float(rule.get("speed", speed))
    if not .85 <= speed <= 1.15:
        raise ValueError("Voice speed must be 0.85-1.15")
    return Casting(voice, speed, race)

def cache_id(text, casting):
    blob = json.dumps([VERSION, text, casting.voice, casting.speed], ensure_ascii=False, separators=(",",":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()

def spoken_text(text):
    # Preserve the actual words. Normalize line breaks and OCR whitespace only.
    return "\n\n".join(" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip())

class VoiceEngine:
    def __init__(self, root):
        self.root = Path(root)
        self.cache = self.root / "audio"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.overrides_file = self.root / "voice_overrides.json"
        if not self.overrides_file.exists():
            self.overrides_file.write_text("{}\n", encoding="utf-8")
        self.pipelines = {}
        self.lock = threading.Lock()
        self.device = os.getenv("LOTRO_NEURAL_DEVICE", "cpu")
        self.backend = os.getenv("LOTRO_NEURAL_BACKEND", "kokoro").strip().lower()
        if self.backend not in {"kokoro", "qwen"}:
            raise ValueError("LOTRO_NEURAL_BACKEND must be kokoro or qwen")
        self.qwen = None

    def overrides(self):
        data = json.loads(self.overrides_file.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("voice_overrides.json must contain an object")
        return {normalize(k): v for k,v in data.items()}

    def pipeline(self, lang):
        if lang not in self.pipelines:
            from kokoro import KPipeline
            self.pipelines[lang] = KPipeline(lang_code=lang, device=self.device, repo_id="hexgrad/Kokoro-82M")
        return self.pipelines[lang]

    def render(self, name, gender, text):
        text = spoken_text(text)
        if not text:
            raise ValueError("No text to speak")
        if self.backend == "qwen":
            return self.render_qwen(name, gender, text)
        return self.render_kokoro(name, gender, text)

    def render_qwen(self, name, gender, text):
        from casting_catalog import choose_profile
        from qwen_backend import QwenBackend, CLONE_MODEL
        profile = choose_profile(name, gender, self.overrides())
        with self.lock:
            if self.qwen is None:
                self.qwen = QwenBackend(self.root, self.device)
            reference = self.qwen.prepare_reference(profile)
            digest = hashlib.sha256(reference.read_bytes()).hexdigest()
            key = hashlib.sha256(json.dumps(
                ["qwen-v1", CLONE_MODEL, digest, text, "English"],
                ensure_ascii=False).encode()).hexdigest()
            output = self.cache / (key + ".wav")
            if not output.exists() or output.stat().st_size <= 44:
                self.qwen.render(profile, text, output, reference)
            print(f"[Qwen] {name}: {profile.id}")
            return output

    def render_kokoro(self, name, gender, text):
        import numpy as np
        import soundfile as sf
        casting = cast(name, gender, self.overrides())
        key = cache_id(text, casting)
        output = self.cache / (key + ".wav")
        with self.lock:
            if output.exists() and output.stat().st_size > 44:
                return output
            pipeline = self.pipeline(casting.voice[0])
            pieces = []
            for _, _, audio in pipeline(text, voice=casting.voice, speed=casting.speed):
                if audio is not None:
                    pieces.append(np.asarray(audio, dtype=np.float32).reshape(-1))
                    pieces.append(np.zeros(2400, dtype=np.float32))
            if not pieces:
                raise RuntimeError("Model did not return speech")
            audio = np.concatenate(pieces[:-1])
            if not audio.size or not np.isfinite(audio).all():
                raise RuntimeError("Invalid audio generated")
            peak = float(np.max(np.abs(audio)))
            if peak > .95:
                audio = audio * (.95 / peak)
            fd, tmp = tempfile.mkstemp(suffix=".wav", dir=self.cache)
            os.close(fd)
            try:
                sf.write(tmp, audio, 24000, subtype="PCM_16")
                os.replace(tmp, output)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
        print(f"[Neural] {name}: {casting.voice}, speed {casting.speed}")
        return output
