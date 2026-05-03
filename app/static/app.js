const currentResult = {
  runbook: "",
  codex_prompt: "",
  hermes_runbook: "",
  model_raw_response: "",
  error_report: "",
};

const state = {
  jobId: null,
  currentTab: "runbook",
  viewMode: "preview",
  selectedMode: "file_api",
  config: {},
  configLoaded: false,
  urlInfo: { valid: false, bv: "", part: 1, hasPartParam: false, message: "" },
  timeline: {},
  logs: [],
};

const fileNames = {
  runbook: "runbook.md",
  codex_prompt: "codex_prompt.md",
  hermes_runbook: "hermes_runbook.md",
  model_raw_response: "model_raw_response.md",
  error_report: "error_report.md",
};

const timelineSteps = [
  { key: "config", title: "检查配置", description: "确认本机 API Key 和模型设置。" },
  { key: "validate", title: "检查链接", description: "识别 B 站链接、BV 号和分 P。" },
  { key: "download", title: "下载视频", description: "调用 yt-dlp 下载你有权访问的视频。" },
  { key: "compress", title: "压缩/处理视频", description: "使用 ffmpeg 生成模型可处理的视频文件。" },
  { key: "upload", title: "上传 Files API", description: "上传视频文件并获取文件编号。" },
  { key: "analyze", title: "调用模型", description: "等待文件就绪后调用 Doubao Seed 解析。" },
  { key: "generate", title: "生成结果", description: "整理 Runbook、Codex Prompt 和 Hermes Agent Runbook。" },
  { key: "done", title: "完成", description: "结果已生成，可以复制或下载。" },
];

const stepAliases = {
  created: "config",
  file_status: "analyze",
};

const $ = (id) => document.getElementById(id);

function safeText(value) {
  return String(value || "").replace(/(ark-[A-Za-z0-9-]+|nvapi-[A-Za-z0-9-]+)/g, "<API_KEY>");
}

