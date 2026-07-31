$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if (-not (Test-Path ".venv")) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -m venv .venv
    }
    elseif (Get-Command python -ErrorAction SilentlyContinue) {
        python -m venv .venv
    }
    else {
        throw "Python was not found. Install Python 3.11 or newer, then run this script again."
    }
}

$Python = Join-Path $PWD ".venv\Scripts\python.exe"
& $Python -m pip install --upgrade pip
& $Python -m pip install -r requirements.txt

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Change SECRET_KEY before production." -ForegroundColor Yellow
}

& $Python -m alembic upgrade head
& $Python -m app.db.seed
& $Python -m app.db.phase3_seed

Write-Host "" 
Write-Host "Backend setup completed." -ForegroundColor Green
Write-Host "Run: .\scripts\start.ps1"
