# Windows DPAPI protects this credential for the current Windows user on this machine.
# Never log the plaintext or pass it on a command line.
function Set-CxpRemoteCredential {
    param([Parameter(Mandatory)][Security.SecureString]$Credential,
          [Parameter(Mandatory)][string]$Path)
    if ($Credential.Length -lt 32) { throw 'The remote credential must be at least 32 characters.' }
    $encrypted = ConvertFrom-SecureString -SecureString $Credential
    $parent = Split-Path -Parent ([IO.Path]::GetFullPath($Path))
    if (-not (Test-Path -LiteralPath $parent -PathType Container)) { throw 'Credential directory does not exist.' }
    # CreateNew avoids accidental replacement of an existing credential.
    $stream = [IO.File]::Open($Path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try {
        $writer = [IO.StreamWriter]::new($stream, [Text.Encoding]::ASCII)
        try { $writer.Write($encrypted) } finally { $writer.Dispose() }
    } finally { $stream.Dispose() }
}

function Get-CxpRemoteCredential {
    param([Parameter(Mandatory)][string]$Path)
    $encrypted = [IO.File]::ReadAllText($Path, [Text.Encoding]::ASCII)
    $secure = ConvertTo-SecureString -String $encrypted -ErrorAction Stop
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr); $secure.Dispose() }
}
