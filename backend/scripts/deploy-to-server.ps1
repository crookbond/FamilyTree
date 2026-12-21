<#
Update the FamilyTree server from this machine: build, copy, restart, check.

    powershell -ExecutionPolicy Bypass -File backend\scripts\deploy-to-server.ps1
    ... -AllowUncommitted     deploy edits you have not committed yet
    ... -Rollback             put back the version that was there before the last update

What it sends: the code tracked in git (as it is in this folder) and a fresh build of the web app.
What it never touches on the server: backend/.env, backend/uploads (pictures), backend/venv
(Python packages; reinstalled only when requirements.txt changes) and the database.

Before replacing anything it keeps the server's current code in .previous-release.tgz, so
-Rollback can undo one update. Files deleted here are deleted there too.

Settings (or the same names as environment variables):
    -Server   DEPLOY_HOST   ssh name or user@host        (default: familyserver, from ~/.ssh/config)
    -AppDir   DEPLOY_DIR    folder on the server          (default: Projects/FamilyTree, in the home folder)
    -BasePath DEPLOY_BASE   where the site lives on the domain (default: /familytree/)
    -Port     DEPLOY_PORT   the port the server's app listens on (default: 8090)
#>
param(
    [string]$Server = $(if ($env:DEPLOY_HOST) { $env:DEPLOY_HOST } else { 'familyserver' }),
    [string]$AppDir = $(if ($env:DEPLOY_DIR) { $env:DEPLOY_DIR } else { 'Projects/FamilyTree' }),
    [string]$BasePath = $(if ($env:DEPLOY_BASE) { $env:DEPLOY_BASE } else { '/familytree/' }),
    [int]$Port = $(if ($env:DEPLOY_PORT) { [int]$env:DEPLOY_PORT } else { 8090 }),
    [switch]$AllowUncommitted,
    [switch]$Rollback
)
$ErrorActionPreference = 'Stop'
trap { Write-Host "`nUpdate stopped: $($_.Exception.Message)" -ForegroundColor Red; exit 1 }
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $root

function Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Remote([string]$script) {
    # One bash script per call, sent as base64 in the command itself: piping it would let
    # Windows PowerShell add a byte-order mark and CRLF line endings that bash chokes on.
    $script = $script -replace "`r`n", "`n"
    $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($script))
    ssh -o BatchMode=yes $Server "echo $b64 | base64 -d | bash"
    if ($LASTEXITCODE -ne 0) { throw "the server step failed (exit $LASTEXITCODE)" }
}

$restartAndCheck = @"
set -e
cd ~/$AppDir
pid=`$(systemctl show -p MainPID --value familytree)
if [ "`$pid" != "0" ] && [ -n "`$pid" ]; then kill "`$pid"; fi
for i in `$(seq 1 40); do
  sleep 1
  new=`$(systemctl show -p MainPID --value familytree)
  if [ "`$new" != "`$pid" ] && curl -sf -m 3 http://127.0.0.1:$Port/api/health >/dev/null; then
    echo "app restarted (pid `$new) and healthy"; exit 0
  fi
done
echo "the app did not come back healthy; recent log:"; journalctl -u familytree -n 30 --no-pager || true
exit 1
"@

