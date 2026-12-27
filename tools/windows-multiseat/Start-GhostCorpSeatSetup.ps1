[CmdletBinding()]
param([string]$OutputPath = (Join-Path ([Environment]::GetFolderPath('Desktop')) ('GhostCorp-Seat-Profile-{0}.json' -f (Get-Date -Format 'yyyyMMdd-HHmmss'))))
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

function Get-Devices([string[]]$Classes) {
    try { @(Get-PnpDevice -PresentOnly | Where-Object { $_.Class -in $Classes } | ForEach-Object { [pscustomobject]@{Label="$($_.FriendlyName) [$($_.Class)]";Id=[string]$_.InstanceId;Class=$_.Class} }) } catch { @() }
}
function Get-Monitors {
    try { @(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorID | ForEach-Object { $n=[System.Text.Encoding]::ASCII.GetString($_.UserFriendlyName).Trim([char]0); [pscustomobject]@{Label="$n [$($_.InstanceName)]";Id=[string]$_.InstanceName} }) } catch { @() }
}
function New-Combo($x,$y,$w) {
    $c=New-Object System.Windows.Forms.ComboBox
    $c.Location=New-Object System.Drawing.Point($x,$y); $c.Size=New-Object System.Drawing.Size($w,25)
    $c.DropDownStyle='DropDownList'; return $c
}
function New-Checks($x,$y,$w,$h) {
    $c=New-Object System.Windows.Forms.CheckedListBox
    $c.Location=New-Object System.Drawing.Point($x,$y); $c.Size=New-Object System.Drawing.Size($w,$h); $c.CheckOnClick=$true
    return $c
}
$all=Get-Devices @('Keyboard','Mouse')
$keyboards=@($all | Where-Object Class -eq 'Keyboard')
$mice=@($all | Where-Object Class -eq 'Mouse')
$audioEndpoints=Get-Devices @('AudioEndpoint')
$mediaControllers=Get-Devices @('MEDIA')
$monitors=Get-Monitors

