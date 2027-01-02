"""Aggregate counters only. No OCR text, names, pixels, coordinates or exception strings."""
import contextlib
import json
import os
import shutil
import tempfile
import time
import uuid
from collections import Counter, deque
from pathlib import Path
from statistics import median


@contextlib.contextmanager
def workspace(folder, prefix='unfinished-'):
    """A folder for unfinished work, removed afterwards.

    Not from tempfile: on Windows that closes the folder to everyone but its maker, and files
    keep such a lock when they move to their final place. Made by a copy that runs as
    administrator, they would be out of reach for every normal start.
    """
    path = Path(folder)/(prefix+uuid.uuid4().hex[:12])
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def replace_json(path, obj, verify=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf8') as f:
        tmp = Path(f.name)
        try:
            json.dump(obj,f,separators=(',',':'),allow_nan=False)
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp,path)
        if verify and json.loads(path.read_text('utf8'))!=obj:
            raise OSError('Saved layouts did not match the expected data.')
    finally:
        tmp.unlink(missing_ok=True)


class Monitor:
    def __init__(self,folder,clock=time.monotonic):
        self.path = folder/'session.json'
        self.clock = clock
        self.counts = Counter()
        self.state = 'off'
        self.samples = deque(maxlen=100)
        self.latency = deque(maxlen=100)
        self.observed_latency = deque(maxlen=100)
        self.saved = 0
        self.failed = self.disk_error = False
        self.last_write = self.last_progress = self.started = 0
        self.last_problem = ''
        self.errors = self.blank = 0
        self.active = False

    def start(self,count):
        self.__init__(self.path.parent,self.clock)
        self.active = True
        self.saved = count
        self.started = self.last_progress = self.clock()
        self.state = 'waiting'
        self.flush(True)

    def set_state(self,state):
        if not self.active or state==self.state:
            return
        self.last_progress = self.clock()
        self.errors = self.blank = 0
        self.state = state
        self.flush(True)

    def observed(self,source,elapsed,words):
        if not self.active:
            return
        self.last_progress = self.clock()
        self.counts['scans'] += 1
        self.counts[source if source in ('error','empty','reference','controls','candidate','interface','quotation','unchanged') else 'empty'] += 1
        self.errors = self.errors+1 if source=='error' else 0
        if source not in ('unchanged','error'):
            self.samples.append(round(elapsed*1000))
            self.blank = 0 if words else self.blank+1
            self.counts['ocr'] += 1
        self.flush()

    def warning(self):
        if self.failed:
            return 'Layout save failed'
        if self.disk_error:
            return 'Session report unavailable'
        if self.state!='scanning':
            return ''
        if self.clock()-self.last_progress > 12:
            return 'Scan stalled'
        if self.errors>=3:
            return 'Repeated scan errors'
        if self.blank>=12:
            return 'No text detected. Check the game window and OCR.'
        return ''

    def report(self):
        return dict(state=self.state,heartbeat=int(time.time()),
                    elapsed_s=round(self.clock()-self.started),warning=self.warning(),last_warning=self.last_problem,
                    layouts_on_disk=self.saved,counts=dict(self.counts),
                    scan_median_ms=median(self.samples) if self.samples else None,
                    first_frame_to_playback_median_ms=median(self.observed_latency) if self.observed_latency else None,
                    to_playback_median_ms=median(self.latency) if self.latency else None)

    def flush(self,force=False):
        if not self.active or (not force and self.clock()-self.last_write<60):
            return
        self.last_write = self.clock()
        self.disk_error = False
        self.last_problem = self.warning() or self.last_problem
        try:
            replace_json(self.path,self.report())
        except OSError:
            self.disk_error = True

    def finish(self):
        if self.active:
            self.state = 'ended'
            self.flush(True)
            self.active = False

    def summary(self):
        c = self.counts
        return (self.warning() or
                f"{c['scans']} scans   ·   {c['writes']} verified saves   ·   {self.saved} layouts   ·   "
                f"{c['queued']} queued   ·   {c['played']} started   ·   {c['error']+c['audio_errors']} errors")
