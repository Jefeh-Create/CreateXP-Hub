# Candidate sign-in entry point. Install into Task Scheduler only after independent review.
[CmdletBinding()]
param(
    [ValidateRange(1, 65535)][int]$Port = 8810,
    [Parameter(Mandatory)][string]$CredentialPath,
    [string]$DataRoot
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'RemoteCredential.ps1')
$priorSecret = $env:CXP_REMOTE_SECRET
$priorDataRoot = $env:LOCALAPPDATA
try {
    if ($DataRoot) { $env:LOCALAPPDATA = [IO.Path]::GetFullPath($DataRoot) }
    $env:CXP_REMOTE_SECRET = Get-CxpRemoteCredential -Path $CredentialPath
    if ($env:CXP_REMOTE_SECRET.Length -lt 32) { throw 'Protected credential is invalid.' }
    & (Join-Path $PSScriptRoot '..\Launch-CreateXPHub.ps1') -Port $Port -NoBrowser
} finally {
    $env:CXP_REMOTE_SECRET = $priorSecret
    $env:LOCALAPPDATA = $priorDataRoot
}
