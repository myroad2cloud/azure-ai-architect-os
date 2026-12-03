#Requires -Version 7
<#
.SYNOPSIS
  Renders a .pptx to one PNG per slide so it can be looked at. Installs and changes nothing else.
.PARAMETER Deck
  Path to the .pptx. Output goes to a "renders" folder beside it (git-ignored with outputs/).
#>
param([Parameter(Mandatory)][string]$Deck)
$ErrorActionPreference = 'Stop'
$deck = (Resolve-Path $Deck).Path
$out = Join-Path (Split-Path $deck) 'renders'
New-Item -ItemType Directory -Force $out | Out-Null
$soffice = (Get-Command soffice -ErrorAction SilentlyContinue).Source
if (-not $soffice) { $soffice = @('C:\Program Files\LibreOffice\program\soffice.exe', 'C:\Program Files (x86)\LibreOffice\program\soffice.exe') | Where-Object { Test-Path $_ } | Select-Object -First 1 }
$ppm = (Get-Command pdftoppm -ErrorAction SilentlyContinue).Source
if (-not $ppm) { $ppm = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter pdftoppm.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName }
if (-not $soffice -or -not $ppm) { Write-Output 'BLOCKED  LibreOffice or pdftoppm not found'; exit 2 }
$stem = [IO.Path]::GetFileNameWithoutExtension($deck)
Get-ChildItem $out -Filter "$stem*" | Remove-Item -Force
& $soffice --headless --convert-to pdf --outdir $out $deck | Out-Null
& $ppm -r 60 -png (Join-Path $out "$stem.pdf") (Join-Path $out $stem)
Write-Output "PASS  rendered $((Get-ChildItem $out -Filter "$stem-*.png").Count) slides to $out"
