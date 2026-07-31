$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
& (Join-Path $Root "backend\scripts\setup.ps1")
Write-Host ""
Write-Host "Beckmark Health Phase 3.1 setup completed." -ForegroundColor Green
Write-Host "Run .\start-all.ps1 to start the backend and frontend."
