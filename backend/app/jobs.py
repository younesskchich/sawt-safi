"""Job model, in-memory store, single-purpose worker pool and TTL cleanup."""

from __future__ import annotations

import queue
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .config import settings

STAGE_ORDER = ["extract", "separate", "polish", "remux", "finalize"]
STAGE_BANDS: dict[str, tuple[float, float]] = {
    "extract": (0.0, 10.0),
    "separate": (10.0, 80.0),
    "polish": (80.0, 86.0),
    "remux": (86.0, 97.0),
    "finalize": (97.0, 100.0),
}


@dataclass
class Job:
    id: str
    dir: Path
    src: Path
    filename: str
    size: int
    enhance: bool
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    state: str = "queued"  # queued | processing | done | error | cancelled
    stage: str | None = None
    stage_progress: float = 0.0
    stages_done: list[str] = field(default_factory=list)
    error: dict | None = None
    result: dict | None = None
    downloaded_at: float | None = None
    cancel: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)

    # -- progress helpers -------------------------------------------------
    @property
    def out_path(self) -> Path:
        return self.dir / "clean.mp4"

    def begin(self) -> None:
        self.state = "processing"
        self.started_at = time.time()

    def mark_stage(self, stage: str) -> None:
        with self.lock:
            if self.stage and self.stage != stage and self.stage not in self.stages_done:
                self.stages_done.append(self.stage)
            self.stage = stage
            self.stage_progress = 0.0

    def set_stage_progress(self, stage: str, percent: float) -> None:
        with self.lock:
            if self.stage != stage:
                return
            self.stage_progress = max(0.0, min(100.0, percent))

    def finish_stage(self, stage: str) -> None:
        with self.lock:
            if stage not in self.stages_done:
                self.stages_done.append(stage)
            self.stage_progress = 100.0

    def fail(self, code: str, message: str) -> None:
        with self.lock:
            self.state = "error"
            self.error = {"code": code, "message": message}
            self.finished_at = time.time()

    def complete(self, result: dict) -> None:
        with self.lock:
            self.state = "done"
            self.result = result
            self.stage = "finalize"
            if "finalize" not in self.stages_done:
                self.stages_done.append("finalize")
            self.stage_progress = 100.0
            self.finished_at = time.time()

    @property
    def progress(self) -> float:
        if self.state == "done":
            return 100.0
        if not self.stage:
            return 0.0
        low, high = STAGE_BANDS.get(self.stage, (0.0, 100.0))
        return round(low + (high - low) * (self.stage_progress / 100.0), 1)

    @property
    def elapsed(self) -> float:
        if self.started_at is None:
            return 0.0
        end = self.finished_at or time.time()
        return round(end - self.started_at, 1)

    @property
    def eta(self) -> float | None:
        if self.state != "processing" or self.started_at is None:
            return None
        done = self.progress
        if done < 3:
            return None
        rate = done / max(self.elapsed, 0.1)
        return round((100.0 - done) / rate, 1) if rate > 0 else None

    def snapshot(self, queue_position: int = 0) -> dict:
        return {
            "job_id": self.id,
            "state": self.state,
            "progress": self.progress,
            "stage": self.stage,
            "stages_done": list(self.stages_done),
            "elapsed_s": self.elapsed,
            "eta_s": self.eta,
            "queue_position": queue_position,
            "upload_name": self.filename,
            "upload_size": self.size,
            "error": self.error,
            "result": self.result,
        }


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self.queue: "queue.Queue[str]" = queue.Queue(maxsize=settings.max_queue)
        self._queued: list[str] = []

    def create(self, filename: str, size: int, enhance: bool) -> Job:
        job_id = uuid.uuid4().hex[:16]
        directory = settings.temp_dir / job_id
        directory.mkdir(parents=True, exist_ok=True)
        job = Job(
            id=job_id,
            dir=directory,
            src=directory / "source",
            filename=filename,
            size=size,
            enhance=enhance,
        )
        with self._lock:
            self._jobs[job_id] = job
            self._queued.append(job_id)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def drop(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.pop(job_id, None)
            if job_id in self._queued:
                self._queued.remove(job_id)
        if job is not None:
            job.cancel.set()
            shutil.rmtree(job.dir, ignore_errors=True)

    def position(self, job_id: str) -> int:
        with self._lock:
            try:
                return self._queued.index(job_id)
            except ValueError:
                return 0

    def dequeue_marker(self, job_id: str) -> None:
        with self._lock:
            if job_id in self._queued:
                self._queued.remove(job_id)

    def pending(self) -> int:
        return self.queue.qsize()

    def sweep(self) -> int:
        """Delete finished jobs past their TTL, and anything downloaded a while ago."""
        now = time.time()
        removed = 0
        with self._lock:
            ids = list(self._jobs.keys())
        for job_id in ids:
            job = self.get(job_id)
            if job is None:
                continue
            if job.state in {"done", "error", "cancelled"}:
                stamp = job.downloaded_at or job.finished_at or job.created_at
                grace = settings.download_grace_seconds if job.downloaded_at else settings.ttl_seconds
                if now - stamp > grace:
                    self.drop(job_id)
                    removed += 1
        return removed

    def sweep_orphans(self) -> int:
        """Remove job folders on disk that no live job owns (e.g. after a restart)."""
        removed = 0
        with self._lock:
            known = set(self._jobs.keys())
        if not settings.temp_dir.exists():
            return 0
        for child in settings.temp_dir.iterdir():
            if not child.is_dir() or child.name.startswith("."):
                continue
            if child.name in known:
                continue
            try:
                age = time.time() - child.stat().st_mtime
            except OSError:
                continue
            if age > settings.ttl_seconds:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        return removed


store = JobStore()


class Worker(threading.Thread):
    """One heavy job at a time per worker, so a small box cannot be OOM-killed."""

    def __init__(self, index: int):
        super().__init__(name=f"voiceonly-worker-{index}", daemon=True)
        self.index = index

    def run(self) -> None:
        from .pipeline import run_job

        while True:
            job_id = store.queue.get()
            job = store.get(job_id)
            store.dequeue_marker(job_id)
            if job is None:
                store.queue.task_done()
                continue
            if job.cancel.is_set():
                store.queue.task_done()
                continue
            try:
                run_job(job)
            except Exception as exc:  # never let a worker die
                code = getattr(exc, "code", "internal")
                message = getattr(exc, "message", str(exc))
                job.fail(code, message)
            finally:
                store.queue.task_done()


class Cleaner(threading.Thread):
    def __init__(self) -> None:
        super().__init__(name="voiceonly-cleaner", daemon=True)

    def run(self) -> None:
        store.sweep_orphans()
        while True:
            time.sleep(max(15, settings.cleanup_interval_seconds))
            try:
                store.sweep()
            except Exception:
                pass


_workers: list[Worker] = []


def start_workers() -> None:
    global _workers
    if _workers:
        return
    _workers = [Worker(i) for i in range(settings.workers)]
    for worker in _workers:
        worker.start()
    Cleaner().start()


def enqueue(job: Job) -> None:
    store.queue.put_nowait(job.id)
