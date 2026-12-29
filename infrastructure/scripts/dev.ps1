# Start both the engine and desktop in development mode
# Run from repo root: .\infrastructure\scripts\dev.ps1

Write-Host "Starting TallyBridge development environment..." -ForegroundColor Cyan

# Start engine in a new window
Start-Process powershell -ArgumentList "-NoExit", "-Command", `
  "cd '$PWD\engine'; .\venv\Scripts\Activate.ps1; uvicorn app.main:app --host 127.0.0.1 --port 8765 --reload"

# Give engine a moment to start
Start-Sleep -Seconds 2

# Start desktop
Set-Location apps\desktop
npm run electron:dev
