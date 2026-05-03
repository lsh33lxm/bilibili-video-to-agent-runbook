"""Placeholder for uploading a compressed video to TOS/S3/OSS."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "outputs" / "tos_upload_placeholder.md"


def log(message: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)


def write_placeholder(input_path: str | Path) -> Path:
    path = Path(input_path)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        f"""# TOS / S3 / OSS 上传路线说明

- 生成时间：{datetime.now().isoformat(timespec="seconds")}
- 本地视频：{path}

这一版 Demo 不强制实现 TOS 上传。可选路线是：

1. 将压缩后的 mp4 上传到火山 TOS、S3、OSS 或其他对象存储。
2. 生成短期有效的公网临时 URL。
3. 使用该 URL 调用：

```powershell
python scripts/analyze_video.py --video-url "https://your-public-object-url/tutorial.mp4"
```

注意：

- 临时 URL 必须能被 Ark 服务端公网访问。
- 不要公开分发下载的视频文件。
- URL 过期时间要覆盖模型分析所需时间。
- 不要上传你无权处理、付费、会员、私密、DRM 或其他受限内容。
""",
        encoding="utf-8",
    )
    log(f"TOS 占位说明已写入：{OUTPUT_PATH}")
    return OUTPUT_PATH


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a placeholder note for TOS/S3/OSS upload route.")
    parser.add_argument("--input", required=True, help="Compressed local mp4 path.")
    args = parser.parse_args()
    print(write_placeholder(args.input))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
