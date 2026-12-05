$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$FrontendDir = Join-Path $RootDir "frontend"

Set-Location $FrontendDir
Write-Host "Starting LGPSM Agentic CMS Frontend on http://localhost:3000 ..." -ForegroundColor Cyan
npm run dev
