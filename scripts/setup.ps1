<#
.SYNOPSIS
    Phase 1 Host Setup Script for Windows PowerShell (No Docker).
#>
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"

Write-Host "=== LGPSM Agentic CMS Generator - Windows Setup ===" -ForegroundColor Cyan

# 1. Backend Python virtual environment
Set-Location $BackendDir
if (-not (Test-Path ".venv")) {
    Write-Host "[1/5] Creating Python virtual environment in backend\.venv..."
    python -m venv .venv
} else {
    Write-Host "[1/5] Reusing existing backend\.venv..."
}

$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
Write-Host "[2/5] Installing Python dependencies..."
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r requirements.txt

Write-Host "[3/5] Installing native Playwright Chromium browser (for Phase 2+)..."
& $VenvPython -m playwright install chromium

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created backend\.env from .env.example. Populate MONGODB_URI and secrets before starting." -ForegroundColor Yellow
}

# 2. Frontend npm dependencies
Set-Location $FrontendDir
Write-Host "[4/5] Installing frontend Node.js dependencies..."
npm install

if (-not (Test-Path ".env.local") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env.local"
    Write-Host "Created frontend\.env.local from .env.example." -ForegroundColor Yellow
}

Set-Location $RootDir
Write-Host "[5/5] Setup complete! Run scripts\start-backend.ps1 and scripts\start-frontend.ps1." -ForegroundColor Green
