"""FastAPI entrypoint for the local web tool."""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.config import load_config
from app.routes.analyze_routes import router as analyze_router
from app.routes.config_routes import router as config_router


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = PROJECT_ROOT / "app" / "static"

load_dotenv(PROJECT_ROOT / ".env")
load_config()

app = FastAPI(title="B站教程视频转 Agent Runbook 本地工具")
app.include_router(config_router)
app.include_router(analyze_router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")

