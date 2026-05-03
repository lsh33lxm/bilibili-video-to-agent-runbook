"""End-to-end pipeline: Bilibili URL to Agent Runbook."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from analyze_video import analyze
from compress_video import compress_video
from download_bilibili import download_bilibili
from generate_runbook import generate
from upload_to_ark_files import upload_file


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOWNLOAD_DIR = PROJECT_ROOT / "downloads"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
ERROR_REPORT = OUTPUT_DIR / "error_report.md"


class PipelineError(RuntimeError):
    """Pipeline level failure."""


def log(message: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)


def write_error_report(step: str, message: str, details: str = "") -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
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


def run_pipeline(url: str, part: str | None, mode: str, max_duration: int | None) -> dict[str, str]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    log("[1/5] 下载视频")
    downloaded = download_bilibili(url=url, part=part, output_dir=DOWNLOAD_DIR)

    compressed = OUTPUT_DIR / "compressed_input.mp4"
    log("[2/5] 压缩/截取视频")
    compressed_path = compress_video(downloaded, compressed, max_duration=max_duration)

    result = {
        "downloaded": str(downloaded),
        "compressed": str(compressed_path),
        "mode": mode,
    }

    if mode == "local_only":
        log("[3/5] local_only 模式：跳过上传")
        log("[4/5] local_only 模式：跳过模型分析")
        log("[5/5] local_only 完成")
        return result

    if mode != "file_api":
        raise PipelineError(f"不支持的 mode：{mode}")

    log("[3/5] 上传到 Ark Files API")
    upload_result = upload_file(compressed_path)
    file_id = upload_result.get("file_id")
    if not file_id:
        raise PipelineError("上传结果缺少 file_id。")
    result["file_id"] = str(file_id)

    log("[4/5] 调用 Doubao Seed 多模态模型分析")
    raw_response = analyze(file_id=str(file_id), original_url=url, output=OUTPUT_DIR / "model_raw_response.md")
    result["model_raw_response"] = str(raw_response)

    log("[5/5] 生成 Runbook 输出")
    generated = generate(raw_response)
    result.update({name: str(path) for name, path in generated.items()})

    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert a Bilibili tutorial video to an Agent Runbook.")
    parser.add_argument("--url", required=True, help="Bilibili tutorial URL.")
    parser.add_argument("--part", help="Bilibili part/page number, for example 3.")
    parser.add_argument("--mode", choices=["local_only", "file_api"], default="local_only")
    parser.add_argument("--max-duration", type=int, help="Optional. Trim to first N seconds. Omit to keep full video.")
    args = parser.parse_args()

    try:
        result = run_pipeline(args.url, args.part, args.mode, args.max_duration)
    except Exception as exc:
        write_error_report("main", str(exc), repr(exc))
        print(f"流程失败，已写入：{ERROR_REPORT}")
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
