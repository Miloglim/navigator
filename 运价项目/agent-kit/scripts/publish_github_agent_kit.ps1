param(
  [string]$Repository = "Miloglim/navigator",
  [string]$Branch = "main"
)

$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..\..")
Set-Location $root

$credInput = "protocol=https`nhost=github.com`n`n"
$credOut = $credInput | git credential fill 2>$null
$cred = @{}
$credOut | ForEach-Object {
  if ($_ -match '^([^=]+)=(.*)$') { $cred[$matches[1]] = $matches[2] }
}
if (-not $cred['password']) { throw "GitHub credential not found" }

$headers = @{
  Authorization = "Bearer " + $cred['password']
  Accept = "application/vnd.github+json"
  "User-Agent" = "Navigator-Agent-Kit"
}
$api = "https://api.github.com/repos/$Repository"
$ref = Invoke-RestMethod "$api/git/ref/heads/$Branch" -Headers $headers -TimeoutSec 20
$parent = $ref.object.sha
$commit = Invoke-RestMethod "$api/git/commits/$parent" -Headers $headers -TimeoutSec 20

$files = @(Get-Item "AGENT_KIT.md") + @(
  Get-ChildItem "运价项目\agent-kit" -Recurse -File |
    Where-Object { $_.FullName -notmatch "__pycache__" }
)
$entries = @()
foreach ($file in $files) {
  $relative = $file.FullName.Substring($root.Path.Length + 1).Replace("\", "/")
  $blob = @{
    content = [Convert]::ToBase64String([IO.File]::ReadAllBytes($file.FullName))
    encoding = "base64"
  } | ConvertTo-Json -Compress
  $created = Invoke-RestMethod "$api/git/blobs" -Method Post -Headers $headers `
    -ContentType "application/json" -Body $blob -TimeoutSec 30
  $entries += @{ path = $relative; mode = "100644"; type = "blob"; sha = $created.sha }
}

$tree = @{ base_tree = $commit.tree.sha; tree = $entries } |
  ConvertTo-Json -Depth 6 -Compress
$treeResult = Invoke-RestMethod "$api/git/trees" -Method Post -Headers $headers `
  -ContentType "application/json" -Body $tree -TimeoutSec 30

$newCommit = @{
  message = "feat: add Navigator Agent Kit and navigator-rates skill"
  tree = $treeResult.sha
  parents = @($parent)
} | ConvertTo-Json -Depth 5 -Compress
$commitResult = Invoke-RestMethod "$api/git/commits" -Method Post -Headers $headers `
  -ContentType "application/json" -Body $newCommit -TimeoutSec 30

$update = @{ sha = $commitResult.sha; force = $false } | ConvertTo-Json -Compress
Invoke-RestMethod "$api/git/refs/heads/$Branch" -Method Patch -Headers $headers `
  -ContentType "application/json" -Body $update -TimeoutSec 30 | Out-Null

Write-Output ("https://github.com/{0}/commit/{1}" -f $Repository, $commitResult.sha)
