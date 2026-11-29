# 8797 Trace/调度服务守护：仅在健康检查失败时拉起。
# 只读健康探测，不停止或重启已在运行的服务。
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Split-Path -Parent (Split-Path -Parent $root)
$python = Join-Path $projectRoot "Database\.runtime\python\python.exe"
$log = Join-Path $projectRoot "Skill\heartbeat-data\orchestrator\watchdog.log"
$failed = $false

function Write-Log([string]$text) {
  $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $text
  Add-Content -LiteralPath $log -Value $line -Encoding utf8 -ErrorAction SilentlyContinue
}

$traceHealthy = $false
try {
  $response = Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8797/api/health" -TimeoutSec 8
  $traceHealthy = $response.StatusCode -eq 200
} catch {
  Write-Log "trace health check failed: $($_.Exception.Message)"
}
if (!$traceHealthy) {
  try {
    $output = & $python (Join-Path $root "orchestrator.py") start-service --port 8797 2>&1 | Out-String
    Write-Log ("start-service: " + $output.Trim())
  } catch {
    Write-Log "start-service error: $($_.Exception.Message)"
    $failed = $true
  }
}

if ($failed) { exit 1 }
