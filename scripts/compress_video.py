"""Compress or trim a video with ffmpeg for model analysis."""

from __future__ import annotations

import argparse
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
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


def find_ffmpeg() -> str | None:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        return ffmpeg
    try:
        import imageio_ffmpeg
    except ImportError:
        return None
    return imageio_ffmpeg.get_ffmpeg_exe()


def compress_video(input_path: str | Path, output_path: str | Path, max_duration: int | None = None) -> Path:
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise StepError("ffmpeg 不存在。请先安装 ffmpeg 并加入 PATH，或运行：python -m pip install imageio-ffmpeg")

    source = Path(input_path)
    if not source.exists():
        raise StepError(f"输入视频不存在：{source}")

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    command = [
        ffmpeg,
        "-y",
        "-i",
        str(source),
        "-vf",
        "scale='min(1280,iw)':-2",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "28",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-movflags",
        "+faststart",
        str(target),
    ]
    if max_duration is not None:
        command[4:4] = ["-t", str(max_duration)]

    duration_note = f"最长 {max_duration} 秒" if max_duration is not None else "完整视频，不截取"
    log(f"开始压缩视频，{duration_note}")
    result = subprocess.run(command, text=True, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise StepError(f"ffmpeg 压缩失败。\n\n{result.stderr.strip()}")
    if not target.exists():
        raise StepError("ffmpeg 结束但未生成输出 mp4。")

    log(f"压缩完成：{target.resolve()} ({target.stat().st_size} bytes)")
    return target.resolve()


def main() -> int:
    parser = argparse.ArgumentParser(description="Compress or trim a video with ffmpeg.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--max-duration", type=int, help="Optional. Trim to first N seconds. Omit to keep full video.")
    args = parser.parse_args()

    try:
        path = compress_video(args.input, args.output, args.max_duration)
    except StepError as exc:
        write_error_report("compress_video", str(exc), str(exc))
        print(f"压缩失败，已写入：{ERROR_REPORT}")
        return 1

    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
