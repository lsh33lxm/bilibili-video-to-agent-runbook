"""Analysis job API routes."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.job_store import JOBS_ROOT, job_store
from app.pipeline import run_analysis_job


router = APIRouter(prefix="/api/analyze", tags=["analyze"])


class AnalyzeStartRequest(BaseModel):
    url: str = Field(...)
    part: int = Field(default=1, ge=1)
    mode: str = Field(default="file_api")
    max_duration: int | None = Field(default=None)
    resolution: str = Field(default="720p")


FILE_MAP = {
    "runbook": "runbook.md",
    "codex_prompt": "codex_prompt.md",
    "hermes_runbook": "hermes_runbook.md",
    "raw_response": "model_raw_response.md",
    "model_raw_response": "model_raw_response.md",
    "error_report": "error_report.md",
    "local_only_report": "local_only_report.md",
}


def read_file(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


@router.post("/start")
def start_analysis(request: AnalyzeStartRequest) -> dict[str, str]:
    if request.mode not in {"file_api", "local_only"}:
        raise HTTPException(status_code=400, detail="解析模式只能是 file_api 或 local_only。")

    job = job_store.create_job()

    def callback(step: str, status: str, message: str, progress: int) -> None:
        job_store.add_event(job.job_id, step, status, message, progress)

    thread = threading.Thread(
        target=run_analysis_job,
        kwargs={
            "job_id": job.job_id,
            "url": request.url,
            "part": request.part,
            "mode": request.mode,
            "max_duration": request.max_duration,
            "resolution": request.resolution,
            "progress_callback": callback,
        },
        daemon=True,
    )
    thread.start()
    return {"job_id": job.job_id, "status": "started"}


@router.get("/{job_id}/events")
async def job_events(job_id: str) -> StreamingResponse:
    if not job_store.get(job_id):
        raise HTTPException(status_code=404, detail="任务不存在。")

    async def event_stream():
        index = 0
        while True:
            events, index, terminal = job_store.events_since(job_id, index)
            for event in events:
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            if terminal:
                break
            await asyncio.sleep(0.6)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/{job_id}/status")
def job_status(job_id: str) -> dict[str, object]:
    status = job_store.status(job_id)
    if not status:
        raise HTTPException(status_code=404, detail="任务不存在。")
    return status


@router.get("/{job_id}/result")
def job_result(job_id: str) -> dict[str, object]:
    status = job_store.status(job_id)
    if not status:
        raise HTTPException(status_code=404, detail="任务不存在。")
    job_dir = JOBS_ROOT / job_id
    files = {
        "runbook": read_file(job_dir / "runbook.md"),
        "codex_prompt": read_file(job_dir / "codex_prompt.md"),
        "hermes_runbook": read_file(job_dir / "hermes_runbook.md"),
        "model_raw_response": read_file(job_dir / "model_raw_response.md"),
        "error_report": read_file(job_dir / "error_report.md"),
        "local_only_report": read_file(job_dir / "local_only_report.md"),
    }
    return {"job_id": job_id, "status": status["status"], "files": files}


@router.get("/{job_id}/download/{file_type}")
def download_file(job_id: str, file_type: str) -> FileResponse:
    if file_type not in FILE_MAP:
        raise HTTPException(status_code=404, detail="不支持的文件类型。")
    path = JOBS_ROOT / job_id / FILE_MAP[file_type]
    if not path.exists():
        raise HTTPException(status_code=404, detail="文件不存在。")
    return FileResponse(path, filename=FILE_MAP[file_type], media_type="text/markdown")
