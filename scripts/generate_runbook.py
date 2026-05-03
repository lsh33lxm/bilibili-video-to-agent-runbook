"""Generate concise user-facing runbook files from the model raw response."""

from __future__ import annotations

import argparse
import re
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_RESPONSE = PROJECT_ROOT / "outputs" / "model_raw_response.md"
RUNBOOK_PATH = PROJECT_ROOT / "outputs" / "runbook.md"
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


def strip_heading(text: str) -> str:
    return re.sub(r"^#+\s+.*?\n+", "", text.strip(), count=1)


def find_section(text: str, number: int) -> str:
    pattern = re.compile(rf"^##\s+{number}\.\s+.*?$", re.MULTILINE)
    match = pattern.search(text)
    if not match:
        return ""
    next_match = re.search(r"^##\s+\d+\.\s+.*?$", text[match.end() :], re.MULTILINE)
    end = match.end() + next_match.start() if next_match else len(text)
    return strip_heading(text[match.start() : end])


def first_paragraph(text: str, limit: int = 220) -> str:
    for part in re.split(r"\n\s*\n", text.strip()):
        clean = re.sub(r"\s+", " ", part).strip(" -\n")
        if clean and not clean.startswith("|") and not clean.startswith("```"):
            return clean[:limit].rstrip() + ("..." if len(clean) > limit else "")
    return "模型已解析该教程视频，请参考下方流程执行。"


def trim_lines(text: str, max_lines: int = 28) -> str:
    lines = [line.rstrip() for line in text.strip().splitlines() if line.strip()]
    if len(lines) <= max_lines:
        return "\n".join(lines)
    return "\n".join(lines[:max_lines]) + "\n\n> 内容已精简，完整细节请查看 model_raw_response.md。"


def extract_steps(section: str, max_steps: int = 8) -> str:
    if not section.strip():
        return "### Step 1：阅读教程目标\n**目的：** 明确教程要完成的本地任务。\n**操作：** 查看视频解析结果。\n**验证：** 确认需要的账号、工具和权限。"

    chunks = re.split(r"(?=^###\s+|^- Step\s+\d+|^### 步骤\s*\d+)", section, flags=re.MULTILINE)
    chunks = [chunk.strip() for chunk in chunks if chunk.strip()]
    chunks = [chunk for chunk in chunks if re.search(r"目标|目的|操作|命令|验证|expected output|verification", chunk, re.IGNORECASE)]
    if len(chunks) <= 1:
        lines = [line for line in section.splitlines() if line.strip()]
        chunks = ["\n".join(lines[i : i + 8]) for i in range(0, min(len(lines), 48), 8)]

    rendered: list[str] = []
    for index, chunk in enumerate(chunks[:max_steps], start=1):
        title_match = re.search(r"目标[：:]\s*(.+)|###\s*(.+)", chunk)
        title = (title_match.group(1) or title_match.group(2)).strip() if title_match else f"执行第 {index} 步"
        command_match = re.search(r"命令[：:]\s*`?([^`\n]+)`?", chunk)
        code_match = re.search(r"```(?:powershell|bash|shell|sh|cmd)?\s*\n([\s\S]*?)```", chunk, re.IGNORECASE)
        verify_match = re.search(r"verification check[：:]\s*(.+)|验证[：:]\s*(.+)", chunk, re.IGNORECASE)
        command = command_match.group(1).strip() if command_match else ""
        if (not command or command in {"无", "无需终端命令，图形化安装"}) and code_match:
            command = "; ".join(line.strip() for line in code_match.group(1).splitlines() if line.strip())[:160]
        if not command:
            command = "无命令，GUI 操作"
        verify = (verify_match.group(1) or verify_match.group(2)).strip() if verify_match else "检查界面或终端输出是否符合教程描述。"
        rendered.append(
            f"### Step {index}：{title}\n"
            f"**目的：** {title}\n\n"
            f"**操作：** {first_paragraph(chunk, 180)}\n\n"
            f"**验证：** `{verify}`\n\n"
            f"**命令：** `{command}`"
        )
    return "\n\n".join(rendered)


