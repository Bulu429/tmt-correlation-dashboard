param(
  [int]$TimeoutSeconds = 300,
  [int]$StabilityChecks = 2,
  [int]$StabilityIntervalSeconds = 6
)
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$OutDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$DataDir = Join-Path $OutDir "data"
$XlsxPath = Join-Path $DataDir "wind_weekly_sw_indices_2023_2026.xlsx"
$CsvPath = Join-Path $DataDir "wind_weekly_sw_indices.csv"

function Release-Com($Object) {
  if ($null -ne $Object -and [Runtime.InteropServices.Marshal]::IsComObject($Object)) {
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($Object)
  }
}

function ColLetter([int]$colNum) {
  $dividend = $colNum
  $colName = ""
  while ($dividend -gt 0) {
    $modulo = ($dividend - 1) % 26
    $colName = [char](65 + $modulo) + $colName
    $dividend = [int][math]::Floor(($dividend - $modulo) / 26)
  }
  return $colName
}

$codes = @(
  "801010.SI","801030.SI","801040.SI","801050.SI","801110.SI","801120.SI",
  "801130.SI","801140.SI","801150.SI","801160.SI","801170.SI","801180.SI",
  "801200.SI","801210.SI","801230.SI","801710.SI","801720.SI","801730.SI",
  "801740.SI","801760.SI","801780.SI","801790.SI","801880.SI","801890.SI",
  "801950.SI","801960.SI","801970.SI","801980.SI",
  "000922.CSI","000300.SH","000852.SH"
)
$nCodes = $codes.Count

$dates = New-Object System.Collections.Generic.List[datetime]
$d = [datetime]::Parse("2023-01-06")
$endDt = [datetime]::Parse("2026-12-04")
while ($d -le $endDt) {
  [void]$dates.Add($d)
  $d = $d.AddDays(7)
}
$nDates = $dates.Count
Write-Host ("Fetching {0} SW/style indices x {1} Fridays..." -f $nCodes, $nDates)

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

  $wb = $excel.Workbooks.Add()
  $ws = $wb.Worksheets.Item(1)
  $ws.Name = "行业指数周收盘"

  $headerArr = New-Object 'object[,]' 1, ($nDates + 1)
  $headerArr.SetValue("code", 0, 0)
  for ($j = 0; $j -lt $nDates; $j++) { $headerArr.SetValue($dates[$j].ToOADate(), 0, ($j + 1)) }
  $lastColLetter = ColLetter ($nDates + 1)
  $ws.Range("A1:${lastColLetter}1").Value2 = $headerArr
  $ws.Range("B1:${lastColLetter}1").NumberFormat = "yyyy-mm-dd"

  $codeArr = New-Object 'object[,]' $nCodes, 1
  for ($i = 0; $i -lt $nCodes; $i++) { $codeArr.SetValue($codes[$i], $i, 0) }
  $lastRow = $nCodes + 1
  $ws.Range("A2:A${lastRow}").Value2 = $codeArr

  $ws.Range("B2:${lastColLetter}${lastRow}").Formula = '=S_DQ_Close($A2,B$1,3)'
  try { $excel.CalculateFullRebuild() } catch {}
  try { $excel.CalculateUntilAsyncQueriesDone() } catch {}

  $checkCols = @(2, 106, ($nDates + 1))
  $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
  $stable = 0
  $prevKey = ""

  while ((Get-Date) -lt $deadline) {
    $calcDone = ($excel.CalculationState -eq 0)
    $parts = New-Object System.Collections.Generic.List[string]
    $hasErr = $false
    $totalNum = 0
    foreach ($cIdx in $checkCols) {
      $colVals = $ws.Range($ws.Cells.Item(2, $cIdx), $ws.Cells.Item($lastRow, $cIdx)).Value2
      $num = 0; $err = 0
      for ($r = 1; $r -le $nCodes; $r++) {
        $v = $colVals.GetValue($r, 1)
        if ($v -is [double] -or $v -is [int] -or $v -is [decimal]) { $num++ }
        elseif ($null -ne $v -and [string]$v -match "^#|GETTING_DATA") { $err++ }
      }
      if ($err -gt 0) { $hasErr = $true }
      $totalNum += $num
      [void]$parts.Add(("c{0}:n={1}/e={2}" -f $cIdx, $num, $err))
    }
    $key = ($parts -join " | ")
    Write-Host ("[{0}] calcDone={1} stable={2} :: {3}" -f (Get-Date -Format "HH:mm:ss"), $calcDone, $stable, $key)
    if ($calcDone -and (-not $hasErr) -and ($totalNum -ge 85) -and ($key -eq $prevKey)) { $stable++ } else { $stable = 0 }
    $prevKey = $key
    if ($stable -ge $StabilityChecks) { break }
    Start-Sleep -Seconds $StabilityIntervalSeconds
  }

  if (Test-Path -LiteralPath $XlsxPath) { Remove-Item -LiteralPath $XlsxPath -Force }
  $wb.SaveAs($XlsxPath, 51)

  $allVals = $ws.Range("A1:${lastColLetter}${lastRow}").Value2
  $sb = New-Object System.Text.StringBuilder
  [void]$sb.Append("date")
  for ($r = 2; $r -le $lastRow; $r++) { [void]$sb.Append(","); [void]$sb.Append([string]($allVals.GetValue($r, 1))) }
  [void]$sb.AppendLine()
  for ($c = 2; $c -le ($nDates + 1); $c++) {
    [void]$sb.Append($dates[$c - 2].ToString("yyyy-MM-dd"))
    for ($r = 2; $r -le $lastRow; $r++) {
      [void]$sb.Append(",")
      $v = $allVals.GetValue($r, $c)
      if ($v -is [double] -or $v -is [int] -or $v -is [decimal]) { [void]$sb.Append([string]$v) }
    }
    [void]$sb.AppendLine()
  }
  [System.IO.File]::WriteAllText($CsvPath, $sb.ToString(), [System.Text.UTF8Encoding]::new($true))
  Write-Host "Exported $CsvPath successfully!"
  exit 0
} finally {
  if ($null -ne $wb) { try { $wb.Close($false) } catch {}; Release-Com $wb }
  if ($null -ne $excel) { try { $excel.Quit() } catch {}; Release-Com $excel }
  [GC]::Collect(); [GC]::WaitForPendingFinalizers()
}
