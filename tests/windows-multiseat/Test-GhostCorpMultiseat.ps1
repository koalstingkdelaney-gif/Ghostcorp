$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$toolDir = Join-Path $root 'tools/windows-multiseat'
$scripts = @('Get-GhostCorpSeatDiagnostics.ps1','New-GhostCorpSeatProfile.ps1','Start-GhostCorpSeatSetup.ps1','Measure-GhostCorpSeatPerformance.ps1','Test-GhostCorpRawInputDevices.ps1','Update-GhostCorpRawInputProbe.ps1','Invoke-GhostCorpMultiseatTestSuite.ps1','Get-GhostCorpAudioGpuDiagnostics.ps1')
foreach ($name in $scripts) {
    $path = Join-Path $toolDir $name
    $tokens = $null
    $parseErrors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors.Count -gt 0) {
        $parseErrors | ForEach-Object { Write-Error ($name + ': ' + $_.Message) }
        throw ('PowerShell parse failed: ' + $name)
    }
    Write-Host ('PASS PowerShell syntax: ' + $name)
}
$setupSource = Get-Content -LiteralPath (Join-Path $toolDir 'Start-GhostCorpSeatSetup.ps1') -Raw
foreach ($required in @("Class='AudioEndpoint'","displayNumber=$s.DisplayNumber",'audioEndpoints=$audioEndpoints','mediaControllers=$mediaControllers')) {
    if ($setupSource -notlike ('*' + $required + '*')) { throw ('Setup editor is missing inventory/profile field: ' + $required) }
}
$profileSource = Get-Content -LiteralPath (Join-Path $toolDir 'New-GhostCorpSeatProfile.ps1') -Raw
if ($profileSource -notlike '*audioEndpoints = @(Get-GcPnpInventory -Classes @(''AudioEndpoint''))*') {
    throw 'Profile generator must inventory Windows audio endpoints separately from media controllers.'
}
Write-Host 'PASS setup editor stores display order and distinguishes audio endpoints from media controllers'
$rawInputSource = Get-Content -LiteralPath (Join-Path $toolDir 'Test-GhostCorpRawInputDevices.ps1') -Raw
$requiredSeatMap = @('VID_0D62&PID_D96E','VID_03F0&PID_2941','VID_046D&PID_C318','VID_046D&PID_C077','seat-1','seat-2','seatActivity','seatLabel','inputType','header.Type == 0 ? "mouse"','header.Type == 1 ? "keyboard"')
foreach ($required in $requiredSeatMap) {
    if ($rawInputSource -notlike ('*' + $required + '*')) {
        throw ('Missing logical input-seat mapping element: ' + $required)
    }
}
Write-Host 'PASS logical keyboard/mouse seat map contains all four configured hardware IDs and Raw Input device-type classification'
$validator = Join-Path $toolDir 'New-GhostCorpSeatProfile.ps1'
$temp = Join-Path ([System.IO.Path]::GetTempPath()) ('gc-seat-test-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $temp | Out-Null
try {
    $valid = [ordered]@{
        schemaVersion = '1.0'
        seats = @(
            [ordered]@{ id='seat-1'; sessionMode='shared-non-isolated'; monitorInstanceId='DISPLAY-A'; displayNumber=1; gpuPreference='high-performance'; keyboardInstanceIds=@('KBD-A'); mouseInstanceIds=@('MOUSE-A') },
            [ordered]@{ id='seat-2'; sessionMode='shared-non-isolated'; monitorInstanceId='DISPLAY-B'; displayNumber=2; gpuPreference='power-saving'; keyboardInstanceIds=@('KBD-B'); mouseInstanceIds=@('MOUSE-B') }
        )
    }
    $validPath = Join-Path $temp 'valid.json'
    $valid | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $validPath -Encoding UTF8
    $powershellExe = Join-Path $PSHOME 'powershell.exe'
    $validProcess = Start-Process -FilePath $powershellExe -ArgumentList ('-NoProfile -File "{0}" -ValidateConfigPath "{1}"' -f $validator, $validPath) -Wait -PassThru -NoNewWindow
    if ($validProcess.ExitCode -ne 0) { throw ('Valid profile was rejected; exit code ' + $validProcess.ExitCode) }
    Write-Host 'PASS valid two-seat profile'
    $invalid = $valid | ConvertTo-Json -Depth 8 | ConvertFrom-Json
    $invalid.seats[1].keyboardInstanceIds = @('KBD-A')
    $invalidPath = Join-Path $temp 'duplicate.json'
    $invalid | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $invalidPath -Encoding UTF8
    $invalidProcess = Start-Process -FilePath $powershellExe -ArgumentList ('-NoProfile -File "{0}" -ValidateConfigPath "{1}"' -f $validator, $invalidPath) -Wait -PassThru -NoNewWindow
    if ($invalidProcess.ExitCode -ne 2) { throw ('Duplicate keyboard profile should exit 2; got ' + $invalidProcess.ExitCode) }
    Write-Host 'PASS duplicate device assignment rejected'
    $invalidDisplay = $valid | ConvertTo-Json -Depth 8 | ConvertFrom-Json
    $invalidDisplay.seats[1].displayNumber = 1
    $invalidDisplayPath = Join-Path $temp 'duplicate-display.json'
    $invalidDisplay | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $invalidDisplayPath -Encoding UTF8
    $invalidDisplayProcess = Start-Process -FilePath $powershellExe -ArgumentList ('-NoProfile -File "{0}" -ValidateConfigPath "{1}"' -f $validator, $invalidDisplayPath) -Wait -PassThru -NoNewWindow
    if ($invalidDisplayProcess.ExitCode -ne 2) { throw ('Duplicate display assignment should exit 2; got ' + $invalidDisplayProcess.ExitCode) }
    Write-Host 'PASS duplicate display assignment rejected'
}
finally {
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
}
