<#
.SYNOPSIS
  Start (or stop) everything ChessMetrics needs on this machine.

.DESCRIPTION
  1. Checks setup: Python venv + packages, Stockfish in ./engines, client node_modules, .env.
  2. MongoDB: uses one already listening on :27017, else a local `mongod` on PATH,
     else starts Docker Desktop (if needed) and `docker compose up -d mongo`.
  3. Opens one window each for: API (:5000), Chess.com sync worker, analysis workers, frontend (:5173).
  4. Waits for the API and frontend, then opens the browser.

.EXAMPLE
  .\start.cmd                 # start with 2 analysis workers
  .\start.cmd -Procs 4        # more Stockfish workers (each ~150 MB RAM, one CPU core)
  .\start.cmd -Stop           # close every window this script opened (and stop the mongo container)
#>
param(
  [int]$Procs = 2,
  [switch]$Stop,
  [switch]$NoBrowser,
  [switch]$KeepMongo
)

$ErrorActionPreference = 'Continue'  # native tools (docker, npm) write progress to stderr
$Root = $PSScriptRoot
$RunDir = Join-Path $Root '.run'
$PidFile = Join-Path $RunDir 'pids.json'
$Py = Join-Path $Root 'venv\Scripts\python.exe'
$Client = Join-Path $Root 'client'

function Say($msg, $color = 'Cyan') { Write-Host "[chessmetrics] $msg" -ForegroundColor $color }

function Test-Port([int]$port) {
  # Vite binds ::1 on Windows, Flask and mongo 127.0.0.1 - try both.
  foreach ($addr in '127.0.0.1', '::1') {
    $c = New-Object Net.Sockets.TcpClient([Net.Sockets.AddressFamily]$(if ($addr -eq '::1') { 'InterNetworkV6' } else { 'InterNetwork' }))
    try { if ($c.ConnectAsync($addr, $port).Wait(400) -and $c.Connected) { return $true } } catch { } finally { $c.Dispose() }
  }
  return $false
}

function Wait-Until([scriptblock]$cond, [int]$seconds, [string]$what) {
  $deadline = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $deadline) {
    if (& $cond) { return $true }
    Start-Sleep -Milliseconds 700
  }
  Say "Timed out after ${seconds}s waiting for $what" 'Yellow'
  return $false
}

function Stop-All {
  if (Test-Path $PidFile) {
    $state = Get-Content $PidFile -Raw | ConvertFrom-Json
    foreach ($p in $state.pids) {
      if (Get-Process -Id $p -ErrorAction SilentlyContinue) {
        & taskkill.exe /T /F /PID $p 2>$null | Out-Null
      }
    }
    Remove-Item $PidFile -Force
    Say 'Closed the API, worker and frontend windows.'
    if ($state.mongo -eq 'docker' -and -not $KeepMongo) {
      Push-Location $Root; try { & docker compose stop mongo 2>$null | Out-Null } finally { Pop-Location }
      Say 'Stopped the MongoDB container (data is kept in the docker volume).'
    }
  } else {
    Say 'Nothing to stop (no .run\pids.json).' 'Yellow'
  }
}

if ($Stop) { Stop-All; exit 0 }

if (Test-Path $PidFile) {
  Say 'A previous run is recorded - stopping it first.' 'Yellow'
  $KeepMongo = $true
  Stop-All
  $KeepMongo = $false
}
New-Item -ItemType Directory -Force $RunDir | Out-Null

# ---------------------------------------------------------------- setup checks
if (-not (Test-Path $Py)) {
  Say 'Creating Python venv and installing packages (first run only)...'
  & python -m venv (Join-Path $Root 'venv')
  & $Py -m pip install -q -r (Join-Path $Root 'req.txt')
}
if (-not (Get-ChildItem (Join-Path $Root 'engines') -Recurse -Filter 'stockfish*.exe' -ErrorAction SilentlyContinue)) {
  Say 'Downloading Stockfish into ./engines (first run only)...'
  Push-Location $Root; try { & $Py -m backend.scripts.get_stockfish } finally { Pop-Location }
}
if (-not (Test-Path (Join-Path $Client 'node_modules'))) {
  Say 'Installing frontend packages (first run only)...'
  Push-Location $Client; try { & npm install } finally { Pop-Location }
}
$EnvFile = Join-Path $Root '.env'
if (-not (Test-Path $EnvFile)) {
  Say 'No .env found - creating one from .env.example with a random SECRET_KEY.' 'Yellow'
  $secret = -join ((1..48) | ForEach-Object { '{0:x}' -f (Get-Random -Maximum 16) })
  (Get-Content (Join-Path $Root '.env.example')) -replace '^SECRET_KEY=.*', "SECRET_KEY=$secret" |
    Set-Content -Encoding utf8 $EnvFile
  Say 'Edit CHESSCOM_USER_AGENT in .env to include your contact info (Chess.com asks for it).' 'Yellow'
}

