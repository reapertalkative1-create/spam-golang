$ErrorActionPreference = 'Stop'
$src = Resolve-Path 'gui-setup/Setup.cs'
$out = (Resolve-Path 'build/gui-setup').Path
& python gui-setup/bundle_windows.py "$out/windows.zip"
if ($LASTEXITCODE) { throw 'Could not prepare the Windows Python libraries' }
$csc = "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$exe = "$out\Cai-DEVYN-GO.exe"
& $csc /nologo /target:winexe /platform:x64 /codepage:65001 /optimize+ "/out:$exe" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.IO.Compression.dll "/resource:$out\windows.zip,windows.zip" "/resource:$out\vps.zip,vps.zip" $src
if ($LASTEXITCODE) { throw 'Compiler failed' }
foreach ($mode in 'windows','vps') {
    $target = "$out\unpacked-$mode"
    $p = Start-Process $exe -ArgumentList @('--verify-package',$mode,"`"$target`"") -Wait -PassThru
    if ($p.ExitCode -ne 0 -or !(Test-Path "$target\app\deploy\oneclick\wizard.py")) { throw "Missing embedded $mode application" }
}
# Exercise the entry point a user double-clicks and both destination labels.
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$window = Start-Process $exe -PassThru
try {
    $until = [DateTime]::UtcNow.AddSeconds(20)
    do {
        Start-Sleep -Milliseconds 200
        $window.Refresh()
    } until ($window.MainWindowHandle -ne [IntPtr]::Zero -or $window.HasExited -or [DateTime]::UtcNow -gt $until)
    if ($window.HasExited -or $window.MainWindowHandle -eq [IntPtr]::Zero) { throw 'Installer window did not open' }
    $element = [System.Windows.Automation.AutomationElement]::FromHandle($window.MainWindowHandle)
    foreach ($label in 'Cài trên máy Windows này', 'Cài lên VPS Ubuntu') {
        $condition = [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::NameProperty, $label)
        if (!$element.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $condition)) { throw "Missing setup button: $label" }
    }
} finally {
    if (!$window.HasExited) {
        [void]$window.CloseMainWindow()
        if (!$window.WaitForExit(5000)) { $window.Kill() }
    }
}
