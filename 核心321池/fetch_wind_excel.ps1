param(
  [int]$TimeoutSeconds = 600,
  [int]$StabilityChecks = 2,
  [int]$StabilityIntervalSeconds = 10
)
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$OutDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$DataDir = Join-Path $OutDir "data"
$UniversePath = Join-Path $DataDir "universe.json"
$XlsxPath = Join-Path $DataDir "wind_weekly_2023_2026.xlsx"
$CsvPath = Join-Path $DataDir "wind_weekly_close.csv"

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

$u = Get-Content -LiteralPath $UniversePath -Raw -Encoding UTF8 | ConvertFrom-Json
$codes = New-Object System.Collections.Generic.List[string]
foreach ($s in $u.stocks) { [void]$codes.Add([string]$s.code) }
foreach ($ix in $u.indices) { [void]$codes.Add([string]$ix.code) }
$nCodes = $codes.Count
Write-Host ("Loaded {0} Wind codes (stocks + indices)" -f $nCodes)

# Build weekly Friday dates from 2023-01-06 to 2026-12-04
$dates = New-Object System.Collections.Generic.List[datetime]
$d = [datetime]::Parse("2023-01-06")
$endDt = [datetime]::Parse("2026-12-04")
while ($d -le $endDt) {
  [void]$dates.Add($d)
  $d = $d.AddDays(7)
}
$nDates = $dates.Count
Write-Host ("Date grid: {0} Fridays ({1} to {2})" -f $nDates, $dates[0].ToString("yyyy-MM-dd"), $dates[$nDates-1].ToString("yyyy-MM-dd"))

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

  # Ensure Wind Excel Add-in XLL is loaded if present
  $windXllCandidates = @(
    "C:\Wind\Wind.NET.Client\WindNET\bin\Wind.Addin.Excel.xll",
    "C:\Wind\Wind.NET.Client\WindNET\x64\Wind.Addin.Excel.xll",
    "C:\Program Files\Wind\Wind.NET.Client\WindNET\bin\Wind.Addin.Excel.xll"
  )
  foreach ($xll in $windXllCandidates) {
    if (Test-Path -LiteralPath $xll) {
      Write-Host "Registering Wind XLL: $xll"
      try { [void]$excel.RegisterXLL($xll) } catch {}
      break
    }
  }

  $wb = $excel.Workbooks.Add()
  $ws = $wb.Worksheets.Item(1)
  $ws.Name = "周收盘价"

  # Write header row (A1 = "code", B1.. = Friday dates)
  $headerArr = New-Object 'object[,]' 1, ($nDates + 1)
  $headerArr.SetValue("code", 0, 0)
  for ($j = 0; $j -lt $nDates; $j++) {
    $headerArr.SetValue($dates[$j].ToOADate(), 0, ($j + 1))
  }
  $lastColLetter = ColLetter ($nDates + 1)
  $ws.Range("A1:${lastColLetter}1").Value2 = $headerArr
  $ws.Range("B1:${lastColLetter}1").NumberFormat = "yyyy-mm-dd"

  # Write codes in column A (A2..A{nCodes+1})
  $codeArr = New-Object 'object[,]' $nCodes, 1
  for ($i = 0; $i -lt $nCodes; $i++) {
    $codeArr.SetValue($codes[$i], $i, 0)
  }
  $lastRow = $nCodes + 1
  $ws.Range("A2:A${lastRow}").Value2 = $codeArr

  # Write Wind formula across B2:{lastColLetter}{lastRow} in one shot!
  # S_DQ_Close($A2, B$1, 3) -> Forward-adjusted close (same as TMT日度涨跌幅.xlsx)
  Write-Host ("Assigning Wind S_DQ_Close formulas to B2:{0}{1} ({2} cells)..." -f $lastColLetter, $lastRow, ($nCodes * $nDates))
  $ws.Range("B2:${lastColLetter}${lastRow}").Formula = '=S_DQ_Close($A2,B$1,3)'

  Write-Host "Triggering Wind calculation..."
  try { $excel.CalculateFullRebuild() } catch { Write-Host "CalculateFullRebuild warn: $_" }
  try { $excel.CalculateUntilAsyncQueriesDone() } catch { Write-Host "CalculateUntilAsyncQueriesDone warn: $_" }

  # Monitor 5 sample columns spread across 2023..2026
  $checkCols = @(2, 54, 106, 158, ($nDates + 1))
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
      $num = 0; $err = 0; $empty = 0; $nameErr = 0
      for ($r = 1; $r -le $nCodes; $r++) {
        $v = $colVals.GetValue($r, 1)
        if ($null -eq $v -or $v -eq "") { $empty++; continue }
        if ($v -is [double] -or $v -is [int] -or $v -is [decimal]) {
          $num++
        } else {
          $sv = [string]$v
          if ($sv -match "NAME\?") { $nameErr++; $err++ }
          elseif ($sv -match "^#|GETTING_DATA") { $err++ }
          else { $empty++ }
        }
      }
      if ($nameErr -gt 10) {
        throw "Wind Excel formula returned #NAME? ($nameErr cells in col $cIdx) - Wind Excel Add-in may not be loaded in COM instance."
      }
      if ($err -gt 0) { $hasErr = $true }
      $totalNum += $num
      [void]$parts.Add(("c{0}:n={1}/e={2}/m={3}" -f $cIdx, $num, $err, $empty))
    }
    $key = ($parts -join " | ")
    Write-Host ("[{0}] calcDone={1} stable={2} :: {3}" -f (Get-Date -Format "HH:mm:ss"), $calcDone, $stable, $key)
    if ($calcDone -and (-not $hasErr) -and ($totalNum -gt 500) -and ($key -eq $prevKey)) {
      $stable++
    } else {
      $stable = 0
    }
    $prevKey = $key
    if ($stable -ge $StabilityChecks) {
      Write-Host "Wind calculation stabilized!"
      break
    }
    Start-Sleep -Seconds $StabilityIntervalSeconds
  }

  if ($stable -lt $StabilityChecks) {
    throw "Timed out waiting for Wind calculation. Last state: $prevKey"
  }

  # Save workbook
  if (Test-Path -LiteralPath $XlsxPath) { Remove-Item -LiteralPath $XlsxPath -Force }
  $wb.SaveAs($XlsxPath, 51)
  Write-Host "Saved $XlsxPath"

  # Dump all values to CSV directly from COM array (super fast!)
  Write-Host "Exporting values to $CsvPath ..."
  $allVals = $ws.Range("A1:${lastColLetter}${lastRow}").Value2
  $sb = New-Object System.Text.StringBuilder
  # Header: date, code1, code2, ... (transposed: rows=dates, cols=codes)
  [void]$sb.Append("date")
  for ($r = 2; $r -le $lastRow; $r++) {
    [void]$sb.Append(",")
    [void]$sb.Append([string]($allVals.GetValue($r, 1)))
  }
  [void]$sb.AppendLine()

  for ($c = 2; $c -le ($nDates + 1); $c++) {
    $dtStr = $dates[$c - 2].ToString("yyyy-MM-dd")
    [void]$sb.Append($dtStr)
    for ($r = 2; $r -le $lastRow; $r++) {
      [void]$sb.Append(",")
      $v = $allVals.GetValue($r, $c)
      if ($v -is [double] -or $v -is [int] -or $v -is [decimal]) {
        [void]$sb.Append([string]$v)
      }
    }
    [void]$sb.AppendLine()
  }
  [System.IO.File]::WriteAllText($CsvPath, $sb.ToString(), [System.Text.UTF8Encoding]::new($true))
  Write-Host "Exported CSV successfully!"
  exit 0
} finally {
  if ($null -ne $wb) {
    try { $wb.Close($false) } catch {}
    Release-Com $wb
  }
  if ($null -ne $excel) {
    try { $excel.Quit() } catch {}
    Release-Com $excel
  }
  [GC]::Collect()
  [GC]::WaitForPendingFinalizers()
}
