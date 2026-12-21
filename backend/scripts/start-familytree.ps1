<#
  Start FamilyTree for real: the Neo4j database (if it isn't already running), then the
  app (API + built web app) on one port with waitress. Logs go to backend\logs\.

    powershell -ExecutionPolicy Bypass -File backend\scripts\start-familytree.ps1
    powershell -ExecutionPolicy Bypass -File backend\scripts\start-familytree.ps1 -Port 8080 -Build

  -Build   rebuild the web app first (after pulling new code)
  -Lan     accept other devices on your network directly (not needed behind a tunnel)

  Settings can also live in backend\.env: SERVE_PORT, NEO4J_HOME, JAVA_HOME.
  Always the PROD database. install-autostart.ps1 runs this at sign-in.
#>
param(
    [int]$Port = 0,
    [switch]$Build,
    [switch]$Lan
)
$ErrorActionPreference = 'Stop'
$Backend = Split-Path -Parent $PSScriptRoot
$Root = Split-Path -Parent $Backend
$Logs = Join-Path $Backend 'logs'
New-Item -ItemType Directory -Force $Logs | Out-Null
$Stamp = Get-Date -Format 'yyyy-MM-dd'
$Run = Get-Date -Format 'yyyy-MM-dd_HHmmss'   # one log file per start

function Write-Log($msg) {
    $line = "$(Get-Date -Format 'HH:mm:ss') $msg"
    Write-Host $line
    Add-Content -Path (Join-Path $Logs "start-$Stamp.log") -Value $line
}

# Values from backend\.env that this script needs (it never prints them)
$envFile = Join-Path $Backend '.env'
$dotenv = @{}
if (Test-Path $envFile) {
    foreach ($l in Get-Content $envFile) {
        if ($l -match '^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*)\s*$') { $dotenv[$Matches[1]] = $Matches[2].Trim('"', "'") }
    }
}
if ($Port -eq 0) { $Port = if ($dotenv['SERVE_PORT']) { [int]$dotenv['SERVE_PORT'] } else { 8080 } }

function Test-Port($p) {
    $c = New-Object Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', $p); $true } catch { $false } finally { $c.Close() }
}

# 1. The database
if (Test-Port 7687) {
    Write-Log 'Neo4j is already running'
} else {
    $neo4jHome = $dotenv['NEO4J_HOME']
    if (-not $neo4jHome) {
        $neo4jHome = Get-ChildItem "$env:USERPROFILE\.Neo4jDesktop2\Data\dbmss" -Directory -ErrorAction SilentlyContinue |
            Where-Object { Test-Path (Join-Path $_.FullName 'bin\neo4j.bat') } | Select-Object -First 1 -ExpandProperty FullName
    }
    $java = $dotenv['JAVA_HOME']
    if (-not $java) {
        $java = Get-ChildItem "$env:USERPROFILE\.Neo4jDesktop2\Cache\runtime" -Directory -Filter 'zulu21*' -ErrorAction SilentlyContinue |
            Sort-Object Name -Descending | Select-Object -First 1 -ExpandProperty FullName
    }
    if (-not $neo4jHome -or -not $java) { Write-Log 'Could not find Neo4j or its Java; set NEO4J_HOME and JAVA_HOME in backend\.env'; exit 1 }
    Write-Log "Starting Neo4j from $neo4jHome"
    $env:JAVA_HOME = $java
    Start-Process -FilePath (Join-Path $neo4jHome 'bin\neo4j.bat') -ArgumentList 'console' -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $Logs "neo4j-$Stamp.log") -RedirectStandardError (Join-Path $Logs "neo4j-$Stamp.err.log")
    $deadline = (Get-Date).AddMinutes(3)
    while (-not (Test-Port 7687)) {
        if ((Get-Date) -gt $deadline) { Write-Log 'Neo4j did not start within 3 minutes; see the neo4j log'; exit 1 }
        Start-Sleep -Seconds 2
    }
    Write-Log 'Neo4j is up'
}

# 2. The web app
$dist = Join-Path $Root 'frontend\dist\index.html'
if ($Build -or -not (Test-Path $dist)) {
    Write-Log 'Building the web app'
    Push-Location (Join-Path $Root 'frontend')
    # Start-Process, so build warnings on stderr go to the log instead of stopping this script
    try {
        $b = Start-Process -FilePath 'npm.cmd' -ArgumentList 'run', 'build' -NoNewWindow -Wait -PassThru `
            -RedirectStandardOutput (Join-Path $Logs "build-$Run.log") -RedirectStandardError (Join-Path $Logs "build-$Run.err.log")
        if ($b.ExitCode) { throw 'npm run build failed; see the build log' }
    }
    finally { Pop-Location }
}

# 3. The app server (prod database; never --test here)
if (Test-Port $Port) { Write-Log "Something is already listening on port $Port; not starting a second copy"; exit 0 }
Remove-Item Env:APP_ENV -ErrorAction SilentlyContinue
$pyArgs = @('serve.py', '--port', $Port)
if ($Lan) { $pyArgs += '--lan' }
Write-Log "Starting FamilyTree on port $Port (log: logs\app-$Run.log)"
# Start-Process: the server logs on stderr, which Windows PowerShell would treat as an error
$p = Start-Process -FilePath (Join-Path $Backend 'venv\Scripts\python.exe') -ArgumentList $pyArgs `
    -WorkingDirectory $Backend -NoNewWindow -Wait -PassThru `
    -RedirectStandardOutput (Join-Path $Logs "app-$Run.out.log") -RedirectStandardError (Join-Path $Logs "app-$Run.log")
$LASTEXITCODE = $p.ExitCode
Write-Log "FamilyTree stopped (exit code $LASTEXITCODE)"
exit $p.ExitCode   # non-zero lets the scheduled task restart it
