# Registers a per-user Scheduled Task that runs the Rewind monitor hidden at sign-in, then starts it.
param([string]$Python = ".\.venv\Scripts\pythonw.exe")
$action  = New-ScheduledTaskAction -Execute (Resolve-Path $Python) -Argument "-m rewind monitor"
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName "Rewind Monitor" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName "Rewind Monitor"
Write-Host "Rewind monitor registered and started. Remove with: Unregister-ScheduledTask 'Rewind Monitor'"
