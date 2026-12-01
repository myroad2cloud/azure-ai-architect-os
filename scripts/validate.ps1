#Requires -Version 7
<#
.SYNOPSIS
  Runs the release gates. Installs and changes nothing.
.PARAMETER Offline
  Skips the dependency audit, which queries a public vulnerability service. It is reported NOT RUN.
#>
param([switch]$Offline)

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$python = Join-Path $PWD '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { Write-Output 'BLOCKED  .venv is missing; see README.md'; exit 2 }

$results = [ordered]@{}
function Invoke-Gate([string]$Name, [scriptblock]$Command) {
    Write-Output "`n== $Name"
    $global:LASTEXITCODE = 0
    & $Command | Out-Host
    $script:results[$Name] = if ($LASTEXITCODE -eq 0) { 'PASS' } else { 'FAIL' }
}

Invoke-Gate 'lint' { & $python -m ruff check . }
Invoke-Gate 'tests' { & $python -m pytest -q }
Invoke-Gate 'workspace' { & $python -m engines.validation }
Invoke-Gate 'secrets' { & $python scripts/scan_secrets.py }
if ($Offline) {
    $results['dependency-audit'] = 'NOT RUN'
} else {
    Invoke-Gate 'dependency-audit' { & $python -m pip_audit -r requirements.lock --require-hashes --disable-pip }
}

Write-Output "`n== summary"
$results.GetEnumerator() | ForEach-Object { '{0,-8} {1}' -f $_.Value, $_.Key }
if ($results.Values -contains 'FAIL') { exit 1 }
if ($results.Values -contains 'NOT RUN') { Write-Output 'Incomplete: not a release pass.'; exit 3 }
exit 0
