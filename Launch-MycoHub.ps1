[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8792,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
$build = (& git -C $root rev-parse HEAD 2>$null)
if ($LASTEXITCODE -ne 0) {
    throw "MycoHub must be launched from a Git worktree."
}
$build = $build.Trim()
$dataRoot = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $HOME '.local\share' }
$database = [IO.Path]::GetFullPath((Join-Path $dataRoot 'CreatEXP\MycoHub\phase1.sqlite3'))
$url = "http://127.0.0.1:$Port/"
$healthUrl = "${url}api/health"

function Get-MycoHubHealth {
    Invoke-RestMethod -UseBasicParsing -Uri $healthUrl -TimeoutSec 2
}

function Assert-MycoHubTarget($health) {
    $servedRoot = [IO.Path]::GetFullPath([string]$health.root).TrimEnd('\')
    $servedDatabase = [IO.Path]::GetFullPath([string]$health.database)
    if ($health.service -ne 'MycoHub' -or
        -not $servedRoot.Equals($root, [StringComparison]::OrdinalIgnoreCase) -or
        $health.build -ne $build -or
        -not $servedDatabase.Equals($database, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Port $Port is serving a different MycoHub worktree, build, or database. It was not restarted."
    }
}

$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    try {
        $health = Get-MycoHubHealth
    } catch {
        throw "Port $Port is occupied by a service that cannot identify itself as MycoHub. It was not changed."
    }
    Assert-MycoHubTarget $health
} else {
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $python) { $python = Get-Command python -ErrorAction Stop }
    $logDirectory = Split-Path -Parent $database
    New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
    $stdout = Join-Path $logDirectory "server-$stamp.log"
    $stderr = Join-Path $logDirectory "server-error-$stamp.log"
    $process = Start-Process -FilePath $python.Source `
        -ArgumentList @('-B', 'local\server.py', '--port', [string]$Port) `
        -WorkingDirectory $root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    $health = $null
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        if ($process.HasExited) {
            throw "MycoHub exited during startup. Check $stderr."
        }
        try {
            $health = Get-MycoHubHealth
            break
        } catch {
            Start-Sleep -Milliseconds 250
        }
    }
    if (-not $health) {
        throw "MycoHub did not become ready on port $Port. Check $stderr."
    }
    Assert-MycoHubTarget $health
}

if (-not $NoBrowser) {
    Start-Process "$url?project=create-xp-hub#hub-home"
}
