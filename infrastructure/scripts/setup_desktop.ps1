# TallyBridge Desktop — Windows development setup
# Run from the repo root: .\infrastructure\scripts\setup_desktop.ps1

Write-Host "Setting up TallyBridge desktop app..." -ForegroundColor Cyan

Set-Location apps\desktop

npm install

Write-Host ""
Write-Host "Desktop setup complete." -ForegroundColor Green
Write-Host "Start dev server: npm run electron:dev" -ForegroundColor Cyan

Set-Location ..\..
