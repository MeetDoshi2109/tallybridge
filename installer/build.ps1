# TallyBridge installer build
# Produces installer\dist\TallyBridge-Setup.exe
#
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1
#
# Uses a private build environment so your project virtual environments are
# left untouched. Prefers Python 3.12/3.11/3.10 when available and falls back
# to whatever "py"/"python" resolves to.

$ErrorActionPreference = "Continue"

$InstallerDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Repo         = Split-Path -Parent $InstallerDir
$BuildVenv    = Join-Path $InstallerDir ".buildvenv"
$BuildPython  = Join-Path $BuildVenv "Scripts\python.exe"

function Write-Step($text) { Write-Host "==> $text" -ForegroundColor Cyan }

# 1. Locate a Python to build with (prefer 3.12, then older, then default)
Write-Step "Locating Python for the build"
$PyExe = $null
$PyPre = @()
foreach ($tag in @("3.12", "3.11", "3.10", "3")) {
    $null = & py "-$tag" -c "import sys" 2>&1
    if ($LASTEXITCODE -eq 0) { $PyExe = "py"; $PyPre = @("-$tag"); break }
}
if (-not $PyExe) {
    $cand = Get-Command python -ErrorAction SilentlyContinue
    if ($cand) { $PyExe = $cand.Source; $PyPre = @() }
}
if (-not $PyExe) {
    throw "Python 3.9+ is required to build the installer. Install it from https://www.python.org/downloads/ and try again."
}
Write-Host "    Using: $PyExe $($PyPre -join ' ')"
& $PyExe @PyPre -c "import sys; print('    Python', sys.version)"

# 2. Create / reuse the build environment
if (-not (Test-Path $BuildPython)) {
    Write-Step "Creating build environment"
    & $PyExe @PyPre -m venv $BuildVenv
}

# 3. Install PyInstaller
Write-Step "Installing PyInstaller"
& $BuildPython -m pip install --upgrade pip wheel | Out-Null
& $BuildPython -m pip install --upgrade "pyinstaller>=6.10"
if ($LASTEXITCODE -ne 0) {
    throw "Could not install PyInstaller. Check your internet connection and try again."
}

# 4. Build the web frontend
# Rebuilt here so the copy committed under apps/web/dist (and bundled into the
# installer) is always current. Committing it lets an already-installed app pick
# up UI changes on update instead of being stuck on the UI baked into the .exe.
Write-Step "Building the web frontend"
$WebDir = Join-Path $Repo "apps\web"
$Npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $Npm) {
    $Npm = (Get-Command npm -ErrorAction SilentlyContinue).Source
}
if (-not $Npm) {
    throw "Node.js/npm is required to build the web frontend. Install it from https://nodejs.org/ and try again."
}
Push-Location $WebDir
try {
    if (Test-Path (Join-Path $WebDir "package-lock.json")) {
        & $Npm ci
        if ($LASTEXITCODE -ne 0) {
            Write-Host "    npm ci failed; falling back to npm install" -ForegroundColor Yellow
            & $Npm install
        }
    } else {
        & $Npm install
    }
    if ($LASTEXITCODE -ne 0) { throw "Could not install the web frontend dependencies." }

    & $Npm run build
    if ($LASTEXITCODE -ne 0) { throw "The web frontend build failed." }
} finally {
    Pop-Location
}
if (-not (Test-Path (Join-Path $WebDir "dist\index.html"))) {
    throw "Web build finished but apps\web\dist\index.html was not produced."
}
Write-Host "    Frontend built: apps\web\dist" -ForegroundColor Green

# 5. Build the installer (spec bundles engine + web dist + launcher)
Write-Step "Building TallyBridge-Setup.exe"
Push-Location $InstallerDir
try {
    & $BuildPython -m PyInstaller --noconfirm --clean "TallyBridge.spec"
} finally {
    Pop-Location
}

$Out = Join-Path $InstallerDir "dist\TallyBridge-Setup.exe"
Write-Host ""
if (Test-Path $Out) {
    $sizeMb = [math]::Round((Get-Item $Out).Length / 1MB, 1)
    Write-Host "Done. Installer: $Out ($sizeMb MB)" -ForegroundColor Green
} else {
    throw "Build finished but the installer was not found at $Out"
}
