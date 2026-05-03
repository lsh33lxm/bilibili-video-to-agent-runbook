"""In-memory job state with file-backed progress logs."""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
JOBS_ROOT = PROJECT_ROOT / "outputs" / "jobs"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


@dataclass
class Job:
    job_id: str
    job_dir: Path
    status: str = "started"
    step: str = "created"
    progress: int = 0
    message: str = "任务已创建"
    events: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        JOBS_ROOT.mkdir(parents=True, exist_ok=True)

    def create_job(self) -> Job:
        job_id = uuid.uuid4().hex[:12]
        job_dir = JOBS_ROOT / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        job = Job(job_id=job_id, job_dir=job_dir)
        with self._lock:
            self._jobs[job_id] = job
        self.add_event(job_id, "created", "started", "任务已创建", 1)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def add_event(self, job_id: str, step: str, status: str, message: str, progress: int) -> dict[str, Any]:
        event = {
            "step": step,
            "status": status,
            "message": message,
            "progress": max(0, min(100, int(progress))),
            "timestamp": now_iso(),
        }
        with self._lock:
            job = self._jobs[job_id]
            job.status = status
            job.step = step
            job.progress = event["progress"]
            job.message = message
            job.updated_at = event["timestamp"]
            job.events.append(event)
            log_path = job.job_dir / "progress.log"
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")
            self._write_metadata(job)
        return event

    def status(self, job_id: str) -> dict[str, Any] | None:
        job = self.get(job_id)
        if not job:
            return None
        with self._lock:
            return {
                "job_id": job.job_id,
                "status": job.status,
                "step": job.step,
                "progress": job.progress,
                "message": job.message,
                "created_at": job.created_at,
                "updated_at": job.updated_at,
            }

    def events_since(self, job_id: str, index: int) -> tuple[list[dict[str, Any]], int, bool]:
        job = self.get(job_id)
        if not job:
            return [], index, True
        with self._lock:
            events = job.events[index:]
            next_index = len(job.events)
            terminal = job.status in {"completed", "failed"}
        return events, next_index, terminal

    def _write_metadata(self, job: Job) -> None:
        metadata = {
            "job_id": job.job_id,
            "status": job.status,
            "step": job.step,
            "progress": job.progress,
            "message": job.message,
            "created_at": job.created_at,
            "updated_at": job.updated_at,
        }
        (job.job_dir / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")


job_store = JobStore()

