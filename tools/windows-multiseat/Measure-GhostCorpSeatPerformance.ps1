[CmdletBinding()]
param(
    [ValidateRange(5,3600)][int]$DurationSeconds = 60,
    [ValidateRange(1,30)][int]$IntervalSeconds = 2,
    [string]$ProcessName,
    [string]$OutputDirectory = (Join-Path ([Environment]::GetFolderPath('Desktop')) 'GhostCorp-Benchmarks')
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $OutputDirectory)) { New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$csvPath = Join-Path $OutputDirectory "GhostCorp-telemetry-$stamp.csv"
$jsonPath = Join-Path $OutputDirectory "GhostCorp-telemetry-$stamp.json"
$rows = New-Object System.Collections.Generic.List[object]
$counterPaths = @(
    '\Processor(_Total)\% Processor Time',
    '\Memory\Available MBytes',
    '\PhysicalDisk(_Total)\% Disk Time'
)
$gpuCounterAvailable = $false
try {
    $counterPaths += '\GPU Engine(*)\Utilization Percentage'
    $null = Get-Counter -Counter $counterPaths -MaxSamples 1 -ErrorAction Stop
    $gpuCounterAvailable = $true
} catch {
    $counterPaths = @('\Processor(_Total)\% Processor Time','\Memory\Available MBytes','\PhysicalDisk(_Total)\% Disk Time')
}
$end = (Get-Date).AddSeconds($DurationSeconds)
Write-Host "Collecting read-only performance telemetry for $DurationSeconds seconds."
Write-Host "No processes, power settings, clocks, or device assignments will be changed."
while ((Get-Date) -lt $end) {
    $now = Get-Date
    $cpu = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'").PercentProcessorTime
    $mem = Get-CimInstance Win32_OperatingSystem
    $gpu = @()
    if ($gpuCounterAvailable) {
        try {
            $sample = Get-Counter -Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop
            $gpu = @($sample.CounterSamples | Where-Object CookedValue -gt 0 | ForEach-Object {
                [pscustomobject]@{ Instance = $_.InstanceName; UtilizationPercent = [math]::Round($_.CookedValue,2) }
            })
        } catch { $gpu = @() }
    }
    $game = $null
    if ($ProcessName) {
        $p = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($p) { $game = [pscustomobject]@{ Name=$p.ProcessName; CpuSeconds=[math]::Round($p.CPU,2); WorkingSetBytes=[int64]$p.WorkingSet64; Id=$p.Id } }
    }
    $rows.Add([pscustomobject]@{
        Timestamp = $now.ToString('o')
        CpuTotalPercent = [double]$cpu
        AvailableMemoryMB = [math]::Round($mem.FreePhysicalMemory / 1024,0)
        GpuEngines = $gpu
        TargetProcess = $game
    })
    Start-Sleep -Seconds $IntervalSeconds
}
$rows | ForEach-Object {
    [pscustomobject]@{
        Timestamp=$_.Timestamp
        CpuTotalPercent=$_.CpuTotalPercent
        AvailableMemoryMB=$_.AvailableMemoryMB
        GpuEngineCount=$_.GpuEngines.Count
        TargetProcessCpuSeconds=$_.TargetProcess.CpuSeconds
        TargetProcessWorkingSetBytes=$_.TargetProcess.WorkingSetBytes
    }
} | Export-Csv -LiteralPath $csvPath -NoTypeInformation -Encoding UTF8
$summary = [ordered]@{
    schemaVersion='1.0'
    product='GhostCorp Read-only Performance Telemetry'
    capturedAt=(Get-Date).ToString('o')
    durationSeconds=$DurationSeconds
    intervalSeconds=$IntervalSeconds
    processFilter=$ProcessName
    gpuEngineCountersAvailable=$gpuCounterAvailable
    sampleCount=$rows.Count
    averages=[ordered]@{
        cpuTotalPercent=if($rows.Count){[math]::Round((($rows | Measure-Object CpuTotalPercent -Average).Average),2)}else{$null}
        availableMemoryMB=if($rows.Count){[math]::Round((($rows | Measure-Object AvailableMemoryMB -Average).Average),0)}else{$null}
    }
    samples=@($rows)
    csvPath=$csvPath
    safety=[ordered]@{readOnly=$true;changesSystemSettings=$false;terminatesProcesses=$false;changesPowerLimits=$false}
    limitations=@('GPU engine counters may be unavailable on some Windows builds or drivers.','This is not an FPS benchmark. Use the same repeatable game benchmark for baseline and dual-seat runs.','Compare average FPS, 1% lows and frame-time percentiles using a dedicated benchmark tool.')
}
$summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $jsonPath -Encoding UTF8
Write-Host "CSV: $csvPath"
Write-Host "JSON: $jsonPath"
Write-Host "Average CPU: $($summary.averages.cpuTotalPercent)% | Average available RAM: $($summary.averages.availableMemoryMB) MB"
