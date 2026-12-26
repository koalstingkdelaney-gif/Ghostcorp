[CmdletBinding()]
param(
 [ValidateRange(5,120)][int]$RawInputDurationSeconds=30,
 [switch]$SkipRawInputCapture,
 [switch]$IncludePerformance,
 [ValidateRange(5,3600)][int]$PerformanceDurationSeconds=60,
 [string]$ProcessName,
 [string]$OutputDirectory=(Join-Path ([Environment]::GetFolderPath('Desktop')) 'GhostCorp-Multiseat-TestSuite')
)
$ErrorActionPreference='Stop'
if($PSVersionTable.PSVersion.Major -lt 5){throw 'PowerShell 5.1 or newer is required.'}
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$tests=Join-Path $root 'tests/windows-multiseat/Test-GhostCorpMultiseat.ps1'
$probe=Join-Path $PSScriptRoot 'Test-GhostCorpRawInputDevices.ps1'
$diag=Join-Path $PSScriptRoot 'Get-GhostCorpSeatDiagnostics.ps1'
$perf=Join-Path $PSScriptRoot 'Measure-GhostCorpSeatPerformance.ps1'
if(!(Test-Path -LiteralPath $OutputDirectory)){New-Item -ItemType Directory -Path $OutputDirectory -Force|Out-Null}
$stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
$results=New-Object System.Collections.Generic.List[object]
function Add-Result([string]$n,[string]$s,[string]$d){
 $results.Add([pscustomobject]@{test=$n;status=$s;details=$d})
 $c=if($s -eq 'PASS'){'Green'}elseif($s -eq 'BLOCKED'){'Yellow'}else{'Red'}
 Write-Host ("{0}: {1} - {2}" -f $s,$n,$d) -ForegroundColor $c
}
function Run-Child([string]$name,[string]$file,[string[]]$childArgs){
 $exe=Join-Path $PSHOME 'powershell.exe'
 $invokeArgs=@('-NoProfile','-ExecutionPolicy','Bypass','-File',$file)+$childArgs
 & $exe @invokeArgs
 $childExitCode=$LASTEXITCODE
 if($childExitCode -eq 0){Add-Result $name 'PASS' 'Exit code 0.'}else{Add-Result $name 'FAIL' ("Exit code "+$childExitCode)}
 return $childExitCode
}
Write-Host 'GhostCorp Windows Multiseat Safe Test Suite' -ForegroundColor Cyan
Write-Host 'Read-only. No drivers, registry, BIOS, accounts, power plans, or device assignments are changed.'
$failed=$false
if(Run-Child 'Syntax and seat-profile validation' $tests @()){$failed=$true}
if(Run-Child 'Raw Input C# compile validation' $probe @('-ValidateOnly')){$failed=$true}
$diagPath=Join-Path $OutputDirectory ("Diagnostics-{0}.txt" -f $stamp)
if(Run-Child 'OS and hardware diagnostics' $diag @('-OutputPath',$diagPath)){$failed=$true}
$audioGpuPath=Join-Path $OutputDirectory ("Audio-GPU-{0}.json" -f $stamp)
$audioGpu=Join-Path $PSScriptRoot 'Get-GhostCorpAudioGpuDiagnostics.ps1'
if(Run-Child 'Audio endpoint and GPU inventory' $audioGpu @('-OutputPath',$audioGpuPath)){$failed=$true}
if(Test-Path -LiteralPath $audioGpuPath){Add-Result 'Audio/GPU inventory report' 'PASS' $audioGpuPath}else{Add-Result 'Audio/GPU inventory report' 'FAIL' 'Report missing.';$failed=$true}
if(Test-Path -LiteralPath $diagPath){Add-Result 'Diagnostics report file' 'PASS' $diagPath}else{Add-Result 'Diagnostics report file' 'FAIL' 'Report missing.';$failed=$true}
try{
 $pnp=@(Get-PnpDevice -PresentOnly -ErrorAction Stop)
 $kb=@($pnp|Where-Object Class -eq 'Keyboard');$ms=@($pnp|Where-Object Class -eq 'Mouse');$au=@($pnp|Where-Object Class -eq 'MEDIA')
 $mo=@(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorID -ErrorAction Stop|Where-Object Active)
 Add-Result 'Keyboard inventory' $(if($kb.Count){'PASS'}else{'FAIL'}) ("Present PnP entries: "+$kb.Count)
 Add-Result 'Mouse inventory' $(if($ms.Count){'PASS'}else{'FAIL'}) ("Present PnP entries: "+$ms.Count)
 Add-Result 'Audio inventory' $(if($au.Count){'PASS'}else{'BLOCKED'}) ("MEDIA devices: "+$au.Count+"; routing is not tested.")
 Add-Result 'Monitor inventory' $(if($mo.Count){'PASS'}else{'BLOCKED'}) ("Active monitor entries: "+$mo.Count)
}catch{Add-Result 'PnP and monitor inventory' 'BLOCKED' $_.Exception.Message}
if(!$SkipRawInputCapture){
 $rawPath=Join-Path $OutputDirectory ("RawInput-{0}.json" -f $stamp)
 if(Run-Child 'Physical background Raw Input capture' $probe @('-DurationSeconds',[string]$RawInputDurationSeconds,'-BackgroundCapture','-OutputPath',$rawPath)){$failed=$true}
 if(Test-Path -LiteralPath $rawPath){
  try{$raw=Get-Content -LiteralPath $rawPath -Raw|ConvertFrom-Json;$n=@($raw.devicesObserved).Count
   Add-Result 'Raw Input report integrity' 'PASS' ("Distinct HID devices: "+$n+"; "+$rawPath)
   if($n -ge 4){Add-Result 'Four mapped HID devices observed' 'PASS' 'At least four HID devices generated events.'}else{Add-Result 'Four mapped HID devices observed' 'BLOCKED' ("Only "+$n+" observed; exercise all four during capture.")}
  }catch{Add-Result 'Raw Input report integrity' 'FAIL' $_.Exception.Message;$failed=$true}
 }else{Add-Result 'Raw Input report integrity' 'FAIL' 'Report missing.';$failed=$true}
}else{Add-Result 'Physical Raw Input capture' 'BLOCKED' 'Skipped by parameter.'}
if($IncludePerformance){
 $pd=Join-Path $OutputDirectory 'Performance';$pa=@('-DurationSeconds',[string]$PerformanceDurationSeconds,'-OutputDirectory',$pd)
 if($ProcessName){$pa+=@('-ProcessName',$ProcessName)}
 if(Run-Child 'Read-only performance telemetry' $perf $pa){$failed=$true}
}else{Add-Result 'Performance telemetry' 'BLOCKED' 'Not run; add -IncludePerformance. FPS and 1% lows need a repeatable game benchmark.'}
Add-Result 'Independent seat isolation' 'BLOCKED' 'Not implemented or safely testable by this suite on Windows 11 Home.'
Add-Result 'Separate Windows sessions' 'BLOCKED' 'Not implemented; multiple displays do not create separate sessions.'
Add-Result 'Input suppression or redirection' 'BLOCKED' 'Not implemented; Raw Input only observes activity.'
Add-Result 'Independent audio routing' 'BLOCKED' 'Inventory only; per-seat audio routing is not implemented.'
Add-Result 'Per-seat GPU assignment' 'BLOCKED' 'GPU profile values are hints, not enforced routing.'
$report=Join-Path $OutputDirectory ("TestSuite-{0}.json" -f $stamp)
$summary=[ordered]@{schemaVersion='1.0';product='GhostCorp Windows Multiseat Safe Test Suite';generatedAt=(Get-Date).ToString('o');machine=$env:COMPUTERNAME;powershellVersion=$PSVersionTable.PSVersion.ToString();result=if($failed){'FAIL'}else{'PASS_WITH_BLOCKED_CAPABILITIES'};passed=@($results.ToArray()|Where-Object status -eq 'PASS').Count;failed=@($results.ToArray()|Where-Object status -eq 'FAIL').Count;blocked=@($results.ToArray()|Where-Object status -eq 'BLOCKED').Count;tests=@($results.ToArray());notProofOfIndependentMultiseat=$true}
$summary|ConvertTo-Json -Depth 8|Set-Content -LiteralPath $report -Encoding UTF8
Write-Host ("Suite: {0} | PASS {1} | FAIL {2} | BLOCKED {3}" -f $summary.result,$summary.passed,$summary.failed,$summary.blocked)
Write-Host ("JSON report: "+$report) -ForegroundColor Cyan
if($failed){exit 1}
