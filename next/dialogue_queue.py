"""Bounded and cancellable-by-generation dialogue requests.

Pure Python so ordering, deduplication and cancellation can be tested
without the game or an installed speech model.
"""
from dataclasses import dataclass
from queue import Queue, Empty, Full
import threading
import time


@dataclass(frozen=True)
class Dialogue:
    name: str
    gender: str
    text: str
    title: str
    epoch: int

    @property
    def key(self):
        return (self.name.casefold(), " ".join(self.text.casefold().split()))


class DialogueQueue:
    def __init__(self, capacity=8, cooldown=60):
        self._queue = Queue(maxsize=capacity)
        self._lock = threading.Lock()
        self._epoch = 0
        self._pending = set()
        self._recent = {}
        self.cooldown = cooldown

    def add(self, name, gender, text, title=""):
        with self._lock:
            job = Dialogue(name, gender, text, title, self._epoch)
            now = time.monotonic()
            self._recent = {k: t for k, t in self._recent.items() if now - t <= self.cooldown}
            if not text.strip() or job.key in self._recent or (job.epoch, job.key) in self._pending:
                return False
            if self._queue.full():
                try:
                    old = self._queue.get_nowait()
                    self._pending.discard((old.epoch, old.key))
                    self._queue.task_done()
                    print("Narration queue full: dropped oldest waiting dialogue.")
                except Empty:
                    pass
            try:
                self._queue.put_nowait(job)
            except Full:
                return False
            self._pending.add((job.epoch, job.key))
            return True

    def get(self):
        return self._queue.get()

    def complete(self, job, delivered):
        with self._lock:
            self._pending.discard((job.epoch, job.key))
            if delivered and job.epoch == self._epoch:
                self._recent[job.key] = time.monotonic()
        self._queue.task_done()

    def current(self, job):
        with self._lock:
            return job.epoch == self._epoch

    def cancel(self):
        with self._lock:
            self._epoch += 1
            self._recent.clear()
            self._pending.clear()
            while True:
                try:
                    self._queue.get_nowait()
                    self._queue.task_done()
                except Empty:
                    break
