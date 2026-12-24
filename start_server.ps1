<#
.SYNOPSIS
  Starts FreshKart Supermarket on this Windows laptop as a local/LAN server.
  Serves FastAPI (/api/v1), Swagger (/docs), and all 4 HTML portals (/apps/) on port 8000.

.USAGE (from freshkart\):
  .\start_server.ps1
#>

$ErrorActionPreference = "Stop"

$backendDir = Join-Path $PSScriptRoot "backend"
$uvicornExe = Join-Path $backendDir ".venv\Scripts\uvicorn.exe"

if (-not (Test-Path $uvicornExe)) {
  throw "Virtualenv not found at $uvicornExe. Run 'py -m venv .venv' and 'pip install -r requirements.txt' in backend\."
}

# Ensure local MySQL80 is running (may require Administrator if stopped)
$mysqlSvc = Get-Service -Name "MySQL80" -ErrorAction SilentlyContinue
if ($mysqlSvc -and $mysqlSvc.Status -ne "Running") {
  Write-Host "Starting MySQL80 service..." -ForegroundColor Yellow
  Start-Service -Name "MySQL80"
}

$lanIp = (
  Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
  Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.PrefixOrigin -ne "WellKnown" } |
  Select-Object -First 1 -ExpandProperty IPAddress
)
if (-not $lanIp) { $lanIp = "<YOUR-PC-WIFI-IP>" }

Write-Host ""
Write-Host "=== FreshKart Laptop Server ===" -ForegroundColor Green
Write-Host "On this PC       : http://127.0.0.1:8000/apps/"
Write-Host "On Android (WiFi): http://${lanIp}:8000/apps/"
Write-Host "Health Check     : http://127.0.0.1:8000/health"
Write-Host "Swagger Docs     : http://127.0.0.1:8000/docs"
Write-Host ""
Write-Host "Keep this window open while using FreshKart. Press Ctrl+C to stop." -ForegroundColor Gray
Write-Host ""

Set-Location $backendDir
& $uvicornExe app.main:app --host 0.0.0.0 --port 8000
