"""Upload a local video to Ark Files API and save the file_id."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "outputs" / "upload_result.json"
ERROR_REPORT = PROJECT_ROOT / "outputs" / "error_report.md"
DEFAULT_FILES_URL = "https://ark.cn-beijing.volces.com/api/v3/files"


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


def extract_file_id(data: dict[str, Any]) -> str | None:
    for key in ("id", "file_id"):
        value = data.get(key)
        if isinstance(value, str) and value:
            return value
    nested = data.get("data")
    if isinstance(nested, dict):
        return extract_file_id(nested)
    return None


def get_files_api_key() -> str | None:
    return (
        os.getenv("ARK_UPLOAD_API_KEY")
        or os.getenv("ARK_MODEL_API_KEY")
        or os.getenv("ARK_FILES_API_KEY")
        or os.getenv("ARK_API_KEY")
    )


def upload_file(file_path: str | Path, output_path: str | Path = OUTPUT_PATH) -> dict[str, Any]:
    api_key = get_files_api_key()
    if not api_key:
        raise StepError(
            "缺少上传用 API key。请设置 ARK_UPLOAD_API_KEY 或 ARK_MODEL_API_KEY；"
            "也可以设置 ARK_FILES_API_KEY / ARK_API_KEY 作为兼容 fallback。"
        )

    files_url = os.getenv("ARK_FILES_URL", DEFAULT_FILES_URL)
    purpose = os.getenv("ARK_FILE_PURPOSE", "user_data")
    path = Path(file_path)
    if not path.exists():
        raise StepError(f"上传文件不存在：{path}")

    headers = {"Authorization": f"Bearer {api_key}"}
    data = {"purpose": purpose}
    log(f"开始上传到 Ark Files API：{path.name}")

    with path.open("rb") as handle:
        files = {"file": (path.name, handle, "video/mp4")}
        try:
            response = requests.post(files_url, headers=headers, data=data, files=files, timeout=600)
        except requests.RequestException as exc:
            raise StepError(f"Files API 请求异常：{type(exc).__name__}: {exc}") from exc

    try:
        payload = response.json()
    except ValueError:
        payload = {"raw_response": response.text}

    result = {
        "uploaded_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "files_url": files_url,
        "purpose": purpose,
        "source_file": str(path.resolve()),
        "status_code": response.status_code,
        "ok": response.ok,
        "response": payload,
        "file_id": extract_file_id(payload) if isinstance(payload, dict) else None,
    }
    report_path = Path(output_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    if not response.ok:
        raise StepError(f"Files API 上传失败：HTTP {response.status_code}\n{response.text[:3000]}")
    if not result["file_id"]:
        raise StepError("Files API 返回成功但未找到 file_id/id 字段，请根据当前火山方舟文档确认响应结构。")

    log(f"上传完成，file_id={result['file_id']}")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload a local video to Ark Files API.")
    parser.add_argument("--input", required=True, help="Local mp4 path.")
    args = parser.parse_args()

    try:
        result = upload_file(args.input)
    except StepError as exc:
        write_error_report("upload_to_ark_files", str(exc), str(exc))
        print(f"上传失败，已写入：{ERROR_REPORT}")
        return 1

    print(json.dumps({"file_id": result["file_id"], "report": str(OUTPUT_PATH)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
