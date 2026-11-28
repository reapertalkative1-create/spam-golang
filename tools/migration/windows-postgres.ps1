# Run the downloaded Windows API and companion against a private CI fixture.
$ErrorActionPreference = 'Stop'
$pg = Get-ChildItem "$env:ProgramFiles\PostgreSQL\*\bin\pg_ctl.exe" |
    Where-Object { $_.Directory.Parent.Name -match '^\d+$' } |
    Sort-Object { [int]$_.Directory.Parent.Name } -Descending |
    Select-Object -First 1
if (!$pg) { throw 'PostgreSQL installation missing on Windows runner' }
$bin = $pg.Directory.FullName
$dir = Join-Path $env:RUNNER_TEMP ('devyn-pg-' + [Guid]::NewGuid().ToString('N'))
$port = 45432
$started = $false
try {
    & "$bin\initdb.exe" -D $dir -U fixture -A trust --no-locale -E UTF8
    if ($LASTEXITCODE) { throw 'initdb failed' }
    & $pg.FullName -D $dir -l "$dir\startup.log" -o "-h 127.0.0.1 -p $port" -w start
    if ($LASTEXITCODE) { throw 'pg_ctl start failed' }
    $started = $true
    $env:TFCC_TEST_DATABASE_URL = "postgresql://fixture@127.0.0.1:$port/postgres"
    $env:DEVYN_TEST_BUNDLE = (Resolve-Path 'build/go').Path
    $env:PG_BINDIR = $bin
    $exe = Join-Path $env:DEVYN_TEST_BUNDLE 'DEVYN-GO-WINDOWS.exe'
    python tools/migration/compat.py $exe
    if ($LASTEXITCODE) { throw 'Windows package compatibility suite failed' }
    python tools/migration/restore_check.py $exe
    if ($LASTEXITCODE) { throw 'Windows cold restore rehearsal failed' }
} finally {
    if ($started) {
        & $pg.FullName -D $dir stop -w -m fast
        if ($LASTEXITCODE) { throw 'pg_ctl stop failed' }
    }
    if (Test-Path $dir) { Remove-Item -LiteralPath $dir -Recurse -Force }
}
