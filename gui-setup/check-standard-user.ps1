# Run the packaged library installation with the privileges of an ordinary PC user.
$ErrorActionPreference = 'Stop'
$name = 'DevynInstallerTest'
$fixture = Join-Path $env:PUBLIC 'DevynSetupTest'
$secret = [Guid]::NewGuid().ToString('N') + 'a9!'
$account = New-LocalUser -Name $name -Password (ConvertTo-SecureString $secret -AsPlainText -Force)
try {
    $users = Get-LocalGroup -SID 'S-1-5-32-545'
    if (!(Get-LocalGroupMember $users | Where-Object SID -eq $account.SID)) {
        Add-LocalGroupMember -Group $users -Member $account
    }
    Copy-Item 'build/gui-setup/unpacked-windows' $fixture -Recurse
    Copy-Item 'gui-setup/check_standard_user.py' $fixture
    $report = New-Item -ItemType Directory -Path "$fixture/report"
    & icacls $fixture /grant "*$($account.SID):(OI)(CI)RX" /Q | Out-Null
    if ($LASTEXITCODE) { throw 'Could not grant read access to test payload' }
    & icacls $report.FullName /grant "*$($account.SID):(OI)(CI)M" /Q | Out-Null
    if ($LASTEXITCODE) { throw 'Could not prepare test report folder' }
    $python = (Get-Command python.exe).Source
    Start-Service seclogon
    $credential = [PSCredential]::new("$env:COMPUTERNAME\$name", (ConvertTo-SecureString $secret -AsPlainText -Force))
    $child = Start-Process $python -Credential $credential -LoadUserProfile -WorkingDirectory $fixture -ArgumentList '-I -X utf8 check_standard_user.py' -PassThru
    if (!$child.WaitForExit(240000)) {
        $child.Kill()
        throw 'Standard user process did not finish'
    }
    if (Test-Path "$report/result.txt") { Get-Content "$report/result.txt" }
    if ($child.ExitCode -ne 0 -or !(Test-Path "$report/passed")) {
        throw "Standard user installation test failed (exit code $($child.ExitCode))"
    }
} finally {
    Remove-LocalUser -SID $account.SID
}
