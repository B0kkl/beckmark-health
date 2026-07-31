$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$Python = Join-Path $PWD ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

if (Test-Path "beckmark_health.db") {
    Remove-Item "beckmark_health.db" -Force
}

& $Python -m alembic upgrade head
& $Python -m app.db.seed
& $Python -m app.db.phase3_seed
Write-Host "Demonstration database reset successfully." -ForegroundColor Green
