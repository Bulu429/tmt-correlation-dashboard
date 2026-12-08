param(
  [int]$TimeoutSeconds = 180,
  [int]$StabilityChecks = 2,
  [int]$StabilityIntervalSeconds = 5
)
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$OutDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$DataDir = Join-Path $OutDir "data"
$UniversePath = Join-Path $DataDir "universe_full.json"
$XlsxPath = Join-Path $DataDir "wind_mv_1062.xlsx"
$CsvPath = Join-Path $DataDir "wind_mv_1062.csv"

function Release-Com($Object) {
  if ($null -ne $Object -and [Runtime.InteropServices.Marshal]::IsComObject($Object)) {
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($Object)
  }
}

# Step 1: Build clean input xlsx via python openpyxl
python -c "
import json, datetime as dt, openpyxl
from pathlib import Path
u = json.loads(Path(r'$UniversePath').read_text(encoding='utf-8'))
wb = openpyxl.Workbook()
ws = wb.active
ws.title = 'MV'
ws['A1'] = 'code'
ws['B1'] = dt.datetime(2026, 12, 4)
ws['B1'].number_format = 'yyyy-mm-dd'
for i, s in enumerate(u['stocks'], start=2):
    ws.cell(i, 1, s['code'])
    ws.cell(i, 2, f'=s_val_mv_ard(A{i},`$B`$1,100000000)')
wb.save(r'$XlsxPath')
print('Prepared xlsx with', len(u['stocks']), 'rows')
"

$wmain = Get-Process wmain -ErrorAction SilentlyContinue
if (-not $wmain) { throw "Wind terminal (wmain) is not running!" }

$excel = $null
$wb = $null
try {
  $excel = New-Object -ComObject Excel.Application
  $excel.Visible = $true
  $excel.DisplayAlerts = $false
  $excel.AskToUpdateLinks = $false
  $excel.EnableEvents = $true

  foreach ($xll in @("C:\Wind\Wind.NET.Client\WindNET\bin\Wind.Addin.Excel.xll","C:\Wind\Wind.NET.Client\WindNET\x64\Wind.Addin.Excel.xll")) {
    if (Test-Path -LiteralPath $xll) { try { [void]$excel.RegisterXLL($xll) } catch {}; break }
  }

  $wb = $excel.Workbooks.Open($XlsxPath, 0, $false)
  $ws = $wb.Worksheets.Item(1)
  $lastRow = $ws.UsedRange.Rows.Count
  $nCodes = $lastRow - 1

  try { $excel.CalculateFullRebuild() } catch {}
  try { $excel.CalculateUntilAsyncQueriesDone() } catch {}

  $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
  $stable = 0
  $prevKey = ""
  while ((Get-Date) -lt $deadline) {
    $calcDone = ($excel.CalculationState -eq 0)
    $vals = $ws.Range("B2:B${lastRow}").Value2
    $num = 0; $err = 0
    for ($r = 1; $r -le $nCodes; $r++) {
      $v = $vals.GetValue($r, 1)
      if ($v -is [double] -or $v -is [int] -or $v -is [decimal]) { $num++ }
      elseif ($null -ne $v -and [string]$v -match "^#|GETTING_DATA") { $err++ }
    }
    $key = ("n={0}/e={1}" -f $num, $err)
    Write-Host ("[{0}] calcDone={1} stable={2} :: {3}" -f (Get-Date -Format "HH:mm:ss"), $calcDone, $stable, $key)
    if ($calcDone -and ($err -eq 0) -and ($num -ge 1000) -and ($key -eq $prevKey)) { $stable++ } else { $stable = 0 }
    $prevKey = $key
    if ($stable -ge $StabilityChecks) { break }
    Start-Sleep -Seconds $StabilityIntervalSeconds
  }

  $wb.Save()
  $allVals = $ws.Range("A1:B${lastRow}").Value2
  $sb = New-Object System.Text.StringBuilder
  [void]$sb.AppendLine("code,mv_yi")
  for ($r = 2; $r -le $lastRow; $r++) {
    $c = [string]($allVals.GetValue($r, 1))
    $v = $allVals.GetValue($r, 2)
    $vs = if ($v -is [double] -or $v -is [int] -or $v -is [decimal]) { [string]$v } else { "" }
    [void]$sb.AppendLine("$c,$vs")
  }
  [System.IO.File]::WriteAllText($CsvPath, $sb.ToString(), [System.Text.UTF8Encoding]::new($true))
  Write-Host "Exported $CsvPath successfully!"
  exit 0
} finally {
  if ($null -ne $wb) { try { $wb.Close($false) } catch {}; Release-Com $wb }
  if ($null -ne $excel) { try { $excel.Quit() } catch {}; Release-Com $excel }
  [GC]::Collect(); [GC]::WaitForPendingFinalizers()
}
