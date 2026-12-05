$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RootDir "backend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Virtual environment not found. Run scripts\setup.ps1 first."
}

Set-Location $BackendDir
Write-Host "Starting LGPSM Agentic CMS Backend on http://localhost:8000 ..." -ForegroundColor Cyan
& $VenvPython run.py
