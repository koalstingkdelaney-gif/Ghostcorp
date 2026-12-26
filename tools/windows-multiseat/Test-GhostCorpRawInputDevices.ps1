[CmdletBinding()]
param(
    [ValidateRange(5,120)]
    [int]$DurationSeconds = 20,
    [string]$OutputPath = (Join-Path ([Environment]::GetFolderPath('Desktop')) ('GhostCorp-RawInput-Map-{0}.json' -f (Get-Date -Format 'yyyyMMdd-HHmmss'))),
    [switch]$ValidateOnly,
    [switch]$BackgroundCapture
)

$ErrorActionPreference = 'Stop'
if (-not $IsWindows -and $PSVersionTable.PSVersion.Major -ge 6) { throw 'This probe requires Windows.' }
if ($PSVersionTable.PSVersion.Major -lt 5) { throw 'Windows PowerShell 5.1 or newer is required.' }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$source = @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

public sealed class GhostCorpRawInputForm : Form
{
    [StructLayout(LayoutKind.Sequential)]
    private struct RAWINPUTDEVICE { public ushort UsagePage; public ushort Usage; public uint Flags; public IntPtr Target; }

    [StructLayout(LayoutKind.Sequential)]
    private struct RAWINPUTHEADER { public uint Type; public uint Size; public IntPtr Device; public IntPtr WParam; }

    [DllImport("user32.dll", SetLastError=true)]
    private static extern bool RegisterRawInputDevices(RAWINPUTDEVICE[] devices, uint count, uint size);

    [DllImport("user32.dll", SetLastError=true)]
    private static extern uint GetRawInputData(IntPtr rawInput, uint command, IntPtr data, ref uint size, uint headerSize);

    [DllImport("user32.dll", CharSet=CharSet.Unicode, SetLastError=true, EntryPoint="GetRawInputDeviceInfoW")]
    private static extern uint GetRawInputDeviceInfo(IntPtr device, uint command, StringBuilder data, ref uint size);

    private readonly Dictionary<string, int> counts = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
    private readonly Dictionary<string, string> inputTypes = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
    private readonly Label status = new Label();
    private readonly Timer timer = new Timer();
    private readonly int durationSeconds;
    private readonly bool backgroundCapture;
    public string RegistrationError { get; private set; }
    public Dictionary<string, int> Counts { get { return counts; } }
    public Dictionary<string, string> InputTypes { get { return inputTypes; } }

    public GhostCorpRawInputForm(int seconds, bool captureInBackground)
    {
        durationSeconds = seconds;
        backgroundCapture = captureInBackground;
        Text = "GhostCorp Raw Input Device Probe";
        Width = 560; Height = 170;
        StartPosition = FormStartPosition.CenterScreen;
        status.Dock = DockStyle.Fill;
        status.TextAlign = System.Drawing.ContentAlignment.MiddleCenter;
        status.Text = backgroundCapture ? "Background capture active. Use other windows and test each keyboard/mouse. Key contents are not recorded." : "Keep this window in front. Test each keyboard/mouse. Key contents are not recorded.";
        Controls.Add(status);
        timer.Interval = seconds * 1000;
        timer.Tick += delegate { timer.Stop(); Close(); };
        Shown += delegate {
            RAWINPUTDEVICE[] devices = new RAWINPUTDEVICE[2];
            devices[0].UsagePage = 0x01; devices[0].Usage = 0x06; devices[0].Flags = backgroundCapture ? 0x00000100u : 0u; devices[0].Target = Handle;
            devices[1].UsagePage = 0x01; devices[1].Usage = 0x02; devices[1].Flags = backgroundCapture ? 0x00000100u : 0u; devices[1].Target = Handle;
            if (!RegisterRawInputDevices(devices, (uint)devices.Length, (uint)Marshal.SizeOf(typeof(RAWINPUTDEVICE)))) {
                RegistrationError = "RegisterRawInputDevices failed: " + Marshal.GetLastWin32Error();
                status.Text = RegistrationError;
                timer.Interval = 1500;
                timer.Start();
                return;
            }
            timer.Start();
        };
    }

    private string GetDeviceName(IntPtr handle)
    {
        const uint RIDI_DEVICENAME = 0x20000007;
        uint chars = 0;
        GetRawInputDeviceInfo(handle, RIDI_DEVICENAME, null, ref chars);
        if (chars == 0) return "Unknown device";
        StringBuilder name = new StringBuilder((int)chars + 1);
        uint result = GetRawInputDeviceInfo(handle, RIDI_DEVICENAME, name, ref chars);
        return result == UInt32.MaxValue ? "Unknown device" : name.ToString();
    }

