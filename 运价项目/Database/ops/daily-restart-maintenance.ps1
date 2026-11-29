[CmdletBinding()]
param(
  [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$databaseRoot = Split-Path -Parent $PSScriptRoot
$logFile = Join-Path $databaseRoot "maintenance.log"
$shutdownGraceSeconds = 60

function Write-MaintenanceLog([string]$level, [string]$message) {
  $line = "[{0}] [{1}] [daily-restart] {2}" -f (Get-Date).ToString("yyyy-MM-ddTHH:mm:sszzz"), $level, $message
  try {
    [System.IO.File]::AppendAllText(
      $logFile,
      $line + [Environment]::NewLine,
      [System.Text.UTF8Encoding]::new($false))
  } catch {
    # A logging failure must not hide the shutdown error.
    Write-Error ("Unable to write maintenance log: " + $_.Exception.Message)
  }
}

try {
  Set-Location -LiteralPath $databaseRoot
  $health = Invoke-RestMethod -Uri "http://127.0.0.1:8795/api/health/live" -TimeoutSec 10
  Write-MaintenanceLog "INFO" ("pre-reboot health={0} backend={1}" -f $health.data.status, $health.data.backend)
} catch {
  # The reboot remains useful when the service is already unhealthy.
  Write-MaintenanceLog "WARN" ("pre-reboot health check failed: " + $_.Exception.Message)
}

if ($DryRun) {
  Write-MaintenanceLog "INFO" "dry run completed; shutdown not requested"
  exit 0
}

try {
  Write-MaintenanceLog "INFO" ("requesting reboot with {0}s grace" -f $shutdownGraceSeconds)
  & shutdown.exe /r /t $shutdownGraceSeconds /f /c "Navigator daily maintenance restart"
  if ($LASTEXITCODE -ne 0) {
    throw "shutdown.exe exited with code $LASTEXITCODE"
  }
  Write-MaintenanceLog "INFO" "reboot scheduled"
  exit 0
} catch {
  Write-MaintenanceLog "ERROR" ("reboot request failed: " + $_.Exception.Message)
  Write-Error $_
  exit 1
}
