"""Install the optional directing engine in a separate, per-user runtime."""
from pathlib import Path
import os
import subprocess
import sys

from acting_assets import install
from studio import studio_python, HERE

WHEELS = [f'https://download.pytorch.org/whl/cu128/{pkg}-2.10.0%2Bcu128-cp312-cp312-win_amd64.whl'
          for pkg in ('torch','torchaudio')]


def setup(root):
    uv = HERE/'uv.exe'
    if not uv.exists():
        uv = root/'tools'/'uv.exe'
    if not uv.is_file():
        raise RuntimeError('Use the Windows installer or extract the full release ZIP.')
    python = studio_python(root)
    folder = python.parent.parent
    marker = folder/'verified'
    live = folder/'live-050'
    upgrade = marker.exists() and python.is_file() and not live.exists()
    live.unlink(missing_ok=True)
    def run(*args):
        subprocess.run(list(map(str,args)),check=True)
    print('Studio 1/4 · Setting up the separate Python environment')
    if not python.is_file():
        run(uv,'--no-config','venv','--python',sys._base_executable,folder)
    pip = [uv,'--no-config','pip','install','--python',python]
    print('Studio 2/4 · Installing PyTorch and the voice engine. This may take several minutes.')
    if not upgrade:
        run(*pip,*WHEELS,'numpy==2.2.6')
        run(python,'-c','import torch; assert torch.cuda.is_available(), "NVIDIA CUDA unavailable"')
        run(*pip,'qwen-tts==0.1.1','numpy==2.2.6','accelerate==1.12.0','transformers==4.57.3',
            'librosa==0.11.0','sox==1.5.0')
    run(*pip,'--no-deps','faster-qwen3-tts==0.3.0')
    print('Studio 3/4 · Checking and downloading model weights')
    install(root/'studio-model')
    print('Studio 4/4 · Testing model load offline. This can take several minutes.')
    os.environ.update(HF_HOME=str(root/'hub'),NUMBA_CACHE_DIR=str(root/'numba'))
    run(python,HERE/'acting_worker.py',root/'studio-model','--fast','--check')
    marker.write_text('OK',encoding='ascii')
    live.write_text('0.3.0',encoding='ascii')


if __name__=='__main__':
    setup(Path(sys.argv[1]))
