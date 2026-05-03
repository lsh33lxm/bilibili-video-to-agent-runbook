"""Configuration API routes."""

from __future__ import annotations

import os

import requests
from fastapi import APIRouter

from app.config import ConfigSaveRequest, build_chat_completions_url, config_status, load_config, save_config


router = APIRouter(prefix="/api/config", tags=["config"])


def summarize_error(text: str) -> str:
    clean = text
    for name in ("ARK_API_KEY", "ARK_MODEL_API_KEY", "ARK_FILES_API_KEY", "ARK_UPLOAD_API_KEY"):
        value = os.getenv(name)
        if value:
            clean = clean.replace(value, "<API_KEY>")
    return clean[:800]


@router.get("/status")
def get_status() -> dict[str, object]:
    return config_status()


@router.post("/save")
def post_save(request: ConfigSaveRequest) -> dict[str, object]:
    config = save_config(request)
    return config_status(config)


@router.post("/test")
def post_test() -> dict[str, object]:
    config = load_config()
    if not config.model_api_key:
        return {
            "success": False,
            "message": "连接失败：请先填写并保存模型 API Key。",
            "detail": "模型 API Key 未配置。",
        }

    url = build_chat_completions_url(config.base_url)
    payload = {
        "model": config.model_name,
        "messages": [{"role": "user", "content": "请回复：连接成功"}],
        "reasoning_effort": "minimal",
    }
    headers = {"Authorization": f"Bearer {config.model_api_key}", "Content-Type": "application/json"}
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=60)
    except requests.RequestException as exc:
        return {
            "success": False,
            "message": "连接失败：网络连接异常，请检查本机网络和接口地址。",
            "detail": f"{type(exc).__name__}: {exc}",
        }

    if response.ok:
        return {
            "success": True,
            "message": "连接成功，模型配置可用。",
            "model_name": config.model_name,
        }
    return {
        "success": False,
        "message": "连接失败：API Key 可能不正确，或模型名称不可用。",
        "detail": summarize_error(response.text),
    }
