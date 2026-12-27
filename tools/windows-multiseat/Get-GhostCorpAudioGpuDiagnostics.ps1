[CmdletBinding()]
param([string]$OutputPath = (Join-Path ([Environment]::GetFolderPath('Desktop')) ('GhostCorp-Audio-GPU-{0}.json' -f (Get-Date -Format 'yyyyMMdd-HHmmss'))))
$ErrorActionPreference = 'Stop'
$audioEndpoints = @()
$audioDevices = @()
$displayAdapters = @()
$monitors = @()
try {
    $audioEndpoints = @(Get-PnpDevice -PresentOnly -Class AudioEndpoint -ErrorAction Stop | Select-Object FriendlyName, InstanceId, Status, Class)
} catch { }
try {
    $audioDevices = @(Get-CimInstance Win32_SoundDevice -ErrorAction Stop | Select-Object Name, Manufacturer, Status, PNPDeviceID)
} catch { }
try {
    $displayAdapters = @(Get-CimInstance Win32_VideoController -ErrorAction Stop | Select-Object Name, DriverVersion, Status, PNPDeviceID, VideoModeDescription, AdapterRAM)
} catch { }
try {
    $monitors = @(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorID -ErrorAction Stop | ForEach-Object {
        [pscustomobject]@{
            InstanceId = $_.InstanceName
            FriendlyName = [System.Text.Encoding]::ASCII.GetString($_.UserFriendlyName).Trim([char]0)
            Active = [bool]$_.Active
        }
    })
} catch { }
$report = [ordered]@{
    schemaVersion = '1.0'
    product = 'GhostCorp Audio and GPU Read-only Diagnostics'
    generatedAt = (Get-Date).ToString('o')
    computerName = $env:COMPUTERNAME
    audioEndpoints = @($audioEndpoints)
    audioHardware = @($audioDevices)
    displayAdapters = @($displayAdapters)
    monitors = @($monitors)
    findings = [ordered]@{
        audioEndpointCount = $audioEndpoints.Count
        displayAdapterCount = $displayAdapters.Count
        activeMonitorCount = @($monitors | Where-Object Active).Count
        audioRoutingApplied = $false
        gpuAssignmentApplied = $false
        note = 'Inventory only. Windows per-app audio and graphics preferences are not independent seat routing and are not changed by this tool.'
    }
    safety = [ordered]@{ readOnly = $true; changesSettings = $false; changesRegistry = $false; assignsDevices = $false }
}
$parent = Split-Path -Parent $OutputPath
if ($parent -and -not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $OutputPath -Encoding UTF8
Write-Host 'GhostCorp audio/GPU inventory saved:' -ForegroundColor Green
Write-Host $OutputPath -ForegroundColor Cyan
Write-Host ("Audio endpoints: {0} | Display adapters: {1} | Active monitors: {2}" -f $report.findings.audioEndpointCount,$report.findings.displayAdapterCount,$report.findings.activeMonitorCount)
Write-Host 'Read-only inventory. No audio routing or GPU assignment was changed.'
