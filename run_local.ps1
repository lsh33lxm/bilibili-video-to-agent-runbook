$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot
$url = "http://127.0.0.1:8000"

Write-Host ""
Write-Host "Bilibili Video to Agent Runbook - Local Tool" -ForegroundColor Cyan
Write-Host ""

$existingServer = Get-NetTCPConnection -LocalAddress "127.0.0.1" -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($existingServer) {
    Write-Host "Local service is already running. Opening browser..." -ForegroundColor Green
    Start-Process $url
    Write-Host "If the browser does not open, visit: $url"
    Read-Host "Press Enter to exit"
    exit 0
}

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python was not found. Please install Python 3.10 or newer." -ForegroundColor Red
    Write-Host "Download: https://www.python.org/downloads/"
    Read-Host "Press Enter to exit"
    exit 1
}

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "[1/4] Creating local Python environment..."
    python -m venv .venv
} else {
    Write-Host "[1/4] Local Python environment found."
}

$pythonExe = ".\.venv\Scripts\python.exe"

Write-Host "[2/4] Checking dependencies..."
& $pythonExe -c "import fastapi, uvicorn, requests, dotenv, pydantic" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "     Installing requirements.txt..."
    & $pythonExe -m pip install -r requirements.txt
} else {
    Write-Host "     Dependencies are ready."
}

Write-Host "[3/4] Opening browser..."
Start-Process $url

Write-Host "[4/4] Starting local service: $url" -ForegroundColor Green
Write-Host ""
Write-Host "Keep this window open while using the web page."
Write-Host "If the browser does not open, visit: $url"
Write-Host "To stop the service, press Ctrl+C in this window."
Write-Host ""

& $pythonExe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

Write-Host ""
Write-Host "Local service stopped."
Read-Host "Press Enter to exit"
