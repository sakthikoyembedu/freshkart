<#
.SYNOPSIS
  Starts FreshKart Supermarket on this Windows laptop AND exposes all 4 HTML apps
  + FastAPI backend over a free public HTTPS URL (works on Android 4G/5G anywhere).

.USAGE (from freshkart\):
  .\start_4g_server.ps1
#>

$ErrorActionPreference = "Stop"

$backendDir = Join-Path $PSScriptRoot "backend"
$uvicornExe = Join-Path $backendDir ".venv\Scripts\uvicorn.exe"

if (-not (Test-Path $uvicornExe)) {
  throw "Virtualenv not found at $uvicornExe."
}

$cfCandidates = @(
  "cloudflared",
  "C:\Program Files (x86)\cloudflared\cloudflared.exe",
  "C:\Program Files\cloudflared\cloudflared.exe",
  "$env:LOCALAPPDATA\Microsoft\WinGet\Links\cloudflared.exe"
)
$cloudflared = $null
foreach ($c in $cfCandidates) {
  if (Get-Command $c -ErrorAction SilentlyContinue) { $cloudflared = $c; break }
  if (Test-Path $c) { $cloudflared = $c; break }
}
if (-not $cloudflared) {
  throw "cloudflared not found. Install with: winget install --id Cloudflare.cloudflared"
}

$mysqlSvc = Get-Service -Name "MySQL80" -ErrorAction SilentlyContinue
if ($mysqlSvc -and $mysqlSvc.Status -ne "Running") {
  Write-Host "Starting MySQL80..." -ForegroundColor Yellow
  Start-Service -Name "MySQL80"
}

# Start FastAPI backend in its own minimized window
$serverProc = Start-Process -FilePath $uvicornExe `
  -ArgumentList "app.main:app", "--host", "0.0.0.0", "--port", "8000" `
  -WorkingDirectory $backendDir `
  -WindowStyle Minimized `
  -PassThru

Start-Sleep -Seconds 3

Write-Host ""
Write-Host "=== FreshKart Laptop 4G HTTPS Server ===" -ForegroundColor Green
Write-Host "Local PC URL : http://127.0.0.1:8000/apps/"
Write-Host "Starting Cloudflare HTTPS tunnel — watch for the 'https://....trycloudflare.com' link below,"
Write-Host "then open  https://xxxx.trycloudflare.com/apps/  on your Android phone (4G/5G)." -ForegroundColor Cyan
Write-Host "Keep this window open! Press Ctrl+C to stop both tunnel and server." -ForegroundColor Gray
Write-Host ""

try {
  & $cloudflared tunnel --url http://127.0.0.1:8000
} finally {
  if ($serverProc -and -not $serverProc.HasExited) {
    Stop-Process -Id $serverProc.Id -Force -ErrorAction SilentlyContinue
  }
}
