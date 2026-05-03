"""Local configuration helpers for the web app."""

from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, Field


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config.local.json"
DEFAULT_MODEL = "ep-20260430145051-bnhk8"
DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"


class AppConfig(BaseModel):
    files_api_key: str = ""
    model_api_key: str = ""
    model_name: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    default_max_duration: int | None = None
    max_duration_explicit: bool = False
    default_resolution: str = "720p"
    file_wait_timeout: int = 600


class ConfigSaveRequest(BaseModel):
    files_api_key: str = Field(default="")
    model_api_key: str = Field(default="")
    model_name: str = Field(default=DEFAULT_MODEL)
    base_url: str = Field(default=DEFAULT_BASE_URL)
    default_max_duration: int | None = Field(default=None)
    default_resolution: str = Field(default="720p")
    file_wait_timeout: int = Field(default=600)


def build_chat_completions_url(base_url: str) -> str:
    normalized = base_url.strip().rstrip("/")
    suffix = "/chat/completions"
    if normalized.endswith(suffix):
        return normalized
    return f"{normalized}{suffix}"


def build_api_url(base_url: str, path: str) -> str:
    normalized = base_url.strip().rstrip("/")
    if normalized.endswith("/chat/completions"):
        normalized = normalized[: -len("/chat/completions")]
    return f"{normalized}/{path.strip('/')}"


def mask_key(api_key: str) -> str:
    if not api_key:
        return ""
    tail = api_key[-4:] if len(api_key) >= 4 else api_key
    return f"****{tail}"


def load_config() -> AppConfig:
    if CONFIG_PATH.exists():
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        legacy_key = data.pop("ark_api_key", "")
        if legacy_key:
            data.setdefault("files_api_key", legacy_key)
            data.setdefault("model_api_key", legacy_key)
        if data.get("default_max_duration") == 300 and not data.get("max_duration_explicit"):
            data["default_max_duration"] = None
        config = AppConfig(**data)
    else:
        config = AppConfig()
    apply_config_to_env(config)
    return config


def save_config(request: ConfigSaveRequest) -> AppConfig:
    existing_files_key = ""
    existing_model_key = ""
    if CONFIG_PATH.exists():
        existing_data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        existing_files_key = existing_data.get("files_api_key", "") or existing_data.get("ark_api_key", "")
        existing_model_key = existing_data.get("model_api_key", "") or existing_data.get("ark_api_key", "")

    default_max_duration = None
    if request.default_max_duration is not None:
        default_max_duration = max(1, int(request.default_max_duration))
    config = AppConfig(
        files_api_key=request.files_api_key.strip() or existing_files_key,
        model_api_key=request.model_api_key.strip() or existing_model_key,
        model_name=request.model_name.strip() or DEFAULT_MODEL,
        base_url=request.base_url.strip().rstrip("/") or DEFAULT_BASE_URL,
        default_max_duration=default_max_duration,
        max_duration_explicit=request.default_max_duration is not None,
        default_resolution=request.default_resolution.strip() or "720p",
        file_wait_timeout=max(30, int(request.file_wait_timeout or 600)),
    )
    CONFIG_PATH.write_text(json.dumps(config.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    apply_config_to_env(config)
    return config


def apply_config_to_env(config: AppConfig) -> None:
    if config.files_api_key:
        os.environ["ARK_FILES_API_KEY"] = config.files_api_key
    if config.model_api_key:
        os.environ["ARK_MODEL_API_KEY"] = config.model_api_key
        # For gray-test models, uploaded files must be visible to the model key's resource space.
        os.environ["ARK_UPLOAD_API_KEY"] = config.model_api_key
        os.environ["ARK_API_KEY"] = config.model_api_key
    os.environ["ARK_MODEL"] = config.model_name
    os.environ["ARK_BASE_URL"] = build_chat_completions_url(config.base_url)
    os.environ["ARK_FILES_URL"] = build_api_url(config.base_url, "files")
    os.environ["ARK_RESPONSES_URL"] = build_api_url(config.base_url, "responses")


def config_status(config: AppConfig | None = None) -> dict[str, object]:
    current = config or load_config()
    files_key_set = bool(current.files_api_key)
    model_key_set = bool(current.model_api_key)
    configured = files_key_set and model_key_set
    return {
        "configured": configured,
        "api_key_set": configured,
        "files_api_key_set": files_key_set,
        "model_api_key_set": model_key_set,
        "files_api_key_masked": mask_key(current.files_api_key),
        "model_api_key_masked": mask_key(current.model_api_key),
        "model_name": current.model_name,
        "base_url": current.base_url,
        "default_max_duration": current.default_max_duration,
        "default_resolution": current.default_resolution,
        "file_wait_timeout": current.file_wait_timeout,
    }
