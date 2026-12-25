"""Offline Qwen inference worker. The UI owns its lifetime and the file cache."""
import os
import json
import sys
import time
import wave
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                  HF_HUB_DISABLE_TELEMETRY='1', TOKENIZERS_PARALLELISM='false')


class Actor:
    def __init__(self, folder):
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError('Studio requires a CUDA-capable NVIDIA GPU and current driver.')
        free, total = torch.cuda.mem_get_info()
        if free < 5.5*1024**3:
            raise RuntimeError('Studio needs more free GPU memory. Lower game textures or choose Standard.')
        from qwen_tts import Qwen3TTSModel
        self.model = Qwen3TTSModel.from_pretrained(
            str(folder), device_map='cuda:0', local_files_only=True,
            dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16,
            attn_implementation='sdpa')
        self.speakers = {s.lower() for s in self.model.get_supported_speakers()}

    def render(self, job, target):
        import numpy as np
        import torch
        from voice import master
        if job['actor'].lower() not in self.speakers:
            raise ValueError('Unknown Studio speaker')
        torch.manual_seed(job['seed'])
        start = time.perf_counter()
        limit = min(720, 60+len(job['text'])*2)
        with torch.inference_mode():
            waves, rate = self.model.generate_custom_voice(
                text=job['text'], speaker=job['actor'], language='English',
                instruct=job['instruction'], max_new_tokens=limit,
                temperature=.78, top_k=40, top_p=.93, repetition_penalty=1.06)
        raw = np.asarray(waves[0],dtype=np.float32).reshape(-1)
        if rate != 24000 or len(raw) < rate*.2 or len(raw)/rate > limit/12-.08:
            raise ValueError('Studio produced an incomplete take. Try a shorter line.')
        x = master(raw, rate, job['level'], job['gap'])
        with wave.open(str(target),'wb') as out:
            out.setparams((1,2,rate,0,'NONE',''))
            out.writeframes((x*32767).astype('<i2').tobytes())
        return dict(seconds=round(len(x)/rate,3), render=round(time.perf_counter()-start,3),
                    peak_mib=round(torch.cuda.max_memory_allocated()/2**20))


def main():
    channel = sys.stdout
    sys.stdout = sys.stderr
    def reply(data):
        print(json.dumps(data),file=channel,flush=True)
    try:
        actor = Actor(Path(sys.argv[1]))
        reply({'ready': sorted(actor.speakers)})
        if '--check' in sys.argv:
            return
        for line in sys.stdin:
            job = json.loads(line)
            reply(actor.render(job, Path(job['output'])))
    except Exception as exc:
        reply({'error':type(exc).__name__+' '+str(exc)[:350]})
        if '--check' in sys.argv:
            raise
        sys.exit(1)


if __name__=='__main__':
    main()
