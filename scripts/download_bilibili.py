"""Download an authorized Bilibili video with yt-dlp."""

from __future__ import annotations

import argparse
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "downloads"
ERROR_REPORT = PROJECT_ROOT / "outputs" / "error_report.md"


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


def apply_part_to_url(url: str, part: str | None) -> str:
    if not part:
        return url
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    query["p"] = [str(part)]
    return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))


def classify_yt_dlp_error(stderr: str) -> str:
    text = stderr.lower()
    if "sign in" in text or "login" in text or "cookie" in text:
        return "视频可能需要登录或 Cookie。请确认你有权访问该视频；本脚本不会绕过权限限制。"
    if "private" in text or "permission" in text or "forbidden" in text:
        return "视频可能是私密、受限、会员、付费或权限不足内容。"
    if "ffmpeg" in text:
        return "ffmpeg 不存在或不可用，yt-dlp 无法合并音视频。"
    if "network" in text or "timed out" in text or "connection" in text:
        return "网络失败或连接超时。"
    return "yt-dlp 下载失败，请查看详细错误。"


def find_ffmpeg() -> str | None:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    try:
        import imageio_ffmpeg
    except ImportError:
        return None
    return imageio_ffmpeg.get_ffmpeg_exe()


def download_bilibili(url: str, part: str | None = None, output_dir: str | Path = DEFAULT_OUTPUT_DIR) -> Path:
    yt_dlp = shutil.which("yt-dlp")
    if not yt_dlp:
        raise StepError("yt-dlp 不可用。请先安装：python -m pip install yt-dlp")

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise StepError("ffmpeg 不存在。请先安装 ffmpeg 并加入 PATH，或运行：python -m pip install imageio-ffmpeg")

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    target_url = apply_part_to_url(url, part)

    command = [
        yt_dlp,
        "--format",
        "bv*[height<=720]+ba/b[height<=720]/best[height<=720]/best",
        "--ffmpeg-location",
        ffmpeg,
        "--merge-output-format",
        "mp4",
        "--restrict-filenames",
        "--no-overwrites",
        "--print",
        "after_move:filepath",
        "--output",
        str(output_path / "%(title).80s-%(id)s.%(ext)s"),
        target_url,
    ]
    if part:
        command[1:1] = ["--playlist-items", str(part)]

    log(f"开始下载 B 站视频，part={part or '未指定'}")
    result = subprocess.run(command, text=True, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        reason = classify_yt_dlp_error(result.stderr)
        raise StepError(f"{reason}\n\n{result.stderr.strip()}")

    candidates = [Path(line.strip()) for line in result.stdout.splitlines() if line.strip()]
    existing = [path for path in candidates if path.exists()]
    if not existing:
        existing = sorted(output_path.glob("*.mp4"), key=lambda item: item.stat().st_mtime, reverse=True)
    if not existing:
        raise StepError(f"yt-dlp 结束但未找到下载文件。\n\nstdout:\n{result.stdout}\n\nstderr:\n{result.stderr}")

    final_path = existing[0].resolve()
    log(f"下载完成：{final_path}")
    return final_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Download an authorized Bilibili video with yt-dlp.")
    parser.add_argument("--url", required=True, help="Bilibili video page URL.")
    parser.add_argument("--part", help="Video part/page number, for example 3.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    args = parser.parse_args()

    try:
        path = download_bilibili(args.url, args.part, args.output_dir)
    except StepError as exc:
        write_error_report("download_bilibili", str(exc), str(exc))
        print(f"下载失败，已写入：{ERROR_REPORT}")
        return 1

    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
