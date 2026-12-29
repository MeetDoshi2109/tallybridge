# Starts the TallyBridge full-stack website on http://127.0.0.1:8765
# (Serves both the FastAPI backend and the built React web frontend)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

$WebDist = Join-Path $Root "apps\web\dist"
if (-not (Test-Path $WebDist)) {
    Write-Host "Building web frontend..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "apps\web")
    npm install
    npm run build
    Pop-Location
}

$Python = Join-Path $Root "engine\venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

Write-Host "Starting TallyBridge Website at http://127.0.0.1:8765 ..." -ForegroundColor Green
Push-Location (Join-Path $Root "engine")
& $Python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
Pop-Location
