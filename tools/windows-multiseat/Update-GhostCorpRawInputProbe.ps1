# GhostCorp Raw Input Probe updater and launcher
# PowerShell 5.1 compatible. Downloads only the GhostCorp feature-branch probe.
[CmdletBinding()]
param(
    [ValidateRange(5,120)]
    [int]$DurationSeconds = 30,
    [switch]$BackgroundCapture
)

$ErrorActionPreference = 'Stop'
$sourceUrl = 'https://raw.githubusercontent.com/koalstingkdelaney-gif/Ghostcorp/feat/ghostcorp-multiseat-companion/tools/windows-multiseat/Test-GhostCorpRawInputDevices.ps1'
$installDir = Join-Path $env:LOCALAPPDATA 'GhostCorp\DualSeat'
$destination = Join-Path $installDir 'Test-GhostCorpRawInputDevices.ps1'
$legacyPath = Join-Path $env:TEMP 'GhostCorp-RawInput-Probe.ps1'
$stagingPath = Join-Path $installDir 'Test-GhostCorpRawInputDevices.ps1.download'

try {
    New-Item -ItemType Directory -Path $installDir -Force | Out-Null

    # Remove only the known obsolete temporary copy, not unrelated files.
    if (Test-Path -LiteralPath $legacyPath) {
        Remove-Item -LiteralPath $legacyPath -Force
        Write-Host 'Removed the old temporary probe copy.' -ForegroundColor Yellow
    }

    Invoke-WebRequest -Uri $sourceUrl -OutFile $stagingPath -UseBasicParsing
    if (-not (Test-Path -LiteralPath $stagingPath) -or (Get-Item -LiteralPath $stagingPath).Length -lt 1000) {
        throw 'The downloaded probe is missing or unexpectedly small.'
    }

    $downloaded = Get-Content -LiteralPath $stagingPath -Raw
    if ($downloaded -notmatch '\[switch\]\$BackgroundCapture' -or $downloaded -notmatch '\[switch\]\$ValidateOnly') {
        throw 'The downloaded script did not contain the expected options. The installed copy was not replaced.'
    }

    Move-Item -LiteralPath $stagingPath -Destination $destination -Force
    Write-Host "GhostCorp probe updated: $destination" -ForegroundColor Green

    $arguments = @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"' + $destination + '"'),'-DurationSeconds',[string]$DurationSeconds)
    if ($BackgroundCapture) { $arguments += '-BackgroundCapture' }

    $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $process = Start-Process -FilePath $powershell -ArgumentList $arguments -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw "Probe exited with code $($process.ExitCode)." }
}
catch {
    if (Test-Path -LiteralPath $stagingPath) {
        Remove-Item -LiteralPath $stagingPath -Force -ErrorAction SilentlyContinue
    }
    Write-Host "UPDATE/PROBE FAILED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
