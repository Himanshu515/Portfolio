# Sets up the automatic GitHub update on this PC (run once; running it again just refreshes it).
#   Install:   powershell -ExecutionPolicy Bypass -File tools\install_auto_sync.ps1
#   Remove:    powershell -ExecutionPolicy Bypass -File tools\install_auto_sync.ps1 -Remove
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$name = 'Portfolio GitHub Auto-Sync'

if ($Remove) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed the scheduled task '$name'."
    return
}

$vbs = Join-Path $PSScriptRoot 'auto_sync.vbs'
$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "{0}"' -f $vbs)
$atLogon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$every15 = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger @($atLogon, $every15) -Settings $settings -Principal $principal -Force `
    -Description 'Commits and pushes changes in the portfolio folder to GitHub every 15 minutes and at sign-in.' | Out-Null
Write-Host "Installed '$name': it runs at sign-in and every 15 minutes. Log: $env:LOCALAPPDATA\PortfolioAutoSync\sync.log"
