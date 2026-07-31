$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$Python = Join-Path $PWD ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

& $Python -m pip install -r requirements.txt
& $Python -m alembic upgrade head
& $Python -m app.db.seed
& $Python -m app.db.phase3_seed
& $Python -m pytest -q

Write-Host ""
Write-Host "Phase 3.1 upgrade completed without deleting the existing database." -ForegroundColor Green
Write-Host "Alembic revision: 20260730_0003"