def extract_commands(section: str) -> str:
    if not section.strip():
        return "```powershell\n# 视频中未识别到确定可复制的命令\n```"
    if "```" in section:
        return trim_lines(section, 36)
    commands = []
    for line in section.splitlines():
        clean = line.strip().lstrip("-").strip()
        if clean:
            commands.append(clean.strip("`"))
    body = "\n".join(commands[:30]) or "# 视频中未识别到确定可复制的命令"
    return f"```powershell\n{body}\n```"


def simplify_timeline(section: str) -> str:
    rows = [line.strip() for line in section.splitlines() if line.strip().startswith("|")]
    parsed = []
    for row in rows:
        cols = [col.strip() for col in row.strip("|").split("|")]
        if len(cols) < 3 or set(cols[0]) <= {"-", ":"}:
            continue
        if "时间" in cols[0]:
            continue
        time_col = cols[0]
        content = cols[1] if len(cols) > 1 else ""
        importance = cols[4] if len(cols) > 4 else (cols[-2] if len(cols) > 3 else "中")
        parsed.append((time_col, content, importance))
    if not parsed:
        return "| 时间段 | 关键内容 | 重要性 |\n|---|---|---|\n| 未识别 | 模型未提取到可靠时间线 | 低 |"
    lines = ["| 时间段 | 关键内容 | 重要性 |", "|---|---|---|"]
    for time_col, content, importance in parsed[:12]:
        lines.append(f"| {time_col} | {content[:90]} | {importance} |")
    return "\n".join(lines)


def build_runbook(raw: str) -> str:
    summary = find_section(raw, 1)
    audio = find_section(raw, 2)
    visual = find_section(raw, 3)
    timeline = find_section(raw, 4)
    steps = find_section(raw, 5)
    commands = find_section(raw, 6)
    config = find_section(raw, 7)
    errors = find_section(raw, 8)

    return f"""# 视频教程解析结果

## 1. 一句话总结
{first_paragraph(summary)}

## 2. 适用环境
- 操作系统：需要人工确认，优先参考视频中的演示系统。
- 主要工具：{first_paragraph(visual or audio, 120)}
- 是否需要账号/API Key：需要时只使用占位符，不输出真实密钥。
- 是否需要 GUI 操作：是，视频包含网页或客户端操作时需要人工确认。
- 是否需要管理员权限：涉及安装、系统设置或终端权限时需要用户确认。

## 3. 最小可执行流程
{extract_steps(steps)}

## 4. 命令清单
{extract_commands(commands)}

## 5. 需要用户准备的信息
{trim_lines(config, 18) if config.strip() else "| 信息 | 用途 | 是否敏感 | 示例占位符 |\n|---|---|---|---|\n| API Key | 配置模型或第三方服务 | 是 | `<API_KEY>` |\n| 账号权限 | 登录控制台或平台 | 是 | `<ACCOUNT>` |"}

## 6. 常见错误与排查
{trim_lines(errors, 30) if errors.strip() else "### 问题 1：命令或界面与视频不一致\n**现象：** 当前环境显示不同。\n**原因：** 软件版本或平台界面变化。\n**解决：** 先核对官方文档和当前版本。\n**验证：** 重新运行对应验证命令。"}

## 7. 视频时间线
{simplify_timeline(timeline)}

## 8. 适合交给 Agent 的部分
- 适合 Codex 执行：命令行安装、配置文件修改、验证命令整理。
- 需要人工确认：账号登录、API Key、授权页面、高风险命令。
- 需要 GUI Agent：浏览器后台配置、客户端内点击、网页表单填写。
- 必须由用户手动提供：所有密钥、token、Cookie、私钥和账号凭证。
"""


