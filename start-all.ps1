$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendScript = Join-Path $Root "backend\scripts\start.ps1"
$FrontendScript = Join-Path $Root "frontend\scripts\start.ps1"

Start-Process powershell -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$BackendScript`"")
Start-Sleep -Seconds 3
Start-Process powershell -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$FrontendScript`"")
Start-Sleep -Seconds 2
Start-Process "http://127.0.0.1:5500/index.html"
