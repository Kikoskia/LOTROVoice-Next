"""Persistent inference helper, isolated from the fast desktop environment."""
import base64
import hashlib
from live_audio import Stream
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import wave
from acting_assets import REVISION

HERE = Path(__file__).resolve().parent
HIDDEN = getattr(subprocess,'CREATE_NO_WINDOW',0)


def studio_python(root):
    return root/'studio-040'/'Scripts'/'python.exe'


def available(root):
    return studio_python(root).exists() and (root/'studio-040'/'verified').exists()


def accelerated(root):
    return available(root) and (root/'studio-040'/'live-050').is_file()


def launch_setup(root, status):
    env = os.environ.copy()
    env.update(UV_CACHE_DIR=str(root/'download-cache'), UV_PYTHON_INSTALL_DIR=str(root/'python'),
               PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    python = Path(sys.executable).with_name('python.exe')
    log = root/'Studio-setup.log'
    with log.open('w',encoding='utf8') as file:
        with subprocess.Popen([str(python),'-u',str(HERE/'studio_setup.py'),str(root)],
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',
                              errors='replace',env=env,creationflags=HIDDEN) as child:
            for line in child.stdout:
                file.write(line)
                file.flush()
                if line.startswith(('Studio ','Downloading ', 'model.safetensors ', 'speech_tokenizer/')):
                    status(line.strip()[:115])
    if child.returncode or not accelerated(root):
        raise RuntimeError('Setup failed. Open local data and see Studio-setup.log.')


def receive(child, messages):
    try:
        for line in child.stdout:
            messages.put(json.loads(line))
    except (OSError,ValueError):
        pass
    finally:
        messages.put({'error':'Studio worker exited. Check GPU memory or run setup again.'})


class Studio:
    def __init__(self, engine, status):
        self.engine = engine
        self.root = engine.root
        self.status = status
        self.child = None
        self.lock = threading.Lock()
        self.idle = None
        self.fast = False
        self.last_stats = {}

    def unload(self,owner=None):
        with self.lock:
            # A cancelled timer may already be waiting for this lock.
            if owner is not None and owner is not self.idle:
                return
            if self.idle:
                self.idle.cancel()
                self.idle = None
            child, self.child = self.child, None
            if child and child.poll() is None:
                child.terminate()
            self.last_stats = {}

    def prime(self, engine, cancelled):
        self.request({'prime':True,'engine':engine},cancelled)
        self.last_stats = {'ready':True}
        self.status('GPU ready. Studio will unload after 10 minutes of inactivity.')

    def request(self, job, cancelled, output=None):
        fast = job.get('engine','Classic')!='Classic'
        if fast and not accelerated(self.root):
            raise RuntimeError('Choose Upgrade Studio on Acting to add Live playback.')
        if self.fast != fast:
            self.unload()
            self.fast = fast
        with self.lock:
            if self.idle:
                self.idle.cancel()
                self.idle = None
            fresh = self.child is None or self.child.poll() is not None
            if fresh:
                self.status('Loading Studio on the GPU…')
                env = dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1',
                           HF_HOME=str(self.root/'hub'),NUMBA_CACHE_DIR=str(self.root/'numba'))
                self.child = subprocess.Popen(
                    [str(studio_python(self.root)), '-u',str(HERE/'acting_worker.py'),str(self.root/'studio-model')]+(['--fast'] if fast else []),
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    encoding='utf8',env=env,creationflags=HIDDEN)
                self.messages = queue.Queue()
                threading.Thread(target=receive,args=(self.child,self.messages),daemon=True).start()
            child, messages = self.child, self.messages
        def read(seconds):
            until = time.monotonic()+seconds
            while time.monotonic()<until:
                if cancelled():
                    raise InterruptedError('Speech stopped')
                try:
                    result = messages.get(timeout=.1)
                except queue.Empty:
                    continue
                if 'error' in result:
                    raise RuntimeError(result['error'])
                return result
            raise TimeoutError('Studio took too long. Close other GPU workloads and try again.')
        try:
            if fresh:
                read(300)
            self.status('Warming up the GPU…' if job.get('prime') else
                        'Performing · '+job['actor']+' / '+job['mood'])
            child.stdin.write(json.dumps(job)+'\n')
            child.stdin.flush()
            while True:
                result = read(300)
                if 'pcm' not in result:
                    self.last_stats = result
                    break
                if output:
                    output(base64.b64decode(result['pcm'],validate=True))
            with self.lock:
                if self.child is not child:
                    raise InterruptedError('Studio unloaded')
                self.idle = threading.Timer(600,lambda:self.unload(threading.current_thread()))
                self.idle.daemon = True
                self.idle.start()
        except Exception:
            self.unload()
            raise

    def make(self, job, cancelled, publish=None):
        key = hashlib.sha256(json.dumps([REVISION,1,job],sort_keys=True).encode()).hexdigest()
        path = self.engine.cache/('studio-'+key+'.wav')
        if path.is_file():
            try:
                with wave.open(str(path)) as w:
                    if w.getnframes()>1000 and path.stat().st_size>=44+2*w.getnframes():
                        os.utime(path)
                        self.last_stats = {'cached':True}
                        return path
            except (OSError,EOFError,wave.Error):
                pass
        with tempfile.TemporaryDirectory(dir=self.engine.cache) as tmp:
            target = Path(tmp)/'take.wav'
            if publish is not None and job.get('engine')=='Live':
                live = Stream()
                announced = False
                def push(block):
                    nonlocal announced
                    live.put(block)
                    if not announced:
                        publish(live)
                        announced = True
                try:
                    self.request(dict(job,output=str(target)),cancelled,push)
                finally:
                    live.finish()
            else:
                announced = False
                self.request(dict(job,output=str(target)),cancelled)
            if cancelled():
                raise InterruptedError('Speech stopped')
            os.replace(target,path)
        self.engine.trim()
        return None if announced else path
