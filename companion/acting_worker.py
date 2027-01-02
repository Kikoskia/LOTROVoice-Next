"""Offline 24 kHz speech worker. Each process owns one model and one GPU."""
import base64
import json
import os
from pathlib import Path
import queue
import sys
import threading
import time
import wave

os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                  HF_HUB_DISABLE_TELEMETRY='1', TOKENIZERS_PARALLELISM='false')

RATE = 24000


class Stopped(Exception):
    pass


class LiveMaster:
    """Set gain once per take. Never normalize, trim or fade internal boundaries."""
    def __init__(self, level):
        self.level = level
        self.gain = None
        self.tail = None

    def push(self, raw, final=False):
        import numpy as np
        x = np.asarray(raw,dtype=np.float32).reshape(-1).copy()
        if self.tail is not None:
            x = np.concatenate((self.tail,x))
        if not np.isfinite(x).all():
            raise ValueError('Invalid audio data')
        fade = RATE//200
        if self.gain is None:
            peak = float(np.max(np.abs(x),initial=0.))
            if peak < .003 or len(x)<480:
                if final:
                    raise ValueError('No usable Studio speech')
                self.tail = x[-RATE//10:]
                return b''
            start = np.flatnonzero(abs(x)>peak*.006)[0]
            x = x[max(0,start-1080):]
            frames = x[:len(x)//480*480].reshape(-1,480)
            energy = np.mean(frames**2,axis=1)
            voiced = energy[energy>energy.max()*.003]
            rms = np.sqrt(voiced.mean()) if voiced.size else .1
            self.gain = min(2.4,.152*self.level/max(rms,.0001))
            x[:fade] *= np.linspace(0,1,fade)
        if final:
            n = min(len(x),fade)
            if n:
                x[-n:] *= np.linspace(1,0,n)
        else:
            self.tail = x[-fade:].copy()
            x = x[:-fade]
        x *= self.gain
        hot = np.abs(x)>.71
        x[hot] = np.sign(x[hot])*(.71+.23*np.tanh((np.abs(x[hot])-.71)/.23))
        return (x*32767).astype('<i2').tobytes()


class Actor:
    def __init__(self, folder, accelerated=False):
        import torch
        if not torch.cuda.is_available():
            raise RuntimeError('Studio requires a CUDA-capable NVIDIA GPU and current driver.')
        if torch.cuda.mem_get_info()[0] < 5.5*1024**3:
            raise RuntimeError('Studio needs more free GPU memory. Lower game textures or choose Standard.')
        self.accelerated = accelerated
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        options = dict(local_files_only=True,dtype=dtype,attn_implementation='sdpa')
        if accelerated:
            from faster_qwen3_tts import FasterQwen3TTS
            self.model = FasterQwen3TTS.from_pretrained(
                str(folder),device='cuda:0',max_seq_len=1024,**options)
            base = self.model.model
        else:
            from qwen_tts import Qwen3TTSModel
            base = self.model = Qwen3TTSModel.from_pretrained(
                str(folder),device_map='cuda:0',**options)
        self.speakers = {s.lower() for s in base.get_supported_speakers()}

    def render(self, job, target, send=None, stopped=lambda: False):
        import numpy as np
        import torch
        from voice import master
        if job['actor'].lower() not in self.speakers:
            raise ValueError('Unknown Studio speaker')
        torch.manual_seed(job['seed'])
        start = time.perf_counter()
        limit = min(600,60+len(job['text'])*2)
        options = dict(text=job['text'],speaker=job['actor'],language='English',
                       instruct=job['instruction'],max_new_tokens=limit,
                       temperature=.78,top_k=40,top_p=.93,repetition_penalty=1.06)
        first = None
        incomplete = False
        if self.accelerated and job.get('engine')=='Live':
            mixer = LiveMaster(job['level'])
            chunks = []
            count = 0
            for raw,rate,_ in self.model.generate_custom_voice_streaming(**options,chunk_size=10):
                if rate!=RATE:
                    raise ValueError('Unexpected sample rate')
                if stopped():
                    raise Stopped()
                count += len(raw)
                packet = mixer.push(raw)
                if not packet:
                    continue
                chunks.append(packet)
                if first is None:
                    first = time.perf_counter()-start
                if send:
                    send(packet)
            if count<RATE*.2:
                raise ValueError('No usable Studio speech')
            incomplete = count/RATE>limit/12.5-.04
            tail = mixer.push([],final=True)+bytes(48*job['gap'])
            if send:
                send(tail)
            pcm = b''.join(chunks)+tail
        else:
            with torch.inference_mode():
                waves,rate = self.model.generate_custom_voice(**options)
            raw = np.asarray(waves[0],dtype=np.float32).reshape(-1)
            if rate!=RATE or len(raw)<rate*.2:
                raise ValueError('No usable Studio speech')
            incomplete = len(raw)/rate>limit/12.5-.04
            x = master(raw,rate,job['level'],job['gap'])
            pcm = (x*32767).astype('<i2').tobytes()
        if target:
            with wave.open(str(target),'wb') as out:
                out.setparams((1,2,RATE,0,'NONE',''))
                out.writeframes(pcm)
        elapsed = time.perf_counter()-start
        return dict(incomplete=incomplete,seconds=round(len(pcm)/(2*RATE),3),render=round(elapsed,3),
                    first=round(first or elapsed,3),peak_mib=round(torch.cuda.max_memory_allocated()/2**20))


def incoming(stream=0):
    """Lines from the parent process, without ever waiting inside a read.

    Windows locks the input while a read is pending, and loading a library that
    looks at it then waits forever. So look first and read only what has arrived.
    """
    if sys.platform != 'win32':
        yield from sys.stdin
        return
    import ctypes
    import msvcrt
    peek = ctypes.WinDLL('kernel32').PeekNamedPipe
    peek.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, *[ctypes.c_void_p]*3]
    handle, ready, held = msvcrt.get_osfhandle(stream), ctypes.c_uint32(), b''
    while peek(handle, None, 0, None, ctypes.byref(ready), None):
        if not ready.value:
            time.sleep(.008)
            continue
        *lines, held = (held+os.read(stream, ready.value)).split(b'\n')
        for line in lines:
            if line.strip():
                yield line.decode('utf-8')


def serve(actor, lines, reply):
    """Answer one job at a time. A cancel or a bad line never ends the process."""
    jobs = queue.Queue()
    cancelled = set()
    def read():
        for line in lines:
            message = json.loads(line)
            if 'cancel' in message:
                cancelled.add(message['cancel'])
            else:
                jobs.put(message)
        jobs.put(None)
    threading.Thread(target=read,daemon=True).start()
    while (job := jobs.get()) is not None:
        serial = job.get('id')
        def send(packet):
            reply({'id':serial,'pcm':base64.b64encode(packet).decode('ascii')})
        def stopped():
            return serial in cancelled
        try:
            if stopped():
                raise Stopped()
            if job.get('prime'):
                result = actor.render(dict(text='Good morning.',actor='Ryan',instruction='Speak calmly.',
                                           level=1.,gap=0,seed=123,engine=job['engine']),None)
            else:
                result = actor.render(job,Path(job['output']),send,stopped)
            reply(dict(result,id=serial))
        except Stopped:
            reply({'id':serial,'stopped':True})
        except Exception as exc:
            fatal = type(exc).__name__ in ('OutOfMemoryError','AcceleratorError')
            reply({'id':serial,'error':type(exc).__name__+' '+str(exc)[:350],'fatal':fatal})
            if fatal:
                raise
        cancelled.discard(serial)


def main():
    channel = sys.stdout
    sys.stdout = sys.stderr
    def reply(data):
        print(json.dumps(data),file=channel,flush=True)
    priority = 'normal'
    try:
        from priority import graphics, steady
        steady()
        priority = graphics()
    except (OSError,AttributeError):
        pass
    try:
        actor = Actor(Path(sys.argv[1]),'--fast' in sys.argv)
        reply({'ready':sorted(actor.speakers),'priority':priority})
    except Exception as exc:
        reply({'error':type(exc).__name__+' '+str(exc)[:350],'fatal':True})
        if '--check' in sys.argv:
            raise
        sys.exit(1)
    if '--check' not in sys.argv:
        serve(actor,incoming(),reply)


if __name__=='__main__':
    main()
