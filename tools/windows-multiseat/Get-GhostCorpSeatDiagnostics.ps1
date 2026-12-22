[CmdletBinding()]
param([string]$OutputPath = (Join-Path ([Environment]::GetFolderPath('Desktop')) ('GhostCorp-Multiseat-Diagnostics-{0}.txt' -f (Get-Date -Format 'yyyyMMdd-HHmmss'))))
$ErrorActionPreference = 'Continue'
$lines = New-Object System.Collections.Generic.List[string]
function Section([string]$Title) { $lines.Add(''); $lines.Add(('=' * 72)); $lines.Add($Title); $lines.Add(('=' * 72)) }
function Dump($Object) { if ($null -eq $Object) { $lines.Add('(no data returned)'); return }; ( $Object | Format-List * | Out-String -Width 220 ).TrimEnd().Split([Environment]::NewLine) | ForEach-Object { $lines.Add($_) } }
$lines.Add('GhostCorp Multiseat Diagnostics')
$lines.Add(('Generated: {0}' -f (Get-Date -Format o)))
$lines.Add('Read-only report. No settings, drivers, accounts, or device assignments were changed.')
Section 'Operating system'
Dump (Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,OSArchitecture,LastBootUpTime)
Section 'Computer and motherboard'
Dump (Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model,SystemType,TotalPhysicalMemory)
Dump (Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer,Product,Version)
Section 'Processor'
Dump (Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed)
Section 'Graphics adapters'
Dump (Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion,VideoModeDescription,PNPDeviceID)
Section 'Physical memory'
Dump (Get-CimInstance Win32_PhysicalMemory | Select-Object Manufacturer,PartNumber,Capacity,Speed,ConfiguredClockSpeed,DeviceLocator)
Section 'Monitors'
try { Dump (Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorID | ForEach-Object { $n = ([System.Text.Encoding]::ASCII.GetString($_.UserFriendlyName)).Trim([char]0); [pscustomobject]@{InstanceName=$_.InstanceName;FriendlyName=$n;Active=$_.Active} }) } catch { $lines.Add(('Monitor inventory unavailable: {0}' -f $_.Exception.Message)) }
Section 'Keyboard and mouse inventory'
Dump (Get-PnpDevice -PresentOnly | Where-Object { $_.Class -in @('Keyboard','Mouse') } | Select-Object Class,FriendlyName,Status,InstanceId)
Section 'Audio endpoints (PnP devices)'
Dump (Get-PnpDevice -PresentOnly | Where-Object { $_.Class -eq 'MEDIA' } | Select-Object FriendlyName,Status,InstanceId)
Section 'Disk and free space'
Dump (Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select-Object DeviceID,FileSystem,Size,FreeSpace)
Section 'Virtualization readiness indicators'
$cs = Get-CimInstance Win32_ComputerSystem
Dump ([pscustomobject]@{PowerShellVersion=$PSVersionTable.PSVersion.ToString();HypervisorPresent=$cs.HypervisorPresent;SecureBootStatus=$(try { Confirm-SecureBootUEFI } catch { 'Unavailable or legacy boot' })})
$lines | Set-Content -LiteralPath $OutputPath -Encoding UTF8
Write-Host ''
Write-Host 'GhostCorp diagnostics saved to:' -ForegroundColor Green
Write-Host $OutputPath -ForegroundColor Cyan
Write-Host 'Read-only inventory complete; no configuration was changed.'