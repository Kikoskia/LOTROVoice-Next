"""Persistent inference helper, isolated from the fast desktop environment."""
import base64
from contextlib import suppress
import hashlib
from live_audio import Stream
from health import workspace
from voice import cached_pcm
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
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
        messages.put({'error':'The expressive voice closed unexpectedly. Check free GPU memory.','fatal':True})


class Studio:
    """Keeps one GPU worker loaded for the whole session.

    Stopping speech ends the current take only. Reloading the model takes up to a
    minute, so it is never thrown away to make the room go quiet.
    """
    def __init__(self, engine, status):
        self.engine = engine
        self.root = engine.root
        self.status = status
        self.child = None
        self.messages = None
        self.lock = threading.Lock()      # Guards the process handle.
        self.turn = threading.Lock()      # One request at a time.
        self.fast = False
        self.state = 'off'                # off, loading, ready or failed
        self.problem = ''
        self.serial = 0
        self.last_stats = {}
        self.pace = None                  # Seconds of speech made per second, lately.
        self.priority = 'not asked'

    @property
    def ready(self):
        return self.state == 'ready' and self.child is not None and self.child.poll() is None

    def start(self, engine='Live', done=lambda ok: None):
        """Load in the background. Standard voices carry on meanwhile."""
        if self.state == 'loading' or self.ready:
            return
        self.state, self.problem = 'loading', ''
        def load():
            try:
                self.request({'prime':True,'engine':engine},lambda:self.state!='loading')
                self.state = 'ready'
                done(True)
            except Exception as exc:
                if self.state != 'off':
                    self.state, self.problem = 'failed', str(exc)
                done(False)
        threading.Thread(target=load,name='studio-load',daemon=True).start()

    def unload(self):
        with self.lock:
            child, self.child = self.child, None
            self.state = 'off'
            self.last_stats = {}
        if child:
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(3)
            except subprocess.TimeoutExpired:
                child.kill()
            for pipe in (child.stdin,child.stdout):
                with suppress(OSError,ValueError):
                    pipe.close()

    def _spawn(self, fast):
        env = dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1',
                   HF_HOME=str(self.root/'hub'),NUMBA_CACHE_DIR=str(self.root/'numba'))
        command = [str(studio_python(self.root)),'-u',str(HERE/'acting_worker.py'),str(self.root/'studio-model')]
        child = subprocess.Popen(command+(['--fast'] if fast else []),
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            encoding='utf8',env=env,creationflags=HIDDEN)
        messages = queue.Queue()
        threading.Thread(target=receive,args=(child,messages),daemon=True).start()
        return child,messages

    def request(self, job, cancelled, output=None):
        fast = job.get('engine','Classic')!='Classic'
        if fast and not accelerated(self.root):
            raise RuntimeError('The expressive voice needs to be installed again.')
        with self.turn:
            return self._request(job,cancelled,output,fast)

    def _request(self, job, cancelled, output, fast):
        if self.fast != fast and self.child is not None:
            state = self.state
            self.unload()
            self.state = state
        with self.lock:
            fresh = self.child is None or self.child.poll() is not None
            if fresh:
                self.child,self.messages = self._spawn(fast)
                self.fast = fast
            child,messages = self.child,self.messages
        self.serial += 1
        serial = self.serial

        def send(message):
            try:
                child.stdin.write(json.dumps(message)+'\n')
                child.stdin.flush()
            except OSError:
                self._lost(child)
                raise RuntimeError('The expressive voice is not responding.') from None

        def read(until):
            while time.monotonic()<until:
                if cancelled():
                    return None
                try:
                    result = messages.get(timeout=.05)
                except queue.Empty:
                    continue
                if result.get('fatal'):
                    self._lost(child)
                    raise RuntimeError(result['error'])
                # Leftovers of a take that was stopped earlier.
                if result.get('id',serial)!=serial:
                    continue
                if 'error' in result:
                    raise RuntimeError(result['error'])
                return result
            self._lost(child)
            raise TimeoutError('The expressive voice took too long. Another program may be using the GPU.')

        if fresh:
            hello = read(time.monotonic()+300)
            if hello is None:
                self.unload()
                raise InterruptedError('Loading stopped')
            self.priority = hello.get('priority','normal')
        send(dict(job,id=serial))
        deadline = time.monotonic()+(300 if job.get('prime') else 90)
        while True:
            result = read(deadline)
            if result is None:
                send({'cancel':serial})
                raise InterruptedError('Speech stopped')
            if 'pcm' not in result:
                self.last_stats = result
                if result.get('render') and result.get('seconds',0)>1:
                    pace = result['seconds']/result['render']
                    self.pace = pace if self.pace is None else (self.pace+pace)/2
                return result
            deadline = max(deadline,time.monotonic()+45)     # It is slow, but it gets on.
            if output:
                output(base64.b64decode(result['pcm'],validate=True))

    def _lost(self, child):
        """The process is gone or stuck. Only this costs a reload."""
        with self.lock:
            if self.child is child:
                self.child = None
                self.state = 'failed'
                self.problem = self.problem or 'It stopped and will be started again.'
        if child.poll() is None:
            child.terminate()

    def path(self, job):
        key = hashlib.sha256(json.dumps([REVISION,2,job],sort_keys=True).encode()).hexdigest()
        return self.engine.cache/('studio-'+key+'.wav')

    def cached(self, job):
        return cached_pcm(self.path(job),1001)

    def shelved(self, job):
        """The finished samples of this take, if there are any."""
        return self.engine.shelf.get(self.path(job).stem)

    def make(self, job, cancelled, publish=None, shape=None):
        """shape changes the sound on its way to the listener. The kept take stays as it was made."""
        path = self.path(job)
        if cached_pcm(path,1001):
            self.last_stats = {'cached':True}
            return path
        with workspace(self.engine.cache) as tmp:
            target = tmp/'take.wav'
            announced = False
            if publish is not None and job.get('engine')=='Live':
                live = Stream(len(job.get('text',''))/16+job.get('gap',0)/1000, self.pace)
                def push(block):
                    nonlocal announced
                    live.put(shape.push(block) if shape else block)
                    if not announced:
                        announced = True
                        publish(live)
                try:
                    result = self.request(dict(job,output=str(target)),cancelled,push)
                finally:
                    if shape:
                        live.put(shape.finish())
                    live.finish()
            else:
                result = self.request(dict(job,output=str(target)),cancelled)
            # A take that hit its length limit is played once and never kept.
            if (result or {}).get('incomplete'):
                if announced:
                    return None
                raise RuntimeError('The expressive voice could not finish this line.')
            os.replace(target,path)
        return None if announced else path