# ---------------------------------------------------------------- MongoDB
$mongoMode = 'external'
if (Test-Port 27017) {
  Say 'MongoDB already running on :27017.'
} elseif (Get-Command mongod -ErrorAction SilentlyContinue) {
  $dbPath = Join-Path $RunDir 'mongo-data'
  New-Item -ItemType Directory -Force $dbPath | Out-Null
  Say "Starting local mongod (data in $dbPath)..."
  $m = Start-Process mongod -ArgumentList '--dbpath', "`"$dbPath`"", '--bind_ip', '127.0.0.1' -WindowStyle Minimized -PassThru
  $mongoMode = 'local'
  $script:mongodPid = $m.Id
  if (-not (Wait-Until { Test-Port 27017 } 30 'mongod')) { exit 1 }
} elseif (Get-Command docker -ErrorAction SilentlyContinue) {
  $dockerUp = { & docker info --format '{{.ServerVersion}}' *> $null; $LASTEXITCODE -eq 0 }
  if (-not (& $dockerUp)) {
    $dd = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
    if (-not (Test-Path $dd)) { Say 'Docker is installed but Docker Desktop was not found. Start the Docker daemon and re-run.' 'Red'; exit 1 }
    Say 'Starting Docker Desktop (can take a minute)...'
    Start-Process $dd
    if (-not (Wait-Until $dockerUp 180 'Docker')) { exit 1 }
  }
  Say 'Starting MongoDB container...'
  Push-Location $Root; try { & docker compose up -d mongo 2>&1 | Out-Null } finally { Pop-Location }
  $mongoMode = 'docker'
  if (-not (Wait-Until { Test-Port 27017 } 60 'MongoDB')) { exit 1 }
} else {
  Say 'No MongoDB found. Install MongoDB Community (mongod on PATH) or Docker Desktop, or run the in-memory demo:' 'Red'
  Say '  venv\Scripts\python -m backend.scripts.demo' 'Red'
  exit 1
}

# ---------------------------------------------------------------- services
function Start-Window([string]$title, [string]$dir, [string]$cmd) {
  $full = "`$Host.UI.RawUI.WindowTitle = 'ChessMetrics - $title'; Set-Location '$dir'; $cmd"
  $p = Start-Process powershell.exe -ArgumentList '-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', $full -PassThru
  Say "Started $title (window pid $($p.Id))." 'Green'
  return $p.Id
}

$pids = @()
$pids += Start-Window 'API :5000' $Root "& '$Py' -m flask --app backend.app run --port 5000"
$pids += Start-Window 'sync worker' $Root "& '$Py' -m backend.workers --sync-only"
$pids += Start-Window "analysis workers x$Procs" $Root "& '$Py' -m backend.workers --procs $Procs"
$pids += Start-Window 'frontend :5173' $Client 'npm run dev'
if ($script:mongodPid) { $pids += $script:mongodPid }

@{ pids = $pids; mongo = $mongoMode; started = (Get-Date).ToString('s') } | ConvertTo-Json | Set-Content -Encoding utf8 $PidFile

$apiOk = Wait-Until { Test-Port 5000 } 60 'the API'
$webOk = Wait-Until { Test-Port 5173 } 90 'the frontend'
if ($apiOk -and $webOk) {
  Say 'Ready: http://localhost:5173  (stop everything with: .\start.cmd -Stop)' 'Green'
  if (-not $NoBrowser) { Start-Process 'http://localhost:5173' }
} else {
  Say 'Something did not come up - check the service windows for errors.' 'Yellow'
}
