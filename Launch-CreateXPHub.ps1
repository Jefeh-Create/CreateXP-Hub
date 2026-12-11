# Create XP Hub launcher: the Create XP operations platform on its own port (8810) and data store.
# The MycoHub service on port 8792 is separate and is never started, stopped, or changed here.
[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8810,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')
$build = (& git -C $root rev-parse HEAD 2>$null)
if ($LASTEXITCODE -ne 0) {
    throw "Create XP Hub must be launched from a Git worktree."
}
$build = $build.Trim()
$dataRoot = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $HOME '.local\share' }
$database = [IO.Path]::GetFullPath((Join-Path $dataRoot 'CreatEXP\CreateXPHub\createxp-hub.sqlite3'))
$url = "http://127.0.0.1:$Port/"
$healthUrl = "${url}api/health"

function Get-CreateXPHubHealth {
    # Remote-enabled Hub profiles protect local requests too, because a proxy
    # may forward a forged Host header. Keep credentials out of process arguments.
    $headers = @{}
    if ($env:CXP_REMOTE_SECRET) {
        $bytes = [Text.Encoding]::UTF8.GetBytes("director:$($env:CXP_REMOTE_SECRET)")
        $headers.Authorization = 'Basic ' + [Convert]::ToBase64String($bytes)
    }
    Invoke-RestMethod -UseBasicParsing -Uri $healthUrl -TimeoutSec 2 -Headers $headers
}

function Assert-CreateXPHubTarget($health) {
    $servedRoot = [IO.Path]::GetFullPath([string]$health.root).TrimEnd('\')
    $servedDatabase = [IO.Path]::GetFullPath([string]$health.database)
    if ($health.service -ne 'Create XP Hub' -or
        -not $servedRoot.Equals($root, [StringComparison]::OrdinalIgnoreCase) -or
        $health.build -ne $build -or
        $health.buildInfo.commit -ne $build -or
        $health.buildInfo.state -ne 'clean' -or
        -not $servedDatabase.Equals($database, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Port $Port is serving a different or unverified service, worktree, build, or database. It was not restarted."
    }
}

$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    try {
        $health = Get-CreateXPHubHealth
    } catch {
        throw "Port $Port is occupied by a service that cannot identify itself as Create XP Hub. It was not changed."
    }
    Assert-CreateXPHubTarget $health
} else {
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    if (-not $python) { $python = Get-Command python -ErrorAction Stop }
    $logDirectory = Split-Path -Parent $database
    New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmssfff'
    $stdout = Join-Path $logDirectory "server-$stamp.log"
    $stderr = Join-Path $logDirectory "server-error-$stamp.log"
    # Optional per-machine settings, kept beside the database (not in Git): launch.json may name the
    # one private Tailscale address the Hub also answers, e.g. {"allowRemoteHost": "name.ts.net:8445"}.
    # Delete the file (or the key) to make the Hub local-only again.
    $arguments = @('-B', 'local\server.py', '--profile', 'createxp-hub', '--port', [string]$Port)
    $launchConfig = Join-Path $logDirectory 'launch.json'
    if (Test-Path $launchConfig) {
        $settings = Get-Content -Raw -Path $launchConfig | ConvertFrom-Json
        if ($settings.allowRemoteHost) { $arguments += @('--allow-remote-host', [string]$settings.allowRemoteHost) }
    }
    $process = Start-Process -FilePath $python.Source `
        -ArgumentList $arguments `
        -WorkingDirectory $root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    $health = $null
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        if ($process.HasExited) {
            throw "Create XP Hub exited during startup. Check $stderr."
        }
        try {
            $health = Get-CreateXPHubHealth
            break
        } catch {
            Start-Sleep -Milliseconds 250
        }
    }
    if (-not $health) {
        throw "Create XP Hub did not become ready on port $Port. Check $stderr."
    }
    Assert-CreateXPHubTarget $health
}

if (-not $NoBrowser) {
    Start-Process "${url}#hub-home"
}