function escapeHtml(text) {
  return safeText(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(message) {
  const host = $("toastHost");
  const item = document.createElement("div");
  item.className = "toast";
  item.innerHTML = `<span>${escapeHtml(message)}</span><button type="button" aria-label="关闭">×</button>`;
  const close = () => item.remove();
  item.querySelector("button").addEventListener("click", close);
  host.appendChild(item);
  setTimeout(close, 3000);
}

function setMessage(id, text, isError = false) {
  const el = $(id);
  el.textContent = safeText(text || "");
  el.classList.toggle("error", Boolean(isError));
}

function statusLabel(status) {
  const labels = {
    started: "已启动",
    running: "进行中",
    completed: "已完成",
    failed: "失败",
    waiting: "等待中",
    success: "已完成",
  };
  return labels[status] || status || "未知";
}

function stepLabel(step) {
  const key = stepAliases[step] || step;
  const item = timelineSteps.find((entry) => entry.key === key);
  return item ? item.title : step || "任务";
}

function fileTypeForTab(tab) {
  if (tab === "model_raw_response") return "raw_response";
  return tab;
}

function getMaxDurationValue() {
  const value = $("defaultMaxDuration").value.trim();
  if (!value) return null;
  const seconds = Number(value);
  if (!Number.isFinite(seconds) || seconds < 1) return null;
  return Math.floor(seconds);
}

function formatDuration() {
  const duration = getMaxDurationValue();
  return duration ? `前 ${duration} 秒` : "整段视频";
}

function setLoading(button, isLoading, loadingText) {
  if (!button) return;
  if (isLoading) {
    button.dataset.originalText = button.textContent;
    button.textContent = loadingText || "处理中...";
    button.disabled = true;
  } else {
    button.textContent = button.dataset.originalText || button.textContent;
    button.disabled = false;
    delete button.dataset.originalText;
  }
}

function parseBilibiliInfo(rawUrl) {
  const value = rawUrl.trim();
  if (!value) {
    return { valid: false, bv: "", part: 1, hasPartParam: false, message: "等待输入视频链接。" };
  }

  let parsed = null;
  try {
    parsed = new URL(value);
  } catch (error) {
    try {
      parsed = new URL(`https://${value}`);
    } catch (fallbackError) {
      parsed = null;
    }
  }

  const bvMatch = value.match(/BV[a-zA-Z0-9]+/);
  const bv = bvMatch ? bvMatch[0] : "";
  const isBilibili = /(^|\.)bilibili\.com$/.test(parsed?.hostname || "") || Boolean(bv);
  if (!isBilibili || !bv) {
    return {
      valid: false,
      bv: "",
      part: 1,
      hasPartParam: false,
      message: "请输入有效的 B 站视频链接，例如 https://www.bilibili.com/video/BVxxxx?p=3",
    };
  }

  let part = 1;
  let hasPartParam = false;
  if (parsed) {
    const p = parsed.searchParams.get("p");
    if (p && Number(p) >= 1) {
      part = Math.floor(Number(p));
      hasPartParam = true;
    }
  } else {
    const pMatch = value.match(/[?&]p=(\d+)/);
    if (pMatch) {
      part = Math.max(1, Number(pMatch[1]));
      hasPartParam = true;
    }
  }

  return {
    valid: true,
    bv,
    part,
    hasPartParam,
    message: "链接格式正常，可以开始解析。",
  };
}

function updateUrlFacts() {
  const info = parseBilibiliInfo($("videoUrl").value);
  state.urlInfo = info;
  $("detectedBv").textContent = info.bv || "未识别";
  $("detectedPart").textContent = info.hasPartParam ? `已识别：第 ${info.part} P` : "未检测到分P参数，默认解析第 1 P";
  $("detectedDuration").textContent = formatDuration();
  $("videoUrlHint").textContent = info.message;
  $("videoUrlHint").style.color = info.valid || !$("videoUrl").value.trim() ? "#6b7280" : "#dc2626";
  $("videoUrl").classList.toggle("inputError", Boolean($("videoUrl").value.trim() && !info.valid));
  updateStartButtonState();
  updateOnboarding();
}

function updateSaveButtonState() {
  const filesKey = $("filesApiKey").value.trim();
  const modelKey = $("sameKeyToggle").checked ? filesKey : $("modelApiKey").value.trim();
  $("saveConfigBtn").disabled = !(state.config?.configured || (filesKey && modelKey));
}

function updateStartButtonState() {
  $("startBtn").disabled = !state.urlInfo.valid || state.jobRunning;
}

function syncModelKeyIfNeeded() {
  const same = $("sameKeyToggle").checked;
  $("modelApiKey").disabled = same;
  if (same) {
    $("modelApiKey").value = $("filesApiKey").value;
  }
  updateSaveButtonState();
}

function updateHeaderConfig(data) {
  const configured = Boolean(data.configured);
  const filesText = data.files_api_key_set ? `Files ${data.files_api_key_masked}` : "Files 未保存";
  const modelText = data.model_api_key_set ? `模型 ${data.model_api_key_masked}` : "模型 未保存";
  $("maskedKey").textContent = `${filesText} / ${modelText}`;
  $("configBadge").textContent = configured ? "已配置" : "未配置";
  $("configBadge").className = configured ? "statusPill ok" : "statusPill";
  $("headerModel").textContent = `模型名称：${data.model_name || "未配置"}`;
}

function updateOnboarding() {
  const configured = Boolean(state.config?.configured);
  const hasResult = Object.values(currentResult).some((value) => value && value.trim());
  const hasValidUrl = Boolean(state.urlInfo.valid);
  const steps = [
    { id: "stepConfig", done: configured, active: !configured },
    { id: "stepInput", done: hasValidUrl && !hasResult, active: configured && !hasValidUrl },
    { id: "stepResult", done: hasResult, active: configured && hasValidUrl && !hasResult },
  ];
  steps.forEach((step) => {
    const el = $(step.id);
    el.classList.toggle("done", step.done);
    el.classList.toggle("active", step.active);
    const dot = el.querySelector(".flowDot");
    dot.textContent = step.done ? "✓" : dot.dataset.number || dot.textContent;
    if (!dot.dataset.number && dot.textContent !== "✓") dot.dataset.number = dot.textContent;
  });
}

function renderTimeline() {
  const html = timelineSteps
    .map((step) => {
      const entry = state.timeline[step.key] || { status: "waiting", message: step.description };
      const dot = entry.status === "success" ? "✓" : entry.status === "failed" ? "!" : "";
      return `<li class="timelineItem ${entry.status}">
        <span class="timelineDot">${dot}</span>
        <div class="timelineContent">
          <strong>${escapeHtml(step.title)}</strong>
          <span>${escapeHtml(entry.message || step.description)}</span>
        </div>
      </li>`;
    })
    .join("");
  $("timeline").innerHTML = html;
}

function resetTimeline() {
  state.timeline = {};
  timelineSteps.forEach((step) => {
    state.timeline[step.key] = { status: "waiting", message: step.description };
  });
  renderTimeline();
}

function markTimeline(step, status, message) {
  const key = stepAliases[step] || step || "config";
  const index = timelineSteps.findIndex((entry) => entry.key === key);
  if (index < 0) return;

  timelineSteps.forEach((entry, entryIndex) => {
    const current = state.timeline[entry.key] || { status: "waiting", message: entry.description };
    if (status === "failed") {
      if (entryIndex < index && current.status !== "failed") {
        state.timeline[entry.key] = { ...current, status: "success" };
      }
      if (entryIndex === index) {
        state.timeline[entry.key] = { status: "failed", message };
      }
      return;
    }

    if (entryIndex < index) {
      state.timeline[entry.key] = { ...current, status: "success" };
    } else if (entryIndex === index) {
      state.timeline[entry.key] = {
        status: status === "completed" || key === "done" ? "success" : "running",
        message: message || current.message || entry.description,
      };
    }
  });
  renderTimeline();
}

function setProgress(progress, step, status, message) {
  const value = Math.max(0, Math.min(100, Number(progress) || 0));
  $("progressBar").style.width = `${value}%`;
  $("progressText").textContent = `${value}%`;
  $("currentStep").textContent = stepLabel(step);
  $("currentMessage").textContent = safeText(message || "");
  $("jobStatusPill").textContent = status === "failed" ? "失败" : status === "completed" ? "已完成" : value > 0 ? "解析中" : "未开始";
  $("jobStatusPill").className = `statusPill ${status === "failed" ? "failed" : status === "completed" ? "completed" : value > 0 ? "running" : "neutral"}`;
  markTimeline(step, status, message);
}

function appendLog(line, isError = false) {
  const text = safeText(line);
  state.logs.push(text);
  const box = $("logBox");
  box.classList.remove("emptyLog");
  box.textContent = state.logs.join("\n");
  if (isError) box.classList.add("logError");
  box.scrollTop = box.scrollHeight;
}

function clearLogDisplay() {
  state.logs = [];
  const box = $("logBox");
  box.classList.remove("logError");
  box.classList.add("emptyLog");
  box.textContent = "等待任务开始后显示实时日志。";
}

function renderInline(text) {
  return escapeHtml(text)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noreferrer">$1</a>');
}

function sanitizeHtml(html) {
  return html
    .replace(/<script[\s\S]*?>[\s\S]*?<\/script>/gi, "")
    .replace(/\son\w+="[^"]*"/gi, "")
    .replace(/\son\w+='[^']*'/gi, "")
    .replace(/javascript:/gi, "");
}

function renderTable(lines) {
  const rows = lines
    .filter((line) => !/^\|\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|?$/.test(line))
    .map((line) => line.trim().replace(/^\||\|$/g, "").split("|").map((cell) => cell.trim()));
  if (!rows.length) return "";
  const head = rows[0];
  const body = rows.slice(1);
  return `<div class="tableScroll"><table><thead><tr>${head.map((cell) => `<th>${renderInline(cell)}</th>`).join("")}</tr></thead><tbody>${body
    .map((row) => `<tr>${row.map((cell) => `<td>${renderInline(cell)}</td>`).join("")}</tr>`)
    .join("")}</tbody></table></div>`;
}

function renderMarkdown(markdownText, emptyMessage = "还没有解析结果。请先输入 B 站教程视频链接并点击“开始解析”。") {
  const text = markdownText || "";
  if (!text.trim()) {
    return `<div class="emptyState">${escapeHtml(emptyMessage)}</div>`;
  }

  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const html = [];
  let i = 0;
  let inCode = false;
  let codeLang = "";
  let codeLines = [];
  let listType = null;
  let listItems = [];

  const flushList = () => {
    if (!listType) return;
    html.push(`<${listType}>${listItems.join("")}</${listType}>`);
    listType = null;
    listItems = [];
  };

  const flushCode = () => {
    const code = escapeHtml(codeLines.join("\n"));
    html.push(`<div class="codeBlock"><button type="button" class="copyCodeBtn">复制代码</button><pre><code class="language-${escapeHtml(codeLang)}">${code}</code></pre></div>`);
    codeLines = [];
    codeLang = "";
  };

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (trimmed.startsWith("```")) {
      if (inCode) {
        flushCode();
        inCode = false;
      } else {
        flushList();
        inCode = true;
        codeLang = trimmed.replace(/^```/, "").trim() || "text";
      }
      i += 1;
      continue;
    }
    if (inCode) {
      codeLines.push(line);
      i += 1;
      continue;
    }

    if (!trimmed) {
      flushList();
      i += 1;
      continue;
    }

    if (/^\|.+\|$/.test(trimmed)) {
      flushList();
      const tableLines = [];
      while (i < lines.length && /^\|.+\|$/.test(lines[i].trim())) {
        tableLines.push(lines[i].trim());
        i += 1;
      }
      html.push(renderTable(tableLines));
      continue;
    }

    const heading = trimmed.match(/^(#{1,6})\s+(.+)$/);
    if (heading) {
      flushList();
      const level = heading[1].length;
      html.push(`<h${level}>${renderInline(heading[2])}</h${level}>`);
      i += 1;
      continue;
    }

    if (/^---+$/.test(trimmed)) {
      flushList();
      html.push("<hr />");
      i += 1;
      continue;
    }

    if (trimmed.startsWith(">")) {
      flushList();
      html.push(`<blockquote>${renderInline(trimmed.replace(/^>\s?/, ""))}</blockquote>`);
      i += 1;
      continue;
    }

    const ordered = trimmed.match(/^\d+\.\s+(.+)$/);
    const unordered = trimmed.match(/^[-*]\s+(.+)$/);
    if (ordered || unordered) {
      const type = ordered ? "ol" : "ul";
      if (listType && listType !== type) flushList();
      listType = type;
      listItems.push(`<li>${renderInline((ordered || unordered)[1])}</li>`);
      i += 1;
      continue;
    }

    flushList();
    html.push(`<p>${renderInline(trimmed)}</p>`);
    i += 1;
  }
  flushList();
  if (inCode) flushCode();
  return sanitizeHtml(html.join("\n"));
}

function updateActionState() {
  const hasText = Boolean((currentResult[state.currentTab] || "").trim());
  $("copyBtn").disabled = !hasText;
  $("downloadBtn").disabled = !hasText;
}

function renderCurrentTab() {
  const text = currentResult[state.currentTab] || "";
  const waitingForResult = state.jobRunning && !text.trim() && state.currentTab !== "error_report";
  let emptyMessage = "还没有解析结果。请先输入 B 站教程视频链接并点击“开始解析”。";
  if (state.currentTab === "error_report") {
    emptyMessage = "当前没有错误报告。";
  }
  if (state.selectedMode === "local_only" && !text.trim()) {
    emptyMessage = "仅本地预处理不会调用模型，因此不会生成模型解析结果。";
  }
  $("resultHint").textContent = state.currentTab === "model_raw_response"
    ? "这是模型原始输出，主要用于调试。普通用户建议查看 Runbook 或 Codex Prompt。"
    : "";
  $("previewBox").innerHTML = waitingForResult
    ? '<div class="skeletonDoc"><div class="skeleton skeletonTitle"></div><div class="skeleton skeletonLine"></div><div class="skeleton skeletonLine short"></div><div class="skeleton skeletonBlock"></div></div>'
    : renderMarkdown(text, emptyMessage);
  $("sourceBox").textContent = text || emptyMessage;
  $("previewBox").classList.toggle("hidden", state.viewMode !== "preview");
  $("sourceBox").classList.toggle("hidden", state.viewMode !== "source");
  $("viewToggleBtn").textContent = state.viewMode === "preview" ? "查看 Markdown 源码" : "富文本预览";
  updateActionState();
  updateOnboarding();
}

async function loadConfig() {
  try {
    const res = await fetch("/api/config/status");
    const data = await res.json();
    state.config = data;
    state.configLoaded = true;
    $("modelName").value = data.model_name || "ep-20260430145051-bnhk8";
    $("baseUrl").value = data.base_url || "https://ark.cn-beijing.volces.com/api/v3";
    $("defaultMaxDuration").value = data.default_max_duration ?? "";
    $("defaultResolution").value = data.default_resolution || "720p";
    $("fileWaitTimeout").value = data.file_wait_timeout || 600;
    updateHeaderConfig(data);
    updateUrlFacts();
    updateSaveButtonState();
  } catch (error) {
    showToast("配置状态读取失败，请确认本地服务正常运行。");
  }
}

async function saveConfig() {
  const duration = getMaxDurationValue();
  const filesKey = $("filesApiKey").value.trim();
  const modelKey = $("sameKeyToggle").checked ? filesKey : $("modelApiKey").value.trim();
  const body = {
    files_api_key: filesKey,
    model_api_key: modelKey,
    model_name: $("modelName").value.trim(),
    base_url: $("baseUrl").value.trim(),
    default_max_duration: duration,
    default_resolution: $("defaultResolution").value,
    file_wait_timeout: Number($("fileWaitTimeout").value || 600),
  };

  setLoading($("saveConfigBtn"), true, "正在保存...");
  try {
    const res = await fetch("/api/config/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();
    state.config = data;
    $("filesApiKey").value = "";
    $("modelApiKey").value = "";
    $("sameKeyToggle").checked = false;
    syncModelKeyIfNeeded();
    updateHeaderConfig(data);
    updateUrlFacts();
    setMessage("configMessage", "配置已保存到本机。");
    showToast("保存配置成功");
  } catch (error) {
    setMessage("configMessage", `保存失败：${safeText(error.message || error)}`, true);
    showToast("保存配置失败");
  } finally {
    setLoading($("saveConfigBtn"), false);
    updateSaveButtonState();
  }
}

async function testConfig() {
  setMessage("configMessage", "正在测试连接...");
  setLoading($("testConfigBtn"), true, "测试中...");
  try {
    const res = await fetch("/api/config/test", { method: "POST" });
    const data = await res.json();
    const message = data.success ? data.message : `${data.message}\n${data.detail || ""}`;
    setMessage("configMessage", message, !data.success);
    showToast(data.success ? "测试连接成功" : "测试连接失败");
  } catch (error) {
    setMessage("configMessage", "连接失败：本地服务或网络异常。", true);
    showToast("测试连接失败");
  } finally {
    setLoading($("testConfigBtn"), false);
  }
}

function resetResults() {
  Object.keys(currentResult).forEach((key) => {
    currentResult[key] = "";
  });
  renderCurrentTab();
}

async function startAnalysis() {
  updateUrlFacts();
  if (!state.urlInfo.valid) {
    showToast("请先输入有效的 B 站视频链接");
    return;
  }

  $("errorBox").classList.add("hidden");
  $("errorBox").textContent = "";
  resetResults();
  clearLogDisplay();
  resetTimeline();
  state.jobRunning = true;
  updateStartButtonState();

  const body = {
    url: $("videoUrl").value.trim(),
    part: state.urlInfo.part || 1,
    mode: state.selectedMode,
    max_duration: getMaxDurationValue(),
    resolution: $("defaultResolution").value || "720p",
  };

  setProgress(1, "created", "running", "正在创建解析任务...");
  appendLog(`任务准备中：${state.selectedMode === "file_api" ? "完整解析" : "仅本地预处理"}，${formatDuration()}。`);

  try {
    const res = await fetch("/api/analyze/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(await res.text());
    const data = await res.json();
    state.jobId = data.job_id;
    $("jobIdLabel").textContent = `任务编号：${state.jobId}`;
    appendLog(`任务已启动：${state.jobId}`);
    showToast("开始解析");
    connectEvents(state.jobId);
  } catch (error) {
    const message = `启动失败：${safeText(error.message || error)}`;
    $("errorBox").textContent = message;
    $("errorBox").classList.remove("hidden");
    appendLog(message, true);
    setProgress(100, "created", "failed", "任务启动失败，请检查配置和链接。");
    state.jobRunning = false;
    updateStartButtonState();
    showToast("解析启动失败");
  }
}

function handleProgressEvent(data) {
  const message = safeText(data.message || "");
  const progress = Number(data.progress || 0);
  setProgress(progress, data.step, data.status, message);
  appendLog(`[${data.timestamp}] ${stepLabel(data.step)} · ${statusLabel(data.status)} · ${message}`, data.status === "failed");
}

function connectEvents(jobId) {
  const source = new EventSource(`/api/analyze/${jobId}/events`);
  source.onmessage = async (event) => {
    const data = JSON.parse(event.data);
    handleProgressEvent(data);
    if (data.status === "failed") {
      $("errorBox").textContent = safeText(data.message);
      $("errorBox").classList.remove("hidden");
      state.jobRunning = false;
      updateStartButtonState();
      source.close();
      await loadResult(jobId, "failed", data.message);
      showToast("解析失败");
    }
    if (data.status === "completed") {
      state.jobRunning = false;
      updateStartButtonState();
      source.close();
      await loadResult(jobId, "completed");
      showToast("解析完成");
    }
  };
  source.onerror = () => {
    appendLog("实时进度连接中断，可刷新页面或查看输出目录中的结果。", true);
    state.jobRunning = false;
    updateStartButtonState();
    source.close();
  };
}

async function loadResult(jobId, finalStatus = "", failureMessage = "") {
  try {
    const res = await fetch(`/api/analyze/${jobId}/result`);
    if (!res.ok) return;
    const data = await res.json();
    Object.assign(currentResult, data.files || {});
    if (!currentResult.runbook && data.files?.local_only_report) {
      currentResult.runbook = data.files.local_only_report;
    }
    if (finalStatus === "failed" && !currentResult.runbook) {
      currentResult.runbook = `# 解析失败\n\n${failureMessage || "任务失败，请查看错误报告。"}\n\n建议先检查 API Key、模型名称、接口地址、B 站视频是否可访问，以及文件处理等待时间。`;
    }
    renderCurrentTab();
  } catch (error) {
    appendLog("结果读取失败，请稍后重试或查看 outputs/jobs 目录。", true);
  }
}

async function copyText(text) {
  if (!text) {
    showToast("当前内容为空，无法复制");
    return false;
  }
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      textarea.setAttribute("readonly", "");
      textarea.style.position = "fixed";
      textarea.style.left = "-9999px";
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      document.body.removeChild(textarea);
    }
    showToast("已复制到剪贴板");
    return true;
  } catch (error) {
    showToast("复制失败，请手动选择文本复制");
    return false;
  }
}

function copyCurrentTab() {
  return copyText(currentResult[state.currentTab] || "");
}

function copyCodeBlock(button) {
  const block = button.closest(".codeBlock");
  const code = block ? block.querySelector("code") : null;
  return copyText(code ? code.textContent : "");
}

function copyLog() {
  return copyText(state.logs.join("\n"));
}

async function downloadMarkdown(filename, markdownText) {
  if (!markdownText) {
    showToast("当前内容为空，无法下载");
    return;
  }
  try {
    const blob = new Blob([markdownText], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
    showToast("开始下载 Markdown");
  } catch (error) {
    showToast("下载失败，请稍后重试");
  }
}

async function downloadCurrentTab() {
  const text = currentResult[state.currentTab] || "";
  if (!text) {
    showToast("当前内容为空，无法下载");
    return;
  }
  const filename = fileNames[state.currentTab] || "result.md";
  if (state.jobId) {
    try {
      const type = fileTypeForTab(state.currentTab);
      const res = await fetch(`/api/analyze/${state.jobId}/download/${type}`);
      if (res.ok) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        URL.revokeObjectURL(url);
        showToast("开始下载 Markdown");
        return;
      }
    } catch (error) {
      // Use the local Blob fallback below.
    }
  }
  await downloadMarkdown(filename, text);
}

function setActiveTab(button) {
  document.querySelectorAll(".tab").forEach((tab) => tab.classList.remove("active"));
  button.classList.add("active");
  state.currentTab = button.dataset.tab;
  renderCurrentTab();
}

function setMode(button) {
  document.querySelectorAll(".segment").forEach((segment) => segment.classList.remove("active"));
  button.classList.add("active");
  state.selectedMode = button.dataset.mode || "file_api";
  renderCurrentTab();
}

function bindEvents() {
  $("heroConfigBtn").addEventListener("click", () => $("configCard").scrollIntoView({ behavior: "smooth", block: "start" }));
  $("heroFlowBtn").addEventListener("click", () => $("workflow").scrollIntoView({ behavior: "smooth", block: "start" }));
  $("sameKeyToggle").addEventListener("change", syncModelKeyIfNeeded);
  $("filesApiKey").addEventListener("input", () => {
    syncModelKeyIfNeeded();
    updateSaveButtonState();
  });
  $("modelApiKey").addEventListener("input", updateSaveButtonState);
  $("defaultMaxDuration").addEventListener("input", updateUrlFacts);
  $("videoUrl").addEventListener("input", updateUrlFacts);
  $("saveConfigBtn").addEventListener("click", saveConfig);
  $("testConfigBtn").addEventListener("click", testConfig);
  $("startBtn").addEventListener("click", startAnalysis);
  $("copyBtn").addEventListener("click", copyCurrentTab);
  $("downloadBtn").addEventListener("click", downloadCurrentTab);
  $("copyLogBtn").addEventListener("click", copyLog);
  $("clearLogBtn").addEventListener("click", clearLogDisplay);
  $("viewToggleBtn").addEventListener("click", () => {
    state.viewMode = state.viewMode === "preview" ? "source" : "preview";
    renderCurrentTab();
  });
  document.querySelector(".results").addEventListener("click", (event) => {
    if (event.target.classList.contains("copyCodeBtn")) {
      copyCodeBlock(event.target);
    }
    if (event.target.classList.contains("tab")) {
      setActiveTab(event.target);
    }
  });
  document.querySelectorAll(".segment").forEach((button) => {
    button.addEventListener("click", () => setMode(button));
  });
}

bindEvents();
$("saveConfigBtn").disabled = true;
$("startBtn").disabled = true;
resetTimeline();
clearLogDisplay();
renderCurrentTab();
loadConfig();