if ($Rollback) {
    Step "Rolling back on $Server"
    Remote (@"
set -e
cd ~/$AppDir
[ -f .previous-release.tgz ] || { echo "no previous release kept"; exit 1; }
xargs -a .deployed-files -d '\n' rm -f -- 2>/dev/null || true
tar -xzf .previous-release.tgz
echo "restored: `$(cat DEPLOYED-VERSION 2>/dev/null)"
"@ + "`n" + $restartAndCheck)
    exit 0
}

Step 'Checking this folder'
$dirty = git status --porcelain --untracked-files=no
if ($dirty -and -not $AllowUncommitted) {
    Write-Host 'These files have changes that are not committed yet:' -ForegroundColor Yellow
    $dirty | ForEach-Object { Write-Host "  $_" }
    Write-Host "`nCommit them first, or run again with -AllowUncommitted to send them as they are." -ForegroundColor Yellow
    exit 1
}
$commit = (git rev-parse --short HEAD).Trim()
$version = "$commit$(if ($dirty) { '+uncommitted' }) $(Get-Date -Format 'yyyy-MM-dd HH:mm') from $env:COMPUTERNAME"
Write-Host "deploying $version"

Step "Building the web app for $BasePath"
$stage = Join-Path ([IO.Path]::GetTempPath()) "familytree-deploy-$PID"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory $stage | Out-Null
Push-Location frontend
try {
    $env:VITE_BASE_PATH = $BasePath
    npx vite build --outDir (Join-Path $stage 'frontend\dist') --emptyOutDir --logLevel warn
    if ($LASTEXITCODE -ne 0) { throw 'the web app did not build' }
} finally { Remove-Item Env:VITE_BASE_PATH -ErrorAction SilentlyContinue; Pop-Location }

Step 'Packing the code'
# Tracked files only: never .env, uploads, backups, venv. Tests and dev tools stay here.
$listed = @(git ls-files)
if ($AllowUncommitted) { $listed += @(git ls-files --others --exclude-standard) }  # new files not added yet
$files = $listed | Sort-Object -Unique | Where-Object {
    $_ -notmatch '^(backend/tests/|backend/tools/|frontend/src/|frontend/public/|\.claude/)' -and (Test-Path -LiteralPath $_ -PathType Leaf)
}
$dist = Get-ChildItem -Recurse -File (Join-Path $stage 'frontend\dist') | ForEach-Object {
    'frontend/dist/' + $_.FullName.Substring((Join-Path $stage 'frontend\dist').Length + 1).Replace('\', '/')
}
$all = @($files) + @($dist) + @('DEPLOYED-VERSION')
foreach ($f in $files) {
    $to = Join-Path $stage $f
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-Item -LiteralPath $f $to
}
Set-Content -NoNewline -Encoding ascii (Join-Path $stage 'DEPLOYED-VERSION') $version
[IO.File]::WriteAllText((Join-Path $stage '.deployed-files'), (($all | Sort-Object -Unique) -join "`n") + "`n")
$tarball = Join-Path ([IO.Path]::GetTempPath()) "familytree-deploy-$PID.tgz"
# Windows' own tar: from Git Bash, a plain `tar` is Git's, which reads C:\ paths as a remote host
& (Join-Path $env:SystemRoot 'System32\tar.exe') -czf $tarball -C $stage .
if ($LASTEXITCODE -ne 0) { throw 'could not pack the files' }
Write-Host ("{0} files, {1:N1} MB" -f $all.Count, ((Get-Item $tarball).Length / 1MB))

Step "Copying to $Server"
scp -q -o BatchMode=yes $tarball "${Server}:familytree-update.tgz"
if ($LASTEXITCODE -ne 0) { throw 'could not copy to the server' }

Step 'Installing on the server'
Remote (@"
set -e
cd ~/$AppDir
# keep what is there now, for -Rollback
if [ -f .deployed-files ]; then
  tar -czf .previous-release.tgz --ignore-failed-read -T .deployed-files .deployed-files 2>/dev/null || true
fi
old_req=`$(sha256sum backend/requirements.txt 2>/dev/null | cut -c1-64)
# files this update no longer has
if [ -f .deployed-files ]; then
  tar -tzf ~/familytree-update.tgz | sed 's|^\./||' | grep -v '/$' | sort > /tmp/familytree-new-files
  sort .deployed-files | comm -23 - /tmp/familytree-new-files | grep -vE '^(backend/\.env|backend/uploads/|backend/venv/)' | xargs -r -d '\n' rm -f --
  rm -f /tmp/familytree-new-files
fi
rm -rf frontend/dist
tar -xzf ~/familytree-update.tgz
rm -f ~/familytree-update.tgz
if [ "`$old_req" != "`$(sha256sum backend/requirements.txt | cut -c1-64)" ]; then
  echo "requirements.txt changed: updating Python packages"
  backend/venv/bin/pip install -q -r backend/requirements.txt
fi
echo "installed: `$(cat DEPLOYED-VERSION)"
"@ + "`n" + $restartAndCheck)

Remove-Item -Recurse -Force $stage, $tarball -ErrorAction SilentlyContinue
Step "Done: $version is live"
