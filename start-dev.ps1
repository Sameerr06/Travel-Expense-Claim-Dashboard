# Starts the app for local development:
#   backend  -> FastAPI on http://127.0.0.1:3001 (auto-reloads on code changes)
#   frontend -> static server on http://127.0.0.1:5500
# Each runs in its own PowerShell window; close the windows to stop them.
#
#   .\start-dev.ps1              # start both and open the browser
#   .\start-dev.ps1 -NoBrowser   # start both without opening the browser

param([switch]$NoBrowser)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend\client"

# Use the project's virtual environment when it exists, otherwise the system Python.
$venvPython = Join-Path $backend ".venv\Scripts\python.exe"
$python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { "python" }

# One-time setup files.
$missing = @()
if (-not (Test-Path -LiteralPath (Join-Path $backend ".env"))) { $missing += "backend\.env (copy from backend\.env.example)" }
if (-not (Test-Path -LiteralPath (Join-Path $frontend "config.js"))) { $missing += "frontend\client\config.js (copy from config.example.js)" }
if ($missing) {
    Write-Host "Setup needed first:" -ForegroundColor Yellow
    $missing | ForEach-Object { Write-Host "  - $_" -ForegroundColor Yellow }
    exit 1
}

# Refuse to start a second copy on the same ports.
$busy = Get-NetTCPConnection -LocalPort 3001, 5500 -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    $ports = ($busy.LocalPort | Sort-Object -Unique) -join ", "
    Write-Host "Port(s) $ports already in use - the app may already be running. Close those windows first." -ForegroundColor Yellow
    exit 1
}

function Start-DevWindow([string]$title, [string]$folder, [string]$command) {
    # -EncodedCommand avoids quoting problems with the spaces, '&' and brackets in the project path.
    $script = "`$Host.UI.RawUI.WindowTitle = '$title'; Set-Location -LiteralPath '$folder'; $command"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($script))
    Start-Process powershell -ArgumentList "-NoExit", "-NoProfile", "-EncodedCommand", $encoded -PassThru
}

$api = Start-DevWindow "Backend - FastAPI :3001" $backend "& '$python' -m uvicorn app.main:app --reload --port 3001 --no-access-log"
$web = Start-DevWindow "Frontend - :5500" $frontend "& '$python' -m http.server 5500 --bind 127.0.0.1"

Write-Host "Starting backend (window PID $($api.Id)) and frontend (window PID $($web.Id))..."

# Wait until the backend answers its health check (up to 30 seconds).
$ready = $false
for ($i = 0; $i -lt 30 -and -not $ready; $i++) {
    Start-Sleep -Seconds 1
    try {
        $ready = (Invoke-RestMethod -Uri "http://127.0.0.1:3001/health" -TimeoutSec 2).status -eq "ok"
    } catch { }
}

if ($ready) {
    Write-Host "Backend:  http://127.0.0.1:3001  (API docs: /docs)" -ForegroundColor Green
    Write-Host "Frontend: http://127.0.0.1:5500/index.html" -ForegroundColor Green
    if (-not $NoBrowser) { Start-Process "http://127.0.0.1:5500/index.html" }
} else {
    Write-Host "The backend did not answer within 30 seconds; check the 'Backend' window for errors." -ForegroundColor Red
}
