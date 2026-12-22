"""Uploaded pictures and background batch jobs. Both live in memory and end with the program."""
from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
import secrets
import tempfile
import threading
from typing import IO, Any, Callable

from PIL import Image

from .images import open_image
from .models import BatchSummary

MAX_STORED_BYTES = 400 * 1024 * 1024
KEPT_JOBS = 3


class AssetStore:
    """Keeps uploads in their compressed form and only the last few unpacked."""

    def __init__(self, max_bytes: int = MAX_STORED_BYTES) -> None:
        self._max_bytes = max_bytes
        self._files: OrderedDict[str, bytes] = OrderedDict()
        self._decoded: OrderedDict[str, Image.Image] = OrderedDict()
        self._lock = threading.Lock()

    def add(self, data: bytes) -> tuple[str, Image.Image]:
        img = open_image(data)
        asset_id = secrets.token_hex(12)
        with self._lock:
            self._files[asset_id] = data
            while len(self._files) > 1 and sum(map(len, self._files.values())) > self._max_bytes:
                oldest, _ = self._files.popitem(last=False)
                self._decoded.pop(oldest, None)
        self._remember(asset_id, img)
        return asset_id, img

    def get(self, asset_id: str) -> Image.Image:
        """Raises KeyError if the upload is unknown or was dropped to make room."""
        with self._lock:
            data = self._files[asset_id]
            self._files.move_to_end(asset_id)
            if asset_id in self._decoded:
                self._decoded.move_to_end(asset_id)
                return self._decoded[asset_id]
        img = open_image(data)
        self._remember(asset_id, img)
        return img

    def _remember(self, asset_id: str, img: Image.Image) -> None:
        with self._lock:
            self._decoded[asset_id] = img
            while len(self._decoded) > 4:
                self._decoded.popitem(last=False)


@dataclass
class Job:
    id: str
    total: int
    status: str = "queued"  # queued, running, done, cancelled, failed
    completed: int = 0
    failed: int = 0
    errors: list[dict[str, str]] = field(default_factory=list)


class JobManager:
    """Runs one batch at a time; the ZIP goes to a temporary file that disappears with the program."""

    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="batch")
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._files: dict[str, IO[bytes]] = {}
        self._stops: dict[str, threading.Event] = {}
        self._lock = threading.RLock()

    def start(self, total: int, work: Callable[..., BatchSummary]) -> dict[str, Any]:
        job = Job(id=secrets.token_hex(8), total=total)
        with self._lock:
            if any(other.status in ("queued", "running") for other in self._jobs.values()):
                raise RuntimeError("busy")
            self._jobs[job.id] = job
            self._stops[job.id] = threading.Event()
            while len(self._jobs) > KEPT_JOBS:
                old, _ = self._jobs.popitem(last=False)
                self._stops.pop(old, None)
                if old in self._files:
                    self._files.pop(old).close()
        self._pool.submit(self._run, job, work)
        return self.state(job.id)

    def _run(self, job: Job, work: Callable[..., BatchSummary]) -> None:
        job.status = "running"
        target = tempfile.TemporaryFile()

        def on_item(summary: BatchSummary) -> None:
            with self._lock:
                job.completed, job.failed = summary.completed, summary.failed
                failures = [item for item in summary.items if not item.ok]
                job.errors = [{"filename": i.filename, "message": i.error or ""} for i in failures[:20]]

        try:
            summary = work(target, on_item, self._stops[job.id].is_set)
        except Exception as exc:
            target.close()
            with self._lock:
                job.errors.append({"filename": "", "message": str(exc)})
                job.status = "failed"
            return
        with self._lock:
            if summary.completed and not summary.cancelled:
                self._files[job.id] = target
                job.status = "done"
            else:
                target.close()
                job.status = "cancelled" if summary.cancelled else "failed"

    def state(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            return asdict(self._jobs[job_id])

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            self._stops[job_id].set()
            return self.state(job_id)

    def copy_result(self, job_id: str, start: Callable[[int], None], write: Callable[[bytes], Any]) -> None:
        """Send the finished ZIP in pieces. Raises KeyError if there is none."""
        with self._lock:
            file = self._files[job_id]
            size = file.seek(0, 2)
        start(size)
        position = 0
        while position < size:
            with self._lock:
                file.seek(position)
                chunk = file.read(1024 * 1024)
            if not chunk:
                break
            write(chunk)
            position += len(chunk)

    def close(self) -> None:
        with self._lock:
            for stop in self._stops.values():
                stop.set()
        self._pool.shutdown(wait=True)
        with self._lock:
            for file in self._files.values():
                file.close()
            self._files.clear()
