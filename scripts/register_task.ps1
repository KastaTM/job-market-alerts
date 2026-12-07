# Registers the daily Windows scheduled task (default 19:30) that runs scripts\run_monitor.cmd.
# Run once from the project folder:  powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1
# Another time: add -At "21:30". Running it again replaces the existing task.
# Wake a sleeping PC at that time as well: add -WakeToRun (it cannot wake a PC that is shut down).
# Remove it with:                     Unregister-ScheduledTask -TaskName JobMarketAlerts

param([string]$At = "19:30", [switch]$WakeToRun)

$root = Split-Path -Parent $PSScriptRoot
$action = New-ScheduledTaskAction -Execute (Join-Path $root "scripts\run_monitor.cmd") -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At $At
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
