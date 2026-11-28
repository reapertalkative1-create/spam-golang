param([ValidateSet('windows','vps')][string]$Mode='windows', [switch]$TestBootstrap, [switch]$UpdateBackground)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
if (-not [Environment]::Is64BitOperatingSystem) { throw 'Can Windows 10/11 x64.' }
$state = Join-Path $env:LOCALAPPDATA 'DEVYN-Installer'
New-Item -ItemType Directory -Force -Path $state | Out-Null
$pythonHome = Join-Path $state 'Python313'
$pythonExe = Join-Path $pythonHome 'python.exe'
try {
  if ($UpdateBackground) {
    $runtime = Join-Path $env:LOCALAPPDATA 'DEVYN-Full\runtime\Scripts\python.exe'
    if (-not (Test-Path $runtime)) { throw 'Chua thay DEVYN da cai. Chay CAI_WINDOWS.cmd de cai moi.' }
    & $runtime -X utf8 (Join-Path $PSScriptRoot 'app\deploy\oneclick\update_background.py')
    if ($LASTEXITCODE -ne 0) { throw 'Chua cap nhat xong. Dung ban CMD cu bang Ctrl+C, cho dung xong roi thu lai.' }
    exit 0
  }
  if ($Mode -eq 'windows') {
    # PostgreSQL's ICU DLL requires the Microsoft C++ runtime, including MSVCP140.
    # Elevate only Microsoft's signed installer; DEVYN itself runs as the normal user.
    $vcMarker = Join-Path $state 'vcredist-installed.txt'
    if (-not (Test-Path $vcMarker) -or -not (Test-Path "$env:WINDIR\System32\msvcp140.dll")) {
      Write-Host 'Dang cai Microsoft Visual C++ Runtime. Bam Yes neu Windows hien cua so Microsoft.'
      $vcInstaller = Join-Path $state 'vc_redist.x64.exe'
      $vcUri = 'https://download.visualstudio.microsoft.com/download/pr/e9604e21-4b79-4096-a4b3-1b63d4b55b4d/CC0FF0EB1DC3F5188AE6300FAEF32BF5BEEBA4BDD6E8E445A9184072096B713B/VC_redist.x64.exe'
      $vcSha = 'CC0FF0EB1DC3F5188AE6300FAEF32BF5BEEBA4BDD6E8E445A9184072096B713B'
      if (-not (Test-Path $vcInstaller) -or (Get-FileHash $vcInstaller -Algorithm SHA256).Hash -ne $vcSha) {
        Invoke-WebRequest -UseBasicParsing -Uri $vcUri -OutFile $vcInstaller
      }
      if ((Get-FileHash $vcInstaller -Algorithm SHA256).Hash -ne $vcSha) { throw 'Checksum Microsoft Runtime khong khop.' }
      $vcSignature = Get-AuthenticodeSignature $vcInstaller
      if ($vcSignature.Status -ne 'Valid' -or $vcSignature.SignerCertificate.Subject -notmatch 'Microsoft Corporation') {
        throw 'Chu ky Microsoft Runtime khong hop le.'
      }
      $vcProcess = Start-Process -FilePath $vcInstaller -ArgumentList '/install /quiet /norestart' -Verb RunAs -PassThru -Wait
      if ($vcProcess.ExitCode -notin @(0,3010,1638) -or -not (Test-Path "$env:WINDIR\System32\msvcp140.dll")) {
        throw 'Khong cai duoc Microsoft Runtime. Hay khoi dong lai Windows roi thu lai.'
      }
      Set-Content -Path $vcMarker -Value $vcSha
    }
  }
  if (-not (Test-Path $pythonExe)) {
    Write-Host 'Dang tu cai Python rieng cho DEVYN. Ban khong can cai thu cong...'
    $installer = Join-Path $state 'python-installer.exe'
    $uri = 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe'
    $sha = '5DA012101BA2E17113A9A1CD901E9CE1441086F2B7ECB5DE06EC94163899A190'
    if (-not (Test-Path $installer) -or (Get-FileHash $installer -Algorithm SHA256).Hash -ne $sha) {
      Invoke-WebRequest -UseBasicParsing -Uri $uri -OutFile $installer
    }
    if ((Get-FileHash $installer -Algorithm SHA256).Hash -ne $sha) { throw 'Checksum Python khong khop.' }
    $signature = Get-AuthenticodeSignature $installer
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
      throw 'Chu ky Python khong hop le.'
    }
    $arguments = '/quiet InstallAllUsers=0 Include_launcher=0 Include_test=0 Include_doc=0 Include_pip=1 Include_tcltk=1 PrependPath=0 TargetDir="' + $pythonHome + '"'
    $process = Start-Process -FilePath $installer -ArgumentList $arguments -PassThru -Wait
    if ($process.ExitCode -notin @(0,3010) -or -not (Test-Path $pythonExe)) { throw 'Khong cai duoc Python. Hay khoi dong lai Windows roi thu lai.' }
  }
  if ($TestBootstrap) {
    & $pythonExe -c "import tkinter,venv,ssl; print('Private Python bootstrap OK')"
    if ($LASTEXITCODE -ne 0) { throw 'Python check failed' }
    exit 0
  }
  $wizard = Join-Path $PSScriptRoot 'app\deploy\oneclick\wizard.py'
  & $pythonExe -X utf8 $wizard $Mode
  if ($LASTEXITCODE -ne 0) { throw 'Bo cai bao loi. Xem thong bao trong cua so.' }
} catch {
  Write-Host ('LOI: '+ $_.Exception.Message) -ForegroundColor Red
  if (-not $TestBootstrap) { Read-Host 'Nhan Enter de dong' }
  exit 1
}
