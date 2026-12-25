"""Optional Qwen3-TTS voice design + persistent synthetic speaker references.

No game audio, actor samples, or third-party voice recordings are used. Models
are downloaded from their official model repositories only when enabled.
"""
from pathlib import Path
import hashlib
import json
import os
import tempfile
import gc
from collections import OrderedDict

REFERENCE_TEXT = (
    "The morning is clear, and the road lies ahead. "
    "We have much to discuss, but there is no need to hurry. "
    "Come, sit beside the fire and tell me what you have seen."
)
DESIGN_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
CLONE_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
REFERENCE_VERSION = "original-reference-v1"


def reference_key(profile):
    values = [REFERENCE_VERSION, DESIGN_MODEL, profile.id,
              profile.description, REFERENCE_TEXT]
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


def write_wave(path, audio, sample_rate):
    import numpy as np
    import soundfile as sf
    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    if not samples.size or not np.isfinite(samples).all() or sample_rate < 8000:
        raise ValueError("Speech model returned invalid audio")
    peak = float(np.max(np.abs(samples)))
    if peak <= 1e-5:
        raise ValueError("Speech model returned silence")
    if peak > .95:
        samples *= .95 / peak
    fd, temp = tempfile.mkstemp(suffix=".wav", dir=path.parent)
    os.close(fd)
    try:
        sf.write(temp, samples, sample_rate, subtype="PCM_16")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


class QwenBackend:
    def __init__(self, root, device="cuda"):
        self.root = Path(root) / "designed_references"
        self.root.mkdir(parents=True, exist_ok=True)
        self.device = device
        self.model = None
        self.model_id = None
        self.prompts = OrderedDict()

    def unload(self):
        self.prompts.clear()
        self.model = None
        self.model_id = None
        gc.collect()
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def get_model(self, model_id):
        if self.model_id == model_id:
            return self.model
        self.unload()
        import torch
        from qwen_tts import Qwen3TTSModel
        if self.device.startswith("cuda") and not torch.cuda.is_available():
            raise RuntimeError("CUDA unavailable; install a compatible PyTorch wheel or switch backend.")
        dtype = torch.bfloat16 if self.device.startswith("cuda") else torch.float32
        self.model = Qwen3TTSModel.from_pretrained(
            model_id, device_map=self.device, dtype=dtype,
            attn_implementation="sdpa",
        )
        self.model_id = model_id
        return self.model

    def prepare_reference(self, profile):
        path = self.root / (reference_key(profile) + ".wav")
        if path.exists() and path.stat().st_size > 44:
            return path
        model = self.get_model(DESIGN_MODEL)
        waves, rate = model.generate_voice_design(
            text=REFERENCE_TEXT, language="English",
            instruct=profile.description + " Natural spoken dialogue, not song. Clean studio recording.",
        )
        write_wave(path, waves[0], rate)
        return path

    def prepare_catalog(self, profiles):
        # Batch preparation keeps only the design model on the GPU. Later
        # playback loads the base model once, greatly reducing model swaps.
        for profile in profiles:
            print("Preparing original voice:", profile.id, flush=True)
            self.prepare_reference(profile)
        self.unload()

    def render(self, profile, text, output, reference=None):
        ref = reference or self.prepare_reference(profile)
        model = self.get_model(CLONE_MODEL)
        key = hashlib.sha256(ref.read_bytes()).hexdigest()
        if key not in self.prompts:
            self.prompts[key] = model.create_voice_clone_prompt(
                ref_audio=str(ref), ref_text=REFERENCE_TEXT, x_vector_only_mode=False
            )
            if len(self.prompts) > 12:
                self.prompts.popitem(last=False)
        else:
            self.prompts.move_to_end(key)
        waves, rate = model.generate_voice_clone(
            text=text, language="English",
            voice_clone_prompt=self.prompts[key],
        )
        write_wave(output, waves[0], rate)
