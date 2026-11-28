$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path 'build/go/DEVYN-GO-WINDOWS.exe').Path
New-Service -Name DEVYNGO -BinaryPathName ('"' + $exe + '" -listen 127.0.0.1:38787') -StartupType Manual | Out-Null
try {
    New-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\DEVYNGO' -Name Environment -PropertyType MultiString -Value @('TFCC_DATABASE_URL=postgresql://fixture@127.0.0.1:1/fixture') -Force | Out-Null
    foreach ($round in 1..2) {
        Start-Service DEVYNGO
        $ready = $false
        foreach ($attempt in 1..30) {
            try { $ready = (Invoke-RestMethod http://127.0.0.1:38787/health/live).status -eq 'ok' } catch {}
            if ($ready) { break }
            Start-Sleep -Milliseconds 250
        }
        if (-not $ready) { throw 'Service did not respond' }
        Stop-Service DEVYNGO
        if ((Get-Service DEVYNGO).Status -ne 'Stopped') { throw 'Service did not stop' }
    }
} finally {
    Stop-Service DEVYNGO -ErrorAction SilentlyContinue
    sc.exe delete DEVYNGO | Out-Null
}
