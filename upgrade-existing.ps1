$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
& (Join-Path $Root "backend\scripts\upgrade-phase3.ps1")
Write-Host ""
Write-Host "Existing Beckmark Health database upgraded to Phase 3.1 workflow improvements." -ForegroundColor Green
