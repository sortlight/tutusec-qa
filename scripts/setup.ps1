# Create .env with random secrets. Never overwrites an existing file.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (Test-Path .env) { Write-Host ".env already exists, nothing changed."; exit 0 }
function New-Secret {
  $bytes = New-Object byte[] 24
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  $rng.GetBytes($bytes)
  -join ($bytes | ForEach-Object { $_.ToString("x2") })
}
$secrets = "TUTUSEC_ACCESS_TOKEN", "TUTUSEC_SIGNING_KEY", "TUTUSEC_RUNNER_SECRET", "POSTGRES_PASSWORD", "ZAP_API_KEY", "MOBSF_API_KEY"
$lines = Get-Content .env.example | ForEach-Object {
  $name = ($_ -split "=")[0]
  if ($secrets -contains $name) { "$name=$(New-Secret)" } else { $_ }
}
[System.IO.File]::WriteAllLines((Join-Path (Get-Location) ".env"), $lines)
Write-Host "Created .env. Your access token for signing in:"
($lines | Where-Object { $_ -like "TUTUSEC_ACCESS_TOKEN=*" }) -replace "^TUTUSEC_ACCESS_TOKEN=", ""
