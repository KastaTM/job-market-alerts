# Registers the daily 21:30 Windows scheduled task that runs scripts\run_monitor.cmd.
# Run once from the project folder:  powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1
# Wake a sleeping PC at 21:30 as well: add -WakeToRun (it cannot wake a PC that is shut down).
# Remove it with:                     Unregister-ScheduledTask -TaskName JobMarketAlerts

param([switch]$WakeToRun)

$root = Split-Path -Parent $PSScriptRoot
$action = New-ScheduledTaskAction -Execute (Join-Path $root "scripts\run_monitor.cmd") -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At "21:30"
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) `
    -MultipleInstances IgnoreNew `
    -WakeToRun:$WakeToRun

Register-ScheduledTask -TaskName "JobMarketAlerts" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Job Market Alerts: daily Workday check and Telegram notifications" -Force | Out-Null

Get-ScheduledTask -TaskName "JobMarketAlerts" | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime
