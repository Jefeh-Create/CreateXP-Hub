[CmdletBinding()]
param([Parameter(Mandatory)][string]$NewDirectory)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'RemoteCredential.ps1')
$folder = [IO.Path]::GetFullPath($NewDirectory)
if (Test-Path -LiteralPath $folder) { throw 'Choose a new rehearsal directory' }
[IO.Directory]::CreateDirectory($folder) | Out-Null
$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
$listener.Start()
$port = $listener.LocalEndpoint.Port
$listener.Stop()
$clock = [Diagnostics.Stopwatch]::StartNew()
$previous = $null
$python = (Get-Command python.exe).Source
$serverPath = Join-Path $PSScriptRoot 'server.py'
function Test-StudioAuth([string]$Value) {
    $request = [Net.HttpWebRequest]::Create("http://127.0.0.1:$port/api/health")
    $request.Timeout = 2000
    $request.Headers['Authorization'] = 'Basic ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("director:$Value"))
    try {
        $response = $request.GetResponse()
        try {
            $reader = [IO.StreamReader]::new($response.GetResponseStream())
            try { $health = $reader.ReadToEnd() | ConvertFrom-Json } finally { $reader.Dispose() }
            if (-not $health.database.StartsWith($folder + [IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Unexpected database' }
            return [int]$response.StatusCode
        } finally { $response.Dispose() }
    } catch [Net.WebException] {
        if (-not $_.Exception.Response) { throw }
        $failed = $_.Exception.Response
        try { return [int]$failed.StatusCode } finally { $failed.Dispose() }
    }
}
foreach ($version in 1,2) {
    $bytes = New-Object byte[] 48
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $path = Join-Path $folder "test-$version.dpapi"
    $secure = ConvertTo-SecureString ([Convert]::ToBase64String($bytes)) -AsPlainText -Force
    try { Set-CxpRemoteCredential -Credential $secure -Path $path } finally { $secure.Dispose() }
    $current = Get-CxpRemoteCredential -Path $path
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName = $python
    $info.Arguments = "-B `"$serverPath`" --profile createxp-hub --port $port --allow-remote-host fixture.example.ts.net:8444 --no-session-launch"
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.EnvironmentVariables['LOCALAPPDATA'] = $folder
    $info.EnvironmentVariables['CXP_REMOTE_SECRET'] = $current
    $child = [Diagnostics.Process]::Start($info)
    try {
        $ready = $false
        for ($i=0; $i -lt 60; $i++) {
            if ($child.HasExited) { throw 'Fixture service exited' }
            try { $ready = ((Test-StudioAuth $current) -eq 200) } catch [Net.WebException] { }
            if ($ready) { break }
            Start-Sleep -Milliseconds 200
        }
        if (-not $ready) { throw 'Fixture startup failed' }
        if ($version -eq 2 -and (Test-StudioAuth $previous) -ne 401) { throw 'Previous credential still works' }
    } finally {
        if (-not $child.HasExited) { $child.Kill() }
        $child.WaitForExit()
        $child.Dispose()
    }
    $previous = $current
}
$clock.Stop()
$result = [ordered]@{fixtureOnly=$true; protectedWindowsCredentials=2; firstAccepted=200; replacementAccepted=200; previousRejected=401; elapsedSeconds=$clock.Elapsed.TotalSeconds; recorded=[DateTime]::UtcNow.ToString('o')}
$result | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $folder 'rotation-result.json') -Encoding UTF8
$result | ConvertTo-Json
