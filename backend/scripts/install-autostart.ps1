<#
  Make FamilyTree start by itself when you sign in to Windows (a Scheduled Task for your
  account; no administrator rights needed). It runs start-familytree.ps1 hidden, restarts it
  if it stops, and writes logs to backend\logs\.

    powershell -ExecutionPolicy Bypass -File backend\scripts\install-autostart.ps1            # install
    powershell -ExecutionPolicy Bypass -File backend\scripts\install-autostart.ps1 -Remove    # undo
    Start-ScheduledTask -TaskName FamilyTree                                                   # start now
#>
param([switch]$Remove, [int]$Port = 0)
$ErrorActionPreference = 'Stop'
$Name = 'FamilyTree'

if ($Remove) {
    Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed the '$Name' task. (A copy that is running now keeps running until you sign out.)"
    exit 0
}

$script = Join-Path $PSScriptRoot 'start-familytree.ps1'
$arg = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
if ($Port) { $arg += " -Port $Port" }
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg -WorkingDirectory (Split-Path -Parent $PSScriptRoot)
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings `
    -Description 'Starts the FamilyTree database and web app at sign-in' -Force | Out-Null
Write-Host "Installed. FamilyTree will start when you sign in. To start it now: Start-ScheduledTask -TaskName $Name"
