[CmdletBinding()]
param(
    [ValidateRange(5,3600)][int]$DurationSeconds = 60,
    [ValidateRange(1,30)][int]$IntervalSeconds = 2,
    [string]$ProcessName,
    [string]$OutputDirectory = (Join-Path ([Environment]::GetFolderPath('Desktop')) 'GhostCorp-Benchmarks')
)
$ErrorActionPreference = 'Stop'

try {
    if (-not (Test-Path -LiteralPath $OutputDirectory)) {
        New-Item -ItemType Directory -Path $OutputDirectory -Force -ErrorAction Stop | Out-Null
    }
} catch {
    Write-Error ("Cannot create telemetry output directory '{0}': {1}" -f $OutputDirectory,$_.Exception.Message)
    exit 2
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$csvPath = Join-Path $OutputDirectory "GhostCorp-telemetry-$stamp.csv"
$jsonPath = Join-Path $OutputDirectory "GhostCorp-telemetry-$stamp.json"
$rows = New-Object 'System.Collections.Generic.List[object]'
$gpuCounterAvailable = $false
$gpuCounterNote = $null

try {
    $null = Get-Counter -Counter '\GPU Engine(*)\Utilization Percentage' -MaxSamples 1 -ErrorAction Stop
    $gpuCounterAvailable = $true
} catch {
    $gpuCounterNote = $_.Exception.Message
}

Write-Host "Collecting read-only performance telemetry for $DurationSeconds seconds."
Write-Host "No processes, power settings, clocks, or device assignments will be changed."
$end = (Get-Date).AddSeconds($DurationSeconds)
$sampleNumber = 0

while ((Get-Date) -lt $end) {
    $now = Get-Date
    $sampleNumber++
    $cpu = $null
    $cpuSource = $null
    $cpuError = $null
    $memory = $null
    $memoryError = $null
    $gpu = @()
    $gpuError = $null
    $game = $null
    $processError = $null

    try {
        $cpuData = Get-CimInstance -ClassName Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" -ErrorAction Stop
        if ($null -ne $cpuData -and $null -ne $cpuData.PercentProcessorTime) {
            $cpu = [math]::Round([double]$cpuData.PercentProcessorTime,2)
            $cpuSource = 'Win32_PerfFormattedData_PerfOS_Processor'
        } else {
            throw 'CPU performance class returned no _Total value.'
        }
    } catch {
        $cpuError = $_.Exception.Message
        try {
            $cpuCounter = Get-Counter -Counter '\Processor(_Total)\% Processor Time' -ErrorAction Stop
            $cpu = [math]::Round([double]$cpuCounter.CounterSamples[0].CookedValue,2)
            $cpuSource = 'Get-Counter'
            $cpuError = $null
        } catch {
            $cpuError = $_.Exception.Message
        }
    }

    try {
        $os = Get-CimInstance -ClassName Win32_OperatingSystem -ErrorAction Stop
        if ($null -ne $os.FreePhysicalMemory) {
            $memory = [math]::Round(([double]$os.FreePhysicalMemory / 1024),0)
        } else {
            throw 'Windows did not return FreePhysicalMemory.'
        }
    } catch {
        $memoryError = $_.Exception.Message
    }

    if ($gpuCounterAvailable) {
        try {
            $gpuSample = Get-Counter -Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop
            $gpu = @($gpuSample.CounterSamples | Where-Object { $_.CookedValue -gt 0 } | ForEach-Object {
                [pscustomobject]@{
                    Instance = $_.InstanceName
                    UtilizationPercent = [math]::Round([double]$_.CookedValue,2)
                }
            })
        } catch {
            $gpuError = $_.Exception.Message
            $gpuCounterAvailable = $false
        }
    }

    if ($ProcessName) {
        try {
            $proc = Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($proc) {
                $game = [pscustomobject]@{
                    Name = $proc.ProcessName
                    CpuSeconds = if ($null -ne $proc.CPU) { [math]::Round([double]$proc.CPU,2) } else { $null }
                    WorkingSetBytes = [int64]$proc.WorkingSet64
                    Id = $proc.Id
                }
            }
        } catch {
            $processError = $_.Exception.Message
        }
    }

    $rows.Add([pscustomobject]@{
        Timestamp = $now.ToString('o')
        SampleNumber = $sampleNumber
        CpuTotalPercent = $cpu
        CpuSource = $cpuSource
        AvailableMemoryMB = $memory
        GpuEngines = @($gpu)
        TargetProcess = $game
        Errors = [pscustomobject]@{
            Cpu = $cpuError
            Memory = $memoryError
            Gpu = $gpuError
            Process = $processError
        }
    })

    Start-Sleep -Seconds $IntervalSeconds
}

if ($rows.Count -eq 0) {
    Write-Error 'No telemetry samples were collected.'
    exit 3
}

try {
    $csvRows = @($rows.ToArray() | ForEach-Object {
        [pscustomobject]@{
            Timestamp = $_.Timestamp
            SampleNumber = $_.SampleNumber
            CpuTotalPercent = $_.CpuTotalPercent
            CpuSource = $_.CpuSource
            AvailableMemoryMB = $_.AvailableMemoryMB
            GpuEngineCount = @($_.GpuEngines).Count
            TargetProcessCpuSeconds = if ($_.TargetProcess) { $_.TargetProcess.CpuSeconds } else { $null }
            TargetProcessWorkingSetBytes = if ($_.TargetProcess) { $_.TargetProcess.WorkingSetBytes } else { $null }
            SampleErrors = (@($_.Errors.PSObject.Properties | Where-Object Value | ForEach-Object { "$($_.Name): $($_.Value)" }) -join ' | ')
        }
    })
    $csvRows | Export-Csv -LiteralPath $csvPath -NoTypeInformation -Encoding UTF8 -ErrorAction Stop
} catch {
    Write-Error ("Could not write CSV telemetry: {0}" -f $_.Exception.Message)
    exit 4
}

$cpuValues = @($rows.ToArray() | Where-Object { $null -ne $_.CpuTotalPercent } | ForEach-Object { [double]$_.CpuTotalPercent })
$memoryValues = @($rows.ToArray() | Where-Object { $null -ne $_.AvailableMemoryMB } | ForEach-Object { [double]$_.AvailableMemoryMB })
$averageCpu = if ($cpuValues.Count) { [math]::Round((($cpuValues | Measure-Object -Average).Average),2) } else { $null }
$averageMemory = if ($memoryValues.Count) { [math]::Round((($memoryValues | Measure-Object -Average).Average),0) } else { $null }
$errorSamples = @($rows.ToArray() | Where-Object { $_.Errors.Cpu -or $_.Errors.Memory -or $_.Errors.Gpu -or $_.Errors.Process }).Count

$summary = [ordered]@{
    schemaVersion = '1.1'
    product = 'GhostCorp Read-only Performance Telemetry'
    capturedAt = (Get-Date).ToString('o')
    durationSeconds = $DurationSeconds
    intervalSeconds = $IntervalSeconds
    processFilter = $ProcessName
    gpuEngineCountersAvailable = $gpuCounterAvailable
    gpuCounterNote = $gpuCounterNote
    sampleCount = $rows.Count
    samplesWithErrors = $errorSamples
    averages = [ordered]@{
        cpuTotalPercent = $averageCpu
        availableMemoryMB = $averageMemory
    }
    samples = @($rows.ToArray())
    csvPath = $csvPath
    safety = [ordered]@{
        readOnly = $true
        changesSystemSettings = $false
        terminatesProcesses = $false
        changesPowerLimits = $false
    }
    limitations = @(
        'GPU engine counters may be unavailable on some Windows builds or drivers.',
        'Unavailable counters are recorded as null with diagnostic messages rather than aborting the entire capture.',
        'This is not an FPS benchmark. Use the same repeatable game benchmark for baseline and dual-seat runs.',
        'Compare average FPS, 1% lows and frame-time percentiles using a dedicated benchmark tool.'
    )
}
try {
    $summary | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $jsonPath -Encoding UTF8 -ErrorAction Stop
} catch {
    Write-Error ("Could not write JSON telemetry: {0}" -f $_.Exception.Message)
    exit 5
}

Write-Host "CSV: $csvPath"
Write-Host "JSON: $jsonPath"
Write-Host "Samples: $($rows.Count) | Samples with metric errors: $errorSamples"
Write-Host "Average CPU: $averageCpu% | Average available RAM: $averageMemory MB"
if ($null -eq $averageCpu -and $null -eq $averageMemory) {
    Write-Warning 'Files were saved, but Windows did not provide CPU or memory values. Inspect the per-sample Errors fields in the JSON.'
    exit 6
}
