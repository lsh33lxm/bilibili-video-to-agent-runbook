"""Pipeline wrapper used by the local web UI."""

from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path
from typing import Callable

import requests

from app.config import build_api_url
from app.config import load_config
from scripts.analyze_video import analyze
from scripts.compress_video import compress_video
from scripts.download_bilibili import download_bilibili
from scripts.generate_runbook import generate
from scripts.upload_to_ark_files import upload_file


PROJECT_ROOT = Path(__file__).resolve().parents[1]


ProgressCallback = Callable[[str, str, str, int], None]


def sanitize_error(message: str) -> str:
    return re.sub(r"(ark-[A-Za-z0-9-]+|nvapi-[A-Za-z0-9-]+)", "<API_KEY>", message)


def friendly_error(step: str, message: str) -> str:
    text = sanitize_error(message)
    if step == "download":
        return "视频下载失败。可能原因：该视频需要登录、网络不稳定、yt-dlp 版本过旧，或该视频不允许下载。请先确认链接可以在浏览器中正常播放。"
    if step == "compress":
        return "视频压缩失败。可能原因：ffmpeg 不可用、视频文件损坏，或磁盘空间不足。"
    if step == "upload":
        return "视频上传失败。请检查 API Key、网络连接、Files API 权限和视频文件大小。"
    if step == "file_status":
        return "视频已上传，但文件还没准备好。请把“文件处理最长等待时间”调大一些，或稍后重新解析。"
    if step == "analyze":
        return "模型解析失败。请检查模型名称、接口地址、API Key 权限，或稍后重试。"
    return text


def write_error(job_dir: Path, step: str, message: str) -> None:
    clean = sanitize_error(message)
    (job_dir / "error_report.md").write_text(
        f"""# 错误报告

- 失败步骤：{step}
- 失败原因：{friendly_error(step, clean)}

## 技术摘要

```text
{clean[:3000]}
```
""",
        encoding="utf-8",
    )


def validate_bilibili_url(url: str) -> None:
    if "bilibili.com/video/" not in url:
        raise ValueError("请输入有效的 B 站视频链接，例如 https://www.bilibili.com/video/BVxxxx?p=3")


def wait_for_file_active(file_id: str, base_url: str, progress_callback: Callable[[str, int, int], None], timeout_seconds: int = 600) -> None:
    files_url = build_api_url(base_url, f"files/{file_id}")
    api_key = os.getenv("ARK_UPLOAD_API_KEY") or os.getenv("ARK_MODEL_API_KEY") or os.getenv("ARK_API_KEY")
    if not api_key:
        raise RuntimeError("缺少用于查询文件状态的 API Key。")

    start = time.monotonic()
    last_status = "unknown"
    attempt = 0
    while time.monotonic() - start < timeout_seconds:
        attempt += 1
        response = requests.get(files_url, headers={"Authorization": f"Bearer {api_key}"}, timeout=60)
        if not response.ok:
            raise RuntimeError(f"查询文件状态失败：HTTP {response.status_code}\n{response.text[:1000]}")
        data = response.json()
        last_status = str(data.get("status", "unknown"))
        if last_status == "active":
            return
        if last_status in {"failed", "error", "deleted"}:
            raise RuntimeError(f"文件处理失败，当前状态：{last_status}")
        elapsed = int(time.monotonic() - start)
        progress_callback(last_status, attempt, elapsed)
        time.sleep(5)

    raise RuntimeError(f"等待文件处理完成超时（{timeout_seconds} 秒），最后状态：{last_status}")


def run_analysis_job(
    job_id: str,
    url: str,
    part: int,
    mode: str,
    max_duration: int | None,
    resolution: str,
    progress_callback: ProgressCallback,
) -> None:
    job_dir = PROJECT_ROOT / "outputs" / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    def progress(step: str, status: str, message: str, value: int) -> None:
        progress_callback(step, status, message, value)

    current_step = "config"
    try:
        progress("config", "running", "正在检查本机配置...", 5)
        config = load_config()
        if not config.files_api_key or not config.model_api_key:
            raise RuntimeError("Files API Key 或模型 API Key 未配置，请先保存配置。")

        current_step = "validate"
        progress("validate", "running", "正在检查 B 站链接...", 10)
        validate_bilibili_url(url)

        current_step = "download"
        progress("download", "running", "正在下载 B 站视频...", 20)
        download_dir = job_dir / "downloads"
        downloaded = download_bilibili(url=url, part=str(part), output_dir=download_dir)

        current_step = "compress"
        duration_text = "完整视频" if max_duration is None else f"前 {max_duration} 秒"
        progress("compress", "running", f"正在压缩视频（{duration_text}，{resolution}）...", 40)
        compressed = job_dir / "compressed_input.mp4"
        compress_video(downloaded, compressed, max_duration=max_duration)

        if mode == "local_only":
            report = job_dir / "local_only_report.md"
            report.write_text(
                f"""# local_only 测试报告

- B 站链接：{url}
- 分 P 编号：{part}
- 下载文件：{downloaded}
- 压缩文件：{compressed}
- 模式：只下载和压缩，不调用模型
""",
                encoding="utf-8",
            )
            progress("done", "completed", "local_only 完成：视频已下载并压缩。", 100)
            return

        current_step = "upload"
        progress("upload", "running", "正在上传 Ark Files API...", 58)
        upload_result = upload_file(compressed, output_path=job_dir / "upload_result.json")
        file_id = upload_result.get("file_id")
        if not file_id:
            raise RuntimeError("上传成功但没有返回 file_id。")

        current_step = "file_status"
        progress("file_status", "running", "视频已上传，正在等待文件处理完成...", 68)
        wait_for_file_active(
            str(file_id),
            config.base_url,
            lambda status, attempt, elapsed: progress(
                "file_status",
                "running",
                f"视频文件处理中，第 {attempt} 次检查，已等待 {elapsed} 秒，当前状态：{status}",
                min(74, 68 + attempt),
            ),
            timeout_seconds=config.file_wait_timeout,
        )

        current_step = "analyze"
        progress("analyze", "running", "正在调用 Doubao Seed 多模态模型解析视频...", 75)
        raw_response = job_dir / "model_raw_response.md"
        analyze(file_id=str(file_id), original_url=url, output=raw_response)

        current_step = "generate"
        progress("generate", "running", "正在生成 Runbook / Codex Prompt / Hermes Runbook...", 92)
        generate(raw_response, output_dir=job_dir)

        root_outputs = PROJECT_ROOT / "outputs"
        for name in ("runbook.md", "codex_prompt.md", "hermes_runbook.md", "model_raw_response.md", "error_report.md"):
            source = job_dir / name
            if source.exists():
                shutil.copy2(source, root_outputs / name)

        progress("done", "completed", "解析完成。", 100)
    except Exception as exc:
        message = sanitize_error(str(exc))
        write_error(job_dir, current_step, message)
        progress(current_step, "failed", friendly_error(current_step, message), 100)