def build_codex_prompt(runbook: str) -> str:
    keep = re.split(r"\n## 7\. 视频时间线", runbook)[0].strip()
    return f"""# 给 Codex 的执行 Prompt

请你根据下面的精简 Runbook，在当前本地环境中协助完成教程流程。

## 执行规则

- 先列出 3-6 个要点的执行计划。
- 每次只做小步修改。
- 不要泄露 API Key、token、Cookie、私钥或 `.env` 真实值。
- 需要密钥时，只要求用户通过环境变量或手动输入提供。
- 每完成一个关键步骤都运行验证。
- 遇到失败时，按“现象 / 假设 / 排查 / 修复 / 验证”输出。
- 不要执行明显高风险操作，遇到不确定步骤先询问用户。

## 精简 Runbook

{keep}
"""


def build_hermes_runbook(runbook: str) -> str:
    summary = first_paragraph(find_section(runbook, 1) or runbook, 180)
    steps = find_section(runbook, 3)
    errors = find_section(runbook, 6)
    return f"""# Hermes Agent 执行 Runbook

## task
{summary}

## context
- 视频来源：见 `runbook.md`
- 目标：根据教程完成本地最小可运行流程。
- 安全要求：不泄露密钥，不自动执行高风险删除、覆盖、卸载或权限修改。

## inputs
- Runbook 文件：`runbook.md`
- 用户需要提供的信息：API Key、账号、授权确认和本机路径。
- 当前环境：用户本地电脑。

## prerequisites
- 用户确认有权访问和使用该教程视频。
- 用户确认需要登录的平台和 API Key。
- 对删除、覆盖、卸载、权限修改等操作先征得用户确认。

## execution steps
{trim_lines(steps, 36)}

## troubleshooting
{trim_lines(errors, 24)}

## skill memory
- 可沉淀：环境检查、依赖安装、常见报错排查、验证命令。
- 需要人工确认：账号登录、密钥填写、GUI 授权和高风险命令。

## final report
- 已完成步骤
- 执行过的命令
- 修改过的文件
- 验证结果
- 需要用户继续确认的事项
"""


def generate(input_path: str | Path = RAW_RESPONSE, output_dir: str | Path | None = None) -> dict[str, Path]:
    source = Path(input_path)
    if not source.exists():
        raise StepError(f"模型原始输出不存在：{source}")

    target_dir = Path(output_dir) if output_dir is not None else RUNBOOK_PATH.parent
    target_dir.mkdir(parents=True, exist_ok=True)

    raw = source.read_text(encoding="utf-8")
    runbook = build_runbook(raw)
    codex_prompt = build_codex_prompt(runbook)
    hermes_runbook = build_hermes_runbook(runbook)

    paths = {
        "runbook": target_dir / "runbook.md",
        "codex_prompt": target_dir / "codex_prompt.md",
        "hermes_runbook": target_dir / "hermes_runbook.md",
        "error_report": target_dir / "error_report.md",
    }
    paths["runbook"].write_text(runbook, encoding="utf-8")
    paths["codex_prompt"].write_text(codex_prompt, encoding="utf-8")
    paths["hermes_runbook"].write_text(hermes_runbook, encoding="utf-8")
    paths["error_report"].write_text("# 错误报告\n\n本次任务未产生错误报告。\n", encoding="utf-8")

    log(f"Runbook 已写入：{paths['runbook']}")
    log(f"Codex Prompt 已写入：{paths['codex_prompt']}")
    log(f"Hermes Runbook 已写入：{paths['hermes_runbook']}")
    return {name: path.resolve() for name, path in paths.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate final runbook outputs from model raw response.")
    parser.add_argument("--input", default=str(RAW_RESPONSE))
    args = parser.parse_args()

    try:
        paths = generate(args.input)
    except StepError as exc:
        write_error_report("generate_runbook", str(exc), str(exc))
        print(f"生成失败，已写入：{ERROR_REPORT}")
        return 1

    for name, path in paths.items():
        print(f"{name}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
