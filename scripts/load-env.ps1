# Load KEY=VALUE pairs from .env into the CURRENT PowerShell session (dbt and the blackbox CLI read these variables).
# Usage (note the leading dot, which keeps the variables in your session):   . .\scripts\load-env.ps1
# NOT TESTED ON WINDOWS in the build environment.
param([string]$Path = ".env")
if (-not (Test-Path $Path)) { Write-Error "Cannot find $Path. Copy .env.example to .env and edit it first."; return }
Get-Content $Path | ForEach-Object {
    $line = $_.Trim()
    if ($line -eq "" -or $line.StartsWith("#")) { return }
    $k, $v = $line -split "=", 2
    Set-Item -Path "Env:$($k.Trim())" -Value $v.Trim()
}
Write-Host "Loaded variables from $Path (values are not printed)."
