# A temporary tailnet-only proxy and disposable Hub database. Does not touch existing routes.
[CmdletBinding()]
param([int]$Port = 18810, [int]$HttpsPort = 8447)
$ErrorActionPreference = 'Stop'
$tail = 'C:\Program Files\Tailscale\tailscale.exe'
$python = (Get-Command python.exe -ErrorAction Stop).Source
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$fixture = Join-Path $root '.test-tailscale-fixture'
$probeHost = 'desktop-fr5l1et.tail6a2adc.ts.net'
$remoteHost = "${probeHost}:$HttpsPort"
$base = "https://$remoteHost"
$secret = 'isolated-fixture-secret-not-used-by-live-hub'
$hub = $null
$proxy = $null
$oldLocalAppData = $env:LOCALAPPDATA
$oldSecret = $env:CXP_REMOTE_SECRET
if (Test-Path -LiteralPath $fixture) { throw 'Fixture directory already exists; refusing to reuse it.' }
$before = (& $tail serve status --json | ConvertFrom-Json)
if ($LASTEXITCODE -ne 0) { throw 'Could not inspect Tailscale Serve configuration.' }
if ($before.Web.PSObject.Properties.Name -contains $remoteHost) { throw 'Test HTTPS port is already configured.' }
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { throw 'Test local port is already in use.' }
New-Item -ItemType Directory -Path $fixture | Out-Null
try {
    $env:LOCALAPPDATA = $fixture
    $env:CXP_REMOTE_SECRET = $secret
    $hub = Start-Process -FilePath $python -WorkingDirectory $root -WindowStyle Hidden -PassThru `
        -ArgumentList @('-B', 'local\server.py', '--profile', 'createxp-hub', '--port', "$Port", '--allow-remote-host', $remoteHost, '--no-session-launch') `
        -RedirectStandardOutput (Join-Path $fixture 'hub.out') -RedirectStandardError (Join-Path $fixture 'hub.err')
    for ($i=0; $i -lt 40; $i++) {
        if ($hub.HasExited) { throw 'Isolated Hub exited during startup.' }
        if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { break }
        Start-Sleep -Milliseconds 250
    }
    if (-not (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)) { throw 'Isolated Hub did not listen.' }
    # Foreground Serve owns only this port and removes its route when this process ends.
    $proxy = Start-Process -FilePath $tail -WindowStyle Hidden -PassThru `
        -ArgumentList @('serve', "--https=$HttpsPort", '--yes', "http://127.0.0.1:$Port") `
        -RedirectStandardOutput (Join-Path $fixture 'proxy.out') -RedirectStandardError (Join-Path $fixture 'proxy.err')
    $response = Join-Path $fixture 'response.json'
    $status = ''
    for ($i=0; $i -lt 40; $i++) {
        if ($proxy.HasExited) { throw 'Temporary Tailscale Serve exited.' }
        $status = & curl.exe --silent --show-error --noproxy '*' --max-time 3 -o $response -w '%{http_code}' "$base/api/session" 2>$null
        if ($status -eq '401') { break }
        Start-Sleep -Milliseconds 500
    }
    if ($status -ne '401') { throw "Unauthenticated request did not return 401 (got $status)." }
    $spoof = & curl.exe --silent --show-error --noproxy '*' --max-time 5 -o $response -w '%{http_code}' `
        -H "Host: 127.0.0.1:$Port" "$base/api/session"
    if ($spoof -notin @('401', '403', '404')) { throw "Spoofed host was not rejected (got $spoof)." }
    $authorized = & curl.exe --silent --show-error --noproxy '*' --max-time 5 -o $response -w '%{http_code}' `
        --user "director:$secret" "$base/api/session"
    if ($authorized -ne '200') { throw "Authenticated session request failed (got $authorized)." }
    $session = Get-Content -Raw -LiteralPath $response | ConvertFrom-Json
    if (-not $session.token) { throw 'Authenticated session response had no token.' }
    $body = '{"kind":"directive","agent":"codex","title":"Isolated proxy test","scope":"fixture","body":"fixture"}'
    $badOrigin = & curl.exe --silent --show-error --noproxy '*' --max-time 5 -o $response -w '%{http_code}' `
        --user "director:$secret" -H 'Content-Type: application/json' -H 'Origin: https://invalid.example' `
        -H "X-MycoHub-Session: $($session.token)" --data-raw $body "$base/api/workspaces/mycohub/correspondence"
    if ($badOrigin -ne '403') { throw "Wrong-origin request was not rejected (got $badOrigin)." }
    $good = & curl.exe --silent --show-error --noproxy '*' --max-time 5 -o $response -w '%{http_code}' `
        --user "director:$secret" -H 'Content-Type: application/json' -H "Origin: $base" `
        -H "X-MycoHub-Session: $($session.token)" --data-raw $body "$base/api/workspaces/mycohub/correspondence"
    if ($good -ne '201') { throw "Authorized write to fixture failed (got $good)." }
    Write-Output "PASS: Tailscale HTTPS unauthenticated=$status spoofed-host=$spoof authenticated=$authorized wrong-origin=$badOrigin fixture-write=$good"
} finally {
    if ($proxy -and -not $proxy.HasExited) { Stop-Process -Id $proxy.Id -Force }
    if ($hub -and -not $hub.HasExited) { Stop-Process -Id $hub.Id -Force }
    $env:LOCALAPPDATA = $oldLocalAppData
    $env:CXP_REMOTE_SECRET = $oldSecret
}
