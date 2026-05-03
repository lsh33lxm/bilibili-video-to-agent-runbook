"""Analyze a video through Ark multimodal APIs."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROMPT_PATH = PROJECT_ROOT / "prompts" / "video_to_runbook_prompt.md"
OUTPUT_PATH = PROJECT_ROOT / "outputs" / "model_raw_response.md"
ERROR_REPORT = PROJECT_ROOT / "outputs" / "error_report.md"
DEFAULT_MODEL = "ep-20260430145051-bnhk8"
DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
DEFAULT_RESPONSES_URL = "https://ark.cn-beijing.volces.com/api/v3/responses"


class StepError(RuntimeError):
    """Error raised for an expected pipeline failure."""


def log(message: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)


def write_error_report(step: str, message: str, details: str = "") -> None:
    ERROR_REPORT.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    ERROR_REPORT.write_text(
        f"""# Error Report

- 时间：{now}
- 阶段：{step}
- 错误：{message}

## 详情

```text
{details.strip()}
```
""",
        encoding="utf-8",
    )


def extract_chat_content(data: dict[str, Any]) -> str:
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return json.dumps(data, ensure_ascii=False, indent=2)
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False, indent=2)


def extract_responses_text(data: dict[str, Any]) -> str:
    value = data.get("output_text")
    if isinstance(value, str) and value:
        return value
    output = data.get("output")
    if isinstance(output, list):
        parts: list[str] = []
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if isinstance(block, dict):
                    text = block.get("text")
                    if isinstance(text, str):
                        parts.append(text)
        if parts:
            return "\n\n".join(parts)
    return json.dumps(data, ensure_ascii=False, indent=2)


def build_prompt(source_url: str | None, original_url: str | None, model: str) -> str:
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    return (
        f"{prompt}\n\n"
        f"# 本次处理上下文\n\n"
        f"- 原始 B 站链接：{original_url or '未提供'}\n"
        f"- 模型名称：{model}\n"
        f"- 处理时间：{now}\n"
        f"- 自动下载：是\n"
        f"- 压缩/截取：已压缩；是否截取取决于本次命令的 --max-duration 参数，默认不截取完整视频\n"
        f"- 合规说明：只处理用户有权访问和用于测试的视频；下载文件仅作为临时分析材料，不公开分发。\n"
        f"- video_url：{source_url or '使用 file_id 输入'}\n"
    )


def get_model_api_key() -> str | None:
    return os.getenv("ARK_MODEL_API_KEY") or os.getenv("ARK_API_KEY")


def analyze_video_url(video_url: str, prompt: str, model: str, api_key: str) -> str:
    base_url = os.getenv("ARK_BASE_URL", DEFAULT_BASE_URL)
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "video_url", "video_url": {"url": video_url}},
                ],
            }
        ],
        "reasoning_effort": "minimal",
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    log("开始调用 Ark Chat Completions video_url 分析")
    response = requests.post(base_url, headers=headers, json=payload, timeout=600)
    if not response.ok:
        raise StepError(f"Chat Completions 调用失败：HTTP {response.status_code}\n{response.text[:3000]}")
    try:
        data = response.json()
    except ValueError as exc:
        raise StepError(f"Chat Completions 返回非 JSON：{response.text[:3000]}") from exc
    return extract_chat_content(data)


def analyze_file_id(file_id: str, prompt: str, model: str, api_key: str) -> str:
    responses_url = os.getenv("ARK_RESPONSES_URL", DEFAULT_RESPONSES_URL)
    payload = {
        "model": model,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {"type": "input_video", "file_id": file_id},
                ],
            }
        ],
    }
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    log("开始调用 Ark Responses file_id 分析")
    response = requests.post(responses_url, headers=headers, json=payload, timeout=600)
    if not response.ok:
        raise StepError(
            "Responses file_id 调用失败，请根据火山方舟当前文档确认 input_video/file_id 字段。\n"
            f"HTTP {response.status_code}\n{response.text[:3000]}"
        )
    try:
        data = response.json()
    except ValueError as exc:
        raise StepError(f"Responses 返回非 JSON：{response.text[:3000]}") from exc
    return extract_responses_text(data)


def analyze(
    *,
    file_id: str | None = None,
    video_url: str | None = None,
    original_url: str | None = None,
    output: str | Path = OUTPUT_PATH,
) -> Path:
    api_key = get_model_api_key()
    if not api_key:
        raise StepError("缺少环境变量 ARK_MODEL_API_KEY。也可以设置兼容 fallback：ARK_API_KEY。")
    model = os.getenv("ARK_MODEL", DEFAULT_MODEL)
    if not file_id and not video_url:
        raise StepError("必须提供 --file-id 或 --video-url。")

    prompt = build_prompt(video_url, original_url, model)
    content = analyze_file_id(file_id, prompt, model, api_key) if file_id else analyze_video_url(video_url or "", prompt, model, api_key)
    output_path = Path(output)
    if not output_path.is_absolute():
        output_path = PROJECT_ROOT / output_path
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content.strip() + "\n", encoding="utf-8")
    log(f"模型原始输出已写入：{output_path}")
    return output_path.resolve()


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze a video with Ark multimodal model.")
    parser.add_argument("--file-id", help="Ark Files file_id. Preferred when available.")
    parser.add_argument("--video-url", help="Public mp4 URL.")
    parser.add_argument("--original-url", help="Original Bilibili URL for metadata.")
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    args = parser.parse_args()

    try:
        path = analyze(file_id=args.file_id, video_url=args.video_url, original_url=args.original_url, output=args.output)
    except StepError as exc:
        write_error_report("analyze_video", str(exc), str(exc))
        print(f"分析失败，已写入：{ERROR_REPORT}")
        return 1

    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
