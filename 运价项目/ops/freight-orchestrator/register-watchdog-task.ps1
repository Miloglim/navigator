param(
    [switch]$Apply
)

$ErrorActionPreference = "Stop"
$TaskName = "FreightOrchestratorWatchdog"
$Watchdog = Join-Path $PSScriptRoot "watchdog-start-service.ps1"
$CurrentIdentity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
$CurrentUser = $CurrentIdentity.Name

if ($Apply -and $CurrentUser -match "CodexSandboxOffline") {
    throw "Run -Apply from the real YQN Windows session."
}
if (!(Test-Path -LiteralPath $Watchdog)) {
    throw "Missing Trace watchdog: $Watchdog"
}

$Repetition = (New-ScheduledTaskTrigger -Once -At (Get-Date).Date `
    -RepetitionInterval (New-TimeSpan -Minutes 5) `
    -RepetitionDuration (New-TimeSpan -Days 3650)).Repetition
$Repetition.StopAtDurationEnd = $false

$Logon = New-ScheduledTaskTrigger -AtLogOn -User $CurrentUser
$Logon.Delay = "PT30S"
$Logon.Repetition = $Repetition

$Periodic = New-ScheduledTaskTrigger -Once -At (Get-Date).Date `
    -RepetitionInterval (New-TimeSpan -Minutes 5) `
    -RepetitionDuration (New-TimeSpan -Days 3650)
$Periodic.Repetition.StopAtDurationEnd = $false
$DailyFallback = New-ScheduledTaskTrigger -Daily -At "08:55"

$Action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$Watchdog`"" `
    -WorkingDirectory $PSScriptRoot
$Principal = New-ScheduledTaskPrincipal -UserId $CurrentUser -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$Settings.DisallowStartIfOnBatteries = $false
$Settings.StopIfGoingOnBatteries = $false

$Definition = [pscustomobject]@{
    TaskName = $TaskName
    User = $CurrentUser
    Action = $Action.Arguments
    Triggers = @("AtLogOn+30s/5m", "Periodic/5m", "Daily/08:55")
}

if (!$Apply) {
    $Definition | Format-List
    Write-Output "Preview only. Re-run with -Apply to register the Trace watchdog."
    return
}

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger @($Logon, $Periodic, $DailyFallback) `
    -Principal $Principal -Settings $Settings -Force | Out-Null

$Task = Get-ScheduledTask -TaskName $TaskName
$Info = Get-ScheduledTaskInfo -TaskName $TaskName
[pscustomobject]@{
    TaskName = $TaskName
    State = $Task.State
    User = $Task.Principal.UserId
    LogonType = $Task.Principal.LogonType
    NextRunTime = $Info.NextRunTime
} | Format-List
