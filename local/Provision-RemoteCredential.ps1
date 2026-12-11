[CmdletBinding()]
param([Parameter(Mandatory)][string]$CredentialPath)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'RemoteCredential.ps1')
if (Test-Path -LiteralPath $CredentialPath) { throw 'Credential file exists; preserve it and follow the rotation procedure.' }
$credential = Read-Host 'Enter the remote Studio credential (at least 32 characters)' -AsSecureString
try {
    Set-CxpRemoteCredential -Credential $credential -Path $CredentialPath
    Write-Output 'Credential protected for this Windows user. Store the same credential securely for your device.'
} finally { $credential.Dispose() }
