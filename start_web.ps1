# Starts the TallyBridge full-stack website on http://127.0.0.1:8765
# (Serves both the FastAPI backend and the built React web frontend)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

$WebDir = Join-Path $Root "apps\web"
$WebDist = Join-Path $WebDir "dist"
$IndexHtml = Join-Path $WebDist "index.html"

# Rebuild the frontend when the bundle is missing or older than the sources
$NeedsBuild = -not (Test-Path $IndexHtml)
if (-not $NeedsBuild) {
    $distTime = (Get-Item $IndexHtml).LastWriteTime
    $sources = @(
        (Join-Path $WebDir "src"),
        (Join-Path $WebDir "index.html"),
        (Join-Path $WebDir "package.json"),
        (Join-Path $WebDir "vite.config.ts"),
        (Join-Path $WebDir "tailwind.config.js"),
        (Join-Path $WebDir "postcss.config.js")
    )
    $newest = Get-ChildItem -Path $sources -Recurse -File -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($newest -and $newest.LastWriteTime -gt $distTime) { $NeedsBuild = $true }
}

if ($NeedsBuild) {
    Write-Host "Building web frontend..." -ForegroundColor Cyan
    Push-Location $WebDir
    if (-not (Test-Path (Join-Path $WebDir "node_modules"))) { npm install }
    npm run build
    Pop-Location
} else {
    Write-Host "Web frontend is up to date." -ForegroundColor DarkGray
}

$Python = Join-Path $Root "engine\venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

Write-Host "Starting TallyBridge Website at http://127.0.0.1:8765 ..." -ForegroundColor Green
Push-Location (Join-Path $Root "engine")
& $Python -m uvicorn app.main:app --host 127.0.0.1 --port 8765
Pop-Location
