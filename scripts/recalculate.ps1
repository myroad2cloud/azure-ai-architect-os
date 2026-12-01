#Requires -Version 7
<#
.SYNOPSIS
  Recalculates a generated workbook in the installed Microsoft Excel and saves a calculated copy.
  Macros are disabled and external links are not updated. Exit 2 means Excel is unavailable.
#>
param([Parameter(Mandatory)][string]$Source, [Parameter(Mandatory)][string]$Destination)

$ErrorActionPreference = 'Stop'
$Source = (Resolve-Path -LiteralPath $Source).Path
$Destination = [IO.Path]::GetFullPath($Destination, $PWD.Path)
if (Test-Path -LiteralPath $Destination) { Write-Output "refusing to overwrite $Destination"; exit 1 }

try { $excel = New-Object -ComObject Excel.Application } catch { Write-Output 'Excel is not available'; exit 2 }
try {
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.AutomationSecurity = 3  # disable macros
    $book = $excel.Workbooks.Open($Source, 0, $true)
    $excel.CalculateFull()
    $book.SaveAs($Destination, 51)  # xlsx
    $book.Close($false)
    Write-Output "recalculated with Excel $($excel.Version)"
} finally {
    $excel.Quit()
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
}
