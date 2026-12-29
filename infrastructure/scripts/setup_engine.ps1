# TallyBridge Engine — Windows development setup
# Run from the repo root: .\infrastructure\scripts\setup_engine.ps1

Write-Host "Setting up TallyBridge engine..." -ForegroundColor Cyan

Set-Location engine

# Create virtual environment
python -m venv venv
Write-Host "Virtual environment created." -ForegroundColor Green

# Activate and install dependencies
.\venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt

# Create upload and temp directories
New-Item -ItemType Directory -Force -Path uploads | Out-Null
New-Item -ItemType Directory -Force -Path temp    | Out-Null

# Copy env template
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host ".env created from template." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Engine setup complete." -ForegroundColor Green
Write-Host "Start with: uvicorn app.main:app --host 127.0.0.1 --port 8765" -ForegroundColor Cyan

Set-Location ..
