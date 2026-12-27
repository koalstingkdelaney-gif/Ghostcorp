[CmdletBinding()]
param(
    [string]$OutputPath = (Join-Path ([Environment]::GetFolderPath('Desktop')) ('GhostCorp-Seat-Profile-{0}.json' -f (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [string]$ValidateConfigPath
)

$ErrorActionPreference = 'Stop'

function Get-GcPnpInventory {
    param([string[]]$Classes)
    try {
        Get-PnpDevice -PresentOnly | Where-Object { $_.Class -in $Classes } |
            Select-Object Class, FriendlyName, Status, InstanceId
    } catch {
        @()
    }
}

function Get-GcMonitors {
    try {
        Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorID | ForEach-Object {
            $name = [System.Text.Encoding]::ASCII.GetString($_.UserFriendlyName).Trim([char]0)
            [pscustomobject]@{
                InstanceId = $_.InstanceName
                FriendlyName = $name
                Active = [bool]$_.Active
            }
        }
    } catch {
        @()
    }
}

function Test-GcSeatProfile {
    param($Config)

    $errors = New-Object System.Collections.Generic.List[string]
    if ($Config.schemaVersion -ne '1.0') { $errors.Add('schemaVersion must be 1.0.') }
    if ($Config.seats.Count -ne 2) { $errors.Add('Exactly two seat definitions are required for this milestone.') }

    foreach ($seat in $Config.seats) {
        if ([string]::IsNullOrWhiteSpace([string]$seat.id)) { $errors.Add('Every seat needs an id.') }
        if ($seat.sessionMode -notin @('shared-non-isolated', 'separate-local-account-pending-approval')) {
            $errors.Add("Seat $($seat.id): unsupported sessionMode.")
        }
        if ($null -ne $seat.displayNumber -and [int]$seat.displayNumber -notin @(1,2)) { $errors.Add("Seat $($seat.id): displayNumber must be 1 or 2 when supplied.") }
        foreach ($field in @('monitorInstanceId','gpuPreference')) {
            if ($null -eq $seat.$field) { $errors.Add("Seat $($seat.id): $field is required (use an empty string if not assigned).") }
        }
    }

    foreach ($field in @('monitorInstanceId','displayNumber','keyboardInstanceIds','mouseInstanceIds')) {
        $values = foreach ($seat in $Config.seats) {
            if ($field -in @('monitorInstanceId','displayNumber')) {
                if (-not [string]::IsNullOrWhiteSpace([string]$seat.$field)) { [string]$seat.$field }
            } else {
                @($seat.$field) | Where-Object { -not [string]::IsNullOrWhiteSpace([string]$_) }
            }
        }
        $duplicates = @($values | Group-Object | Where-Object Count -gt 1)
        foreach ($duplicate in $duplicates) { $errors.Add("Device assignment conflict: $field '$($duplicate.Name)' is assigned to more than one seat.") }
    }

    [pscustomobject]@{ IsValid = ($errors.Count -eq 0); Errors = @($errors) }
}

if ($ValidateConfigPath) {
    if (-not (Test-Path -LiteralPath $ValidateConfigPath -PathType Leaf)) {
        throw "Configuration file not found: $ValidateConfigPath"
    }
    $config = Get-Content -LiteralPath $ValidateConfigPath -Raw | ConvertFrom-Json
    $result = Test-GcSeatProfile -Config $config
    if ($result.IsValid) {
        Write-Host 'Seat profile structure is valid. This does not activate multiseat or prove device isolation.' -ForegroundColor Green
        exit 0
    }
    $result.Errors | ForEach-Object { Write-Host ('INVALID: ' + $_) -ForegroundColor Red }
    exit 2
}

$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor
$gpus = @(Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, PNPDeviceID, VideoModeDescription)
$ram = Get-CimInstance Win32_ComputerSystem

$config = [ordered]@{
    schemaVersion = '1.0'
    product = 'GhostCorp Windows Multiseat Companion'
    profileStatus = 'draft'
    generatedAt = (Get-Date).ToString('o')
    host = [ordered]@{
        computerName = $env:COMPUTERNAME
        osCaption = $os.Caption
        osVersion = $os.Version
        cpu = @($cpu | ForEach-Object { $_.Name })
        physicalMemoryBytes = [int64]$ram.TotalPhysicalMemory
        graphicsAdapters = $gpus
    }
    safety = [ordered]@{
        appliesChanges = $false
        installsDrivers = $false
        createsAccounts = $false
        enablesAutostart = $false
        note = 'Draft only. displayNumber is the Windows display order hint; monitorInstanceId must be selected from inventory before activation. Keyboard and mouse IDs are configured hardware-ID match fragments. No device assignment, input isolation, session creation, or system setting is applied.'
    }
    seats = @(
        [ordered]@{
            id = 'seat-1'
            label = 'Primary gaming seat'
            sessionMode = 'shared-non-isolated'
            monitorInstanceId = ''
            displayNumber = 1
            gpuPreference = 'high-performance'
            keyboardInstanceIds = @('VID_0D62&PID_D96E')
            mouseInstanceIds = @('VID_03F0&PID_2941')
            audioEndpointInstanceIds = @()
            usbHubInstanceIds = @()
            resourcePolicy = [ordered]@{ priority = 'gaming-first'; backgroundWorkloadLimitPercent = 15; overclocking = $false; powerLimitChanges = $false }
        },
        [ordered]@{
            id = 'seat-2'
            label = 'Secondary work seat'
            sessionMode = 'shared-non-isolated'
            monitorInstanceId = ''
            displayNumber = 2
            gpuPreference = 'power-saving'
            keyboardInstanceIds = @('VID_046D&PID_C318')
            mouseInstanceIds = @('VID_046D&PID_C077')
            audioEndpointInstanceIds = @()
            usbHubInstanceIds = @()
            resourcePolicy = [ordered]@{ priority = 'best-effort'; backgroundWorkloadLimitPercent = 15; overclocking = $false; powerLimitChanges = $false }
        }
    )
    availableDevices = [ordered]@{
        monitors = @(Get-GcMonitors)
        keyboardsAndMice = @(Get-GcPnpInventory -Classes @('Keyboard','Mouse'))
        audioEndpoints = @(Get-GcPnpInventory -Classes @('AudioEndpoint'))
        mediaControllers = @(Get-GcPnpInventory -Classes @('MEDIA'))
    }
}

$parent = Split-Path -Parent $OutputPath
if ($parent -and -not (Test-Path -LiteralPath $parent)) {
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
}
$config | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $OutputPath -Encoding UTF8
Write-Host 'GhostCorp seat profile template created:' -ForegroundColor Green
Write-Host $OutputPath -ForegroundColor Cyan
Write-Host 'Edit the empty device IDs, then validate with -ValidateConfigPath. This file does not activate multiseat.'