$form=New-Object System.Windows.Forms.Form
$form.Text='GhostCorp Multiseat Companion | Draft Seat Setup'
$form.StartPosition='CenterScreen'; $form.Size=New-Object System.Drawing.Size(980,790)
$warning=New-Object System.Windows.Forms.Label
$warning.Text='DRAFT ONLY. No input isolation, Windows sessions, device reassignment, driver installation or system changes are performed.'
$warning.Location=New-Object System.Drawing.Point(15,10); $warning.Size=New-Object System.Drawing.Size(940,38); $warning.ForeColor=[Drawing.Color]::DarkRed
$form.Controls.Add($warning)
$seats=@()
$specs=@(@{Id='seat-1';DisplayNumber=1;Title='Seat 1 | Primary gaming';Gpu='high-performance';X=15},@{Id='seat-2';DisplayNumber=2;Title='Seat 2 | Secondary work';Gpu='power-saving';X=495})
foreach($s in $specs) {
    $g=New-Object System.Windows.Forms.GroupBox
    $g.Text=$s.Title; $g.Location=New-Object System.Drawing.Point($s.X,55); $g.Size=New-Object System.Drawing.Size(465,590); $form.Controls.Add($g)
    $l=New-Object System.Windows.Forms.Label; $l.Text=('Display {0}' -f $s.DisplayNumber); $l.Location=New-Object System.Drawing.Point(12,25); $l.Size=New-Object System.Drawing.Size(80,20); $g.Controls.Add($l)
    $m=New-Combo 100 22 345
    [void]$m.Items.Add([pscustomobject]@{Label='Unassigned';Id=''})
    foreach($d in $monitors){[void]$m.Items.Add($d)}
    $m.DisplayMember='Label'; $m.SelectedIndex=0; $g.Controls.Add($m)
    $l=New-Object System.Windows.Forms.Label; $l.Text='GPU preference'; $l.Location=New-Object System.Drawing.Point(12,58); $l.Size=New-Object System.Drawing.Size(85,20); $g.Controls.Add($l)
    $gpu=New-Combo 100 55 345
    foreach($v in @('high-performance','power-saving','system-default')){[void]$gpu.Items.Add($v)}
    $gpu.SelectedItem=$s.Gpu; $g.Controls.Add($gpu)
    $l=New-Object System.Windows.Forms.Label; $l.Text='Keyboards'; $l.Location=New-Object System.Drawing.Point(12,92); $l.Size=New-Object System.Drawing.Size(120,20); $g.Controls.Add($l)
    $k=New-Checks 12 113 433 92; foreach($d in $keyboards){[void]$k.Items.Add($d)}; $g.Controls.Add($k)
    $l=New-Object System.Windows.Forms.Label; $l.Text='Mice'; $l.Location=New-Object System.Drawing.Point(12,211); $l.Size=New-Object System.Drawing.Size(120,20); $g.Controls.Add($l)
    $mi=New-Checks 12 232 433 92; foreach($d in $mice){[void]$mi.Items.Add($d)}; $g.Controls.Add($mi)
    $l=New-Object System.Windows.Forms.Label; $l.Text='Audio endpoints (Windows playback/recording)'; $l.Location=New-Object System.Drawing.Point(12,330); $l.Size=New-Object System.Drawing.Size(300,20); $g.Controls.Add($l)
    $a=New-Checks 12 351 433 92; foreach($d in $audioEndpoints){[void]$a.Items.Add($d)}; $g.Controls.Add($a)
    $l=New-Object System.Windows.Forms.Label; $l.Text='Session: shared-non-isolated. Separate Windows identity is not configured.'; $l.Location=New-Object System.Drawing.Point(12,465); $l.Size=New-Object System.Drawing.Size(430,42); $l.ForeColor=[Drawing.Color]::DarkRed; $g.Controls.Add($l)
    $seats+= [pscustomobject]@{Id=$s.Id;DisplayNumber=$s.DisplayNumber;Monitor=$m;Gpu=$gpu;Keyboards=$k;Mice=$mi;Audio=$a}
}
$status=New-Object System.Windows.Forms.Label
$status.Location=New-Object System.Drawing.Point(18,660); $status.Size=New-Object System.Drawing.Size(650,55); $status.Text='Display order is a hint. Audio endpoints are inventoried separately from media controllers.'
$form.Controls.Add($status)
$save=New-Object System.Windows.Forms.Button
$save.Text='Validate and Save Draft'; $save.Location=New-Object System.Drawing.Point(710,665); $save.Size=New-Object System.Drawing.Size(235,40); $form.Controls.Add($save)
$save.Add_Click({
    try {
        $items=@()
        foreach($s in $seats) {
            $items += [pscustomobject]@{
                id=$s.Id
                displayNumber=$s.DisplayNumber
                label=$(if($s.Id -eq 'seat-1'){'Primary gaming seat'}else{'Secondary work seat'})
                sessionMode='shared-non-isolated'
                monitorInstanceId=[string]$s.Monitor.SelectedItem.Id
                gpuPreference=[string]$s.Gpu.SelectedItem
                keyboardInstanceIds=@($s.Keyboards.CheckedItems | ForEach-Object {$_.Id})
                mouseInstanceIds=@($s.Mice.CheckedItems | ForEach-Object {$_.Id})
                audioEndpointInstanceIds=@($s.Audio.CheckedItems | ForEach-Object {$_.Id})
                usbHubInstanceIds=@()
                resourcePolicy=[ordered]@{priority=$(if($s.Id -eq 'seat-1'){'gaming-first'}else{'best-effort'});backgroundWorkloadLimitPercent=15;overclocking=$false;powerLimitChanges=$false}
            }
        }
        $conflicts=@()
        foreach($field in @('monitorInstanceId','keyboardInstanceIds','mouseInstanceIds')) {
            $values=foreach($s in $items){if($field -eq 'monitorInstanceId'){if($s.$field){$s.$field}}else{@($s.$field)}}
            $conflicts+=@($values | Where-Object {$_} | Group-Object | Where-Object Count -gt 1 | ForEach-Object {"$field duplicated: $($_.Name)"})
        }
        if($conflicts.Count){[Windows.Forms.MessageBox]::Show(($conflicts -join [Environment]::NewLine),'Assignment conflict') | Out-Null; return}
        $os=Get-CimInstance Win32_OperatingSystem; $cpu=Get-CimInstance Win32_Processor; $ram=Get-CimInstance Win32_ComputerSystem
        $cfg=[ordered]@{
            schemaVersion='1.0'; product='GhostCorp Windows Multiseat Companion'; profileStatus='draft'; generatedAt=(Get-Date).ToString('o')
            host=[ordered]@{computerName=$env:COMPUTERNAME;osCaption=$os.Caption;osVersion=$os.Version;cpu=@($cpu|ForEach-Object {$_.Name});physicalMemoryBytes=[int64]$ram.TotalPhysicalMemory;graphicsAdapters=@(Get-CimInstance Win32_VideoController|Select-Object Name,DriverVersion,PNPDeviceID,VideoModeDescription)}
            safety=[ordered]@{appliesChanges=$false;installsDrivers=$false;createsAccounts=$false;enablesAutostart=$false;note='Draft only. No device assignment, input isolation, session creation, or system setting is applied.'}
            seats=$items
            availableDevices=[ordered]@{monitors=$monitors;keyboardsAndMice=$all;audioEndpoints=$audioEndpoints;mediaControllers=$mediaControllers}
        }
        $cfg | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $OutputPath -Encoding UTF8
        $status.Text="Saved draft: $OutputPath"
        [Windows.Forms.MessageBox]::Show(("Draft saved. It does not activate multiseat." + [Environment]::NewLine + $OutputPath),'GhostCorp') | Out-Null
    } catch { [Windows.Forms.MessageBox]::Show($_.Exception.Message,'Save failed') | Out-Null }
})
[void]$form.ShowDialog()