    protected override void WndProc(ref Message message)
    {
        const int WM_INPUT = 0x00FF;
        if (message.Msg == WM_INPUT)
        {
            uint size = 0;
            uint headerSize = (uint)Marshal.SizeOf(typeof(RAWINPUTHEADER));
            GetRawInputData(message.LParam, 0x10000003, IntPtr.Zero, ref size, headerSize);
            if (size >= headerSize)
            {
                IntPtr buffer = Marshal.AllocHGlobal((int)size);
                try
                {
                    if (GetRawInputData(message.LParam, 0x10000003, buffer, ref size, headerSize) != UInt32.MaxValue)
                    {
                        RAWINPUTHEADER header = (RAWINPUTHEADER)Marshal.PtrToStructure(buffer, typeof(RAWINPUTHEADER));
                        string name = GetDeviceName(header.Device);
                        if (!counts.ContainsKey(name)) counts[name] = 0;
                        counts[name]++;
                        inputTypes[name] = header.Type == 0 ? "mouse" : (header.Type == 1 ? "keyboard" : "other");
                        status.Text = "Capturing raw input device activity... " + counts.Count + " distinct device(s) observed. No key contents are stored.";
                    }
                }
                finally { Marshal.FreeHGlobal(buffer); }
            }
        }
        base.WndProc(ref message);
    }
}
'@

if (-not ('GhostCorpRawInputForm' -as [type])) {
    Add-Type -TypeDefinition $source -ReferencedAssemblies @('System.Windows.Forms','System.Drawing')
}
if ($ValidateOnly) {
    Write-Host 'PASS Raw Input probe C# source compiled successfully.'
    exit 0
}

$form = [GhostCorpRawInputForm]::new($DurationSeconds, [bool]$BackgroundCapture)
[void]$form.ShowDialog()
if ($form.RegistrationError) { throw $form.RegistrationError }

$events = @()
foreach ($entry in $form.Counts.GetEnumerator()) {
    $kind = if ($entry.Key -match 'VID_[0-9A-F]{4}&PID_[0-9A-F]{4}') { $matches[0] } else { 'Unresolved' }
    $inputType = if ($form.InputTypes.ContainsKey($entry.Key)) { $form.InputTypes[$entry.Key] } else { 'unknown' }
    $class = if ($entry.Key -match 'VID_046D') { 'Logitech USB device' } elseif ($entry.Key -match 'VID_03F0') { 'HP USB device' } elseif ($entry.Key -match 'VID_0D62') { 'VID_0D62 USB device' } else { 'Other or composite HID device' }
    $seat = if ($kind -eq 'VID_0D62&PID_D96E' -or $kind -eq 'VID_03F0&PID_2941') {
        [pscustomobject]@{ id='seat-1'; label='Primary gaming'; assignment='configured-device-map' }
    } elseif ($kind -eq 'VID_046D&PID_C318' -or $kind -eq 'VID_046D&PID_C077') {
        [pscustomobject]@{ id='seat-2'; label='Secondary workstation'; assignment='configured-device-map' }
    } else {
        [pscustomobject]@{ id='unassigned'; label='Unassigned device'; assignment='none' }
    }
    $events += [pscustomobject]@{
        deviceName=$entry.Key
        vendorProductId=$kind
        likelyDeviceFamily=$class
        inputType=$inputType
        seatId=$seat.id
        seatLabel=$seat.label
        assignmentSource=$seat.assignment
        observedInputEvents=[int]$entry.Value
    }
}

$seatActivity = @(
    [pscustomobject]@{ seatId='seat-1'; label='Primary gaming'; devicesObserved=@($events | Where-Object seatId -eq 'seat-1').Count; observedInputEvents=[int](($events | Where-Object seatId -eq 'seat-1' | Measure-Object observedInputEvents -Sum).Sum) }
    [pscustomobject]@{ seatId='seat-2'; label='Secondary workstation'; devicesObserved=@($events | Where-Object seatId -eq 'seat-2').Count; observedInputEvents=[int](($events | Where-Object seatId -eq 'seat-2' | Measure-Object observedInputEvents -Sum).Sum) }
    [pscustomobject]@{ seatId='unassigned'; label='Unassigned'; devicesObserved=@($events | Where-Object seatId -eq 'unassigned').Count; observedInputEvents=[int](($events | Where-Object seatId -eq 'unassigned' | Measure-Object observedInputEvents -Sum).Sum) }
)
$report = [ordered]@{
    schemaVersion = '1.2'
    product = 'GhostCorp Raw Input Device Probe'
    generatedAt = (Get-Date).ToString('o')
    captureDurationSeconds = $DurationSeconds
    captureMode = if ($BackgroundCapture) { 'background-input-sink' } else { 'foreground-only' }
    privacy = [ordered]@{
        recordsKeyContents = $false
        recordsMouseCoordinates = $false
        suppressesOrBlocksInput = $false
        changesDeviceAssignments = $false
    }
    devicesObserved = @($events)
    seatActivity = $seatActivity
    seatMapping = [ordered]@{
        seat1 = @('VID_0D62&PID_D96E','VID_03F0&PID_2941')
        seat2 = @('VID_046D&PID_C318','VID_046D&PID_C077')
        source = 'Built-in target-PC mapping; not a Windows device assignment'
    }
    note = 'Seat labels and inputType are classifications based on Raw Input device handles and configured hardware IDs. Raw Input observes device activity only. It does not route events to another app, suppress input, or isolate Windows sessions.'
}
$parent = Split-Path -Parent $OutputPath
if ($parent -and -not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
$report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $OutputPath -Encoding UTF8
Write-Host 'GhostCorp raw-input map saved:' -ForegroundColor Green
Write-Host $OutputPath -ForegroundColor Cyan
$events | Format-Table -AutoSize
Write-Host 'No key contents or mouse coordinates were recorded. This does not activate multiseat.'
