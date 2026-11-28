param([Parameter(Mandatory=$true)][string]$Python)
$ErrorActionPreference='Stop'
& $Python -X utf8 ./oneclick/tests/loader_probe.py
if ($LASTEXITCODE -ne 0) { throw 'Windows process diagnostic failed' }
