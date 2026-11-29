[CmdletBinding()]
param(
  [switch]$VerifyOnly
)

$ErrorActionPreference = "Stop"
$databaseRoot = Split-Path -Parent $PSScriptRoot
$runtimePython = Join-Path $databaseRoot ".runtime\python\python.exe"
$watchdogScript = Join-Path $databaseRoot "ops\watchdog.py"
$rebootScript = Join-Path $databaseRoot "ops\daily-restart-maintenance.ps1"
$powershell = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
$tunnelScript = "C:\Users\YQN\AppData\Local\Milogin\navigator-office-tunnel.ps1"
$tunnelKey = "C:\Users\YQN\.ssh\milogin_tunnel"
$windowsUserName = "YQN"
$windowsUser = "$env:COMPUTERNAME\$windowsUserName"
$winlogonPath = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon"
$systemPrincipal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$userPrincipal = New-ScheduledTaskPrincipal -UserId $windowsUser -LogonType Interactive -RunLevel Limited

function Assert-PathExists([string]$path) {
  if (-not (Test-Path -LiteralPath $path)) {
    throw "Required path is missing: $path"
  }
}

Assert-PathExists $runtimePython
Assert-PathExists $watchdogScript
Assert-PathExists $rebootScript
Assert-PathExists $powershell
Assert-PathExists $tunnelScript
Assert-PathExists $tunnelKey

$watchdogAction = New-ScheduledTaskAction -Execute $runtimePython -Argument ('"{0}"' -f $watchdogScript) -WorkingDirectory $databaseRoot
$watchdogLogon = New-ScheduledTaskTrigger -AtLogOn -User $windowsUser
$watchdogLogon.Delay = "PT30S"
$watchdogRepeat = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(5)) -RepetitionInterval (New-TimeSpan -Minutes 10) -RepetitionDuration (New-TimeSpan -Days 3650)
$watchdogSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)

$tunnelArguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -IdentityFile "{1}"' -f $tunnelScript, $tunnelKey
$tunnelAction = New-ScheduledTaskAction -Execute $powershell -Argument $tunnelArguments -WorkingDirectory (Split-Path -Parent $tunnelScript)
$tunnelLogon = New-ScheduledTaskTrigger -AtLogOn -User $windowsUser
$tunnelLogon.Delay = "PT15S"
$tunnelRepeat = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(5)) -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration (New-TimeSpan -Days 3650)
$tunnelSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Days 3650)

$rebootAction = New-ScheduledTaskAction -Execute $powershell -Argument ('-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $rebootScript) -WorkingDirectory $databaseRoot
$rebootTrigger = New-ScheduledTaskTrigger -Daily -At "00:00"
$rebootSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -WakeToRun -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

$tasks = @(
  @{
    Name = "FreightManualWatchdog"
    Action = $watchdogAction
    Triggers = @($watchdogLogon, $watchdogRepeat)
    Settings = $watchdogSettings
    Principal = $userPrincipal
    Description = "Keep the Navigator 8795 service healthy and start it after the YQN desktop logon."
  },
  @{
    Name = "Milogin Navigator Office Tunnel"
    Action = $tunnelAction
    Triggers = @($tunnelLogon, $tunnelRepeat)
    Settings = $tunnelSettings
    Principal = $userPrincipal
    Description = "Keep the Navigator reverse tunnel online after the YQN desktop logon."
  },
  @{
    Name = "FreightDailyMidnightReboot"
    Action = $rebootAction
    Triggers = @($rebootTrigger)
    Settings = $rebootSettings
    Principal = $systemPrincipal
    Description = "Reboot Windows daily at 00:00 for Navigator maintenance."
  }
)

if ($VerifyOnly) {
  $tasks | ForEach-Object {
    [pscustomobject]@{
      Name = $_.Name
      Action = $_.Action.Execute + " " + $_.Action.Arguments
      TriggerCount = $_.Triggers.Count
      User = $_.Principal.UserId
      LogonType = $_.Principal.LogonType
    }
  } | Format-Table -AutoSize
  exit 0
}

Set-ItemProperty -LiteralPath $winlogonPath -Name AutoAdminLogon -Value "1" -Type String
Set-ItemProperty -LiteralPath $winlogonPath -Name DefaultUserName -Value $windowsUserName -Type String
Set-ItemProperty -LiteralPath $winlogonPath -Name DefaultDomainName -Value $env:COMPUTERNAME -Type String
Set-ItemProperty -LiteralPath $winlogonPath -Name DefaultPassword -Value "" -Type String

$tasks | ForEach-Object {
  Register-ScheduledTask -TaskName $_.Name -Action $_.Action -Trigger $_.Triggers -Settings $_.Settings -Principal $_.Principal -Description $_.Description -Force | Out-Null
}

Get-ScheduledTask -TaskName ($tasks.Name) | Select-Object TaskName, State, @{Name="User";Expression={$_.Principal.UserId}}, @{Name="LogonType";Expression={$_.Principal.LogonType}} | Format-Table -AutoSize
