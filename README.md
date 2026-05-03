# B站教程视频转 Agent Runbook 本地工具

这是一个运行在本地电脑上的小工具。它可以把 B 站教程视频链接转换成适合 Agent 执行的 Runbook，并生成可以复制给 Codex 或 Hermes Agent 的提示词。

## 适合谁

适合不想敲复杂命令、希望通过网页界面完成视频解析的新手用户。你只需要在自己的电脑上启动服务，打开网页，填写自己的火山方舟 API Key，再粘贴 B 站链接开始解析。

## 它能做什么

- 保存本机 API 配置
- 测试火山方舟连接
- 输入 B 站视频链接
- 自动下载和压缩视频
- 上传 Ark Files API
- 调用 Doubao Seed 多模态模型
- 生成 Runbook
- 生成 Codex Prompt
- 生成 Hermes Agent Runbook
- 下载 Markdown 结果

## 它不能做什么

- 不能解析所有 B 站视频
- 不能绕过登录、会员、付费、私密或 DRM 限制
- 不能保证模型输出完全正确
- 不能自动替你公开分发视频
- 不提供云端服务
- 不支持多人账号系统

## 安装依赖

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

如果本机没有系统级 ffmpeg，项目会优先使用 `imageio-ffmpeg` 自带的 ffmpeg。`yt-dlp` 也会通过 `requirements.txt` 安装。

## 启动本地网页

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

或者：

```powershell
.\run_local.ps1
```

也可以双击：

```text
run_local.bat
```

默认只绑定 `127.0.0.1`，不会对局域网或公网开放。

## 打开网页

```text
http://127.0.0.1:8000
```

## 如何填写初始化配置

普通用户需要填写两个 API Key 输入框：

- Files API Key：用于你的账号下 Files API 配置和未来正式同空间使用。
- 模型 API Key：用于调用 Doubao Seed 多模态模型；当前灰度测试期，待解析视频也会优先用这个 Key 上传，确保模型能看到 `file_id`。

当前测试期比较特殊：你的模型 API Key 是官方给的灰度测试 Key，Files API Key 是你自己账号下的 Key，所以两者可能不同。真实测试中，如果用 Files API Key 上传、再用模型 API Key 解析，模型可能看不到这个 `file_id` 并返回 `ResourceNotFound`。因此本地网页工具会用模型 API Key 上传待解析视频。后续模型正式上线后，如果同一个 Key 同时具备文件上传和模型推理权限，两个输入框填一样即可。

API Key 只会保存到本机 `config.local.json`，并用于本机 FastAPI 进程调用。页面不会完整显示 API Key，只会显示类似 `****abcd` 的遮罩。

模型名称和接口地址已经有默认值，不懂可以不用改。只有需要更换模型或服务地址时，才打开高级设置。

默认值：

- 模型名称：`ep-20260430145051-bnhk8`
- 接口地址（Base URL）：`https://ark.cn-beijing.volces.com/api/v3`
- 默认截取时长：`300`
- 默认清晰度：`720p`
- 文件处理最长等待时间：`600` 秒

说明：如果出现 `ResourceNotFound`，通常表示上传文件和模型解析不在同一资源空间。测试期请确认模型 API Key 也具备上传文件权限；正式上线后通常可以把两个 Key 填成同一个。

## 如何输入 B 站链接

在“视频解析”区域粘贴链接，例如：

```text
https://www.bilibili.com/video/BVxxxx?p=3
```

然后填写分 P 编号。默认是 `1`。如果链接里已经有 `p=3`，你也可以把分 P 编号填成 `3`。

解析模式：

- `file_api`：自动下载、压缩、上传 Files API 并解析
- `local_only`：只下载和压缩，不调用模型，适合先测试下载链路

## 如何查看解析进度

页面会显示：

- 当前 job_id
- 总进度条
- 当前步骤
- 实时日志
- 错误提示区

进度展示使用 SSE，也就是 Server-Sent Events。如果浏览器或网络导致 SSE 中断，任务文件仍会写入 `outputs/jobs/{job_id}/`。

## 如何复制 Codex Prompt

任务完成后，切换到 “Codex Prompt” 标签页，点击“复制当前内容”。页面复制的是原始 Markdown 文本，不是富文本 HTML。

## 如何下载 Markdown 文件

任务完成后，切换到对应标签页，点击“下载 Markdown”。

支持下载：

- Runbook
- Codex Prompt
- Hermes Agent Runbook
- 原始模型输出
- 错误报告

结果区默认显示富文本预览。你也可以点击“查看 Markdown 源码”切换到源码视图。

## 输出结果保存在哪里

每个任务都会保存到：

```text
outputs/jobs/{job_id}/
```

常见文件：

```text
runbook.md
codex_prompt.md
hermes_runbook.md
model_raw_response.md
error_report.md
progress.log
metadata.json
upload_result.json
```

## 常见错误

### API Key 未配置

请先在网页顶部填写 Files API Key 和模型 API Key，并点击“保存配置”。

### API Key 错误

点击“测试连接”。如果失败，请确认模型 API Key 是否复制完整、是否有模型调用权限。

### 模型名称错误

打开高级设置，确认“模型名称”是否是你火山方舟里可用的模型名称。

### Base URL 错误

接口地址（Base URL）默认是：

```text
https://ark.cn-beijing.volces.com/api/v3
```

如果你误填成完整的 `/chat/completions`，后端会自动识别，不会重复拼接。

### ffmpeg 未安装

项目会优先使用 `imageio-ffmpeg`。如果仍失败，请重新安装依赖：

```powershell
pip install -r requirements.txt
```

### yt-dlp 未安装

```powershell
pip install -r requirements.txt
```

### yt-dlp 下载失败

可能原因：视频需要登录、网络不稳定、yt-dlp 版本过旧，或该视频不允许下载。请先确认链接可以在浏览器中正常播放。

### B 站视频需要登录

本工具不会绕过登录、会员、付费、私密或 DRM 限制。请只处理你有权访问和用于测试的视频。

### 视频太大

可以在页面中设置截取时长，例如 `300` 秒，先跑小片段验证链路。长视频解析成本和等待时间都会更高。

### 文件一直处于 processing

视频上传到 Files API 后，服务端需要先处理文件。小视频通常几十秒内完成，长视频或服务繁忙时可能更久。页面会显示“第几次检查”和当前状态。若超时，请在高级设置里把“文件处理最长等待时间”调大，例如 `900` 或 `1200` 秒。

### Ark Files API 上传失败

请检查 API Key、网络连接、Files API 权限和视频文件大小。

### 模型调用失败

请检查模型名称、接口地址、API Key 权限，或稍后重试。测试模型可能存在限流或服务过载。

### 网络连接失败

请检查本机网络、代理和火山方舟服务状态。

## 如何清理临时文件

解析结果保存在：

```text
outputs/jobs/
```

你可以手动删除不需要的 job 文件夹。下载的视频和压缩后的视频只作为本地临时分析材料，不要公开分发。

## 安全说明

- 这个工具只在本地运行
- FastAPI 默认绑定 `127.0.0.1`
- 不做用户系统
- 不做数据库
- 不上传配置到任何第三方服务
- API Key 只保存在本机 `config.local.json` 或 `.env`
- API Key 不完整返回前端
- API Key 不写入日志
- API Key 不写入错误报告
- API Key 不写入 README
- `config.local.json`、`.env`、`outputs/jobs/` 已加入 `.gitignore`
- 不绕过 B 站会员、付费、私密、DRM 或其他访问限制
- 只处理用户有权访问和用于测试的视频
