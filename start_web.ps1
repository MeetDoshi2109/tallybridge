# Starts the TallyBridge full-stack website on http://127.0.0.1:8765
# (Serves both the FastAPI backend and the built React web frontend)

# NOTE: external programs (npm, uvicorn) write progress to stderr. With
# ErrorActionPreference="Stop" PowerShell 5 treats that as a fatal error and
# aborts the script, so we run with "Continue" and check exit codes explicitly.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

$WebDir = Join-Path $Root "apps\web"
$WebDist = Join-Path $WebDir "dist"
$IndexHtml = Join-Path $WebDist "index.html"

$DefaultPort = 8765

function Test-PortInUse([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $client.Connect('127.0.0.1', $Port)
        $client.Close()
        return $true
    } catch {
        if ($client) { $client.Close() }
        return $false
    }
}

function Test-TallyBridge([int]$Port) {
    # True when the port is answering our own health check.
    try {
        $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/v1/health" -TimeoutSec 3
        return ($r.success -eq $true -and $r.data.status -eq 'ok')
    } catch {
        return $false
    }
}

# Pick a port. If 8765 is taken we always fall back to a free port so this
# script reliably starts THIS copy of the app, rather than attaching to another
# (possibly older) TallyBridge instance that happens to be holding the port.
$Port = $DefaultPort
if (Test-PortInUse $Port) {
    if (Test-TallyBridge $Port) {
        Write-Host "A TallyBridge instance is already running at http://127.0.0.1:$Port" -ForegroundColor Yellow
        Write-Host "(It may be an older build, so this copy will start on another port.)" -ForegroundColor DarkGray
    } else {
        Write-Host "Port $DefaultPort is in use by another program." -ForegroundColor Yellow
    }
    $Port = $DefaultPort + 1
    while ((Test-PortInUse $Port) -and $Port -lt ($DefaultPort + 35)) { $Port++ }
    Write-Host "Using http://127.0.0.1:$Port instead." -ForegroundColor Yellow
}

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
    try {
        if (-not (Test-Path (Join-Path $WebDir "node_modules"))) { npm install }
        npm run build
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Web build failed (exit $LASTEXITCODE)." -ForegroundColor Red
            exit $LASTEXITCODE
        }
    } finally {
        Pop-Location
    }
} else {
    Write-Host "Web frontend is up to date." -ForegroundColor DarkGray
}

$Python = Join-Path $Root "engine\venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

Write-Host "Starting TallyBridge Website at http://127.0.0.1:$Port ..." -ForegroundColor Green
Push-Location (Join-Path $Root "engine")
try {
    & $Python -m uvicorn app.main:app --host 127.0.0.1 --port $Port
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
