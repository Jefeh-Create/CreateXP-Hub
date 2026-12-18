#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$RelayRoot = 'C:\Users\jeyma\MycoQuest-Overnight\schedules\Relay'
)

$ErrorActionPreference = 'Stop'
$agents = @('claudius', 'codex', 'gemini', 'qwen')
$taskTypes = @('build', 'review', 'research', 'sort', 'docs')
$jobIdPattern = '\A[A-Za-z0-9_-]{8,64}\z'
$secretName = 'password|passwd|token|secret|api[ ._-]*key|credential|private'
$accountingKeys = @('cap_tokens', 'tokens_used')
$secretValue = @(
    '-----BEGIN [A-Z ]*PRIVATE KEY-----'
    '\b(?:sk[-_](?:proj[-_])?|gh[pousr]_|github_pat_|xox[baprs]-|AIza)[a-z0-9_-]{8,}'
    '\b(?:AKIA|ASIA)[A-Z0-9]{16}\b'
    '\beyJ[a-z0-9_-]+\.[a-z0-9_-]+\.[a-z0-9_-]+\b'
    '\bBearer[ \t]+[a-z0-9._~+/=-]{8,}'
    '\b(?:password|passwd|token|secret|api[ ._-]*key|credential|private[ ._-]*key)["'']?[ \t]*[:=][ \t]*["'']?[^\s"'']+'
    '://[^\s/:@]+:[^\s/@]+@'
    '\A(?:p[a@]ssw[o0]rd|p[a@]sswd)[0-9!@#$%^&*._-]*\z'
    '(?-i:\A(?=\S{8,}\z)(?=.*[A-Z])(?=.*[a-z])(?=.*[0-9])(?=.*[!@#$%^&*])[A-Za-z0-9!@#$%^&*]+\z)'
) -join '|'
$lexer = [regex]('\G[ \t\r\n]*(?:"(?:[^"\\\x00-\x1F]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"' +
    '|[{}\[\]:,]|(?:-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|true|false|null)(?=[ \t\r\n,\]}]|\z))')
$keySuffix = [regex]'\G[ \t\r\n]*:'
$utf8 = [Text.UTF8Encoding]::new($false, $true)
$jsonOptions = @{}
if ((Get-Command ConvertFrom-Json).Parameters.ContainsKey('DateKind')) {
    $jsonOptions.DateKind = 'String'
}

function Read-RelayJob([string]$Path) {
    $bytes = [IO.File]::ReadAllBytes($Path)
    try {
        $source = $utf8.GetString($bytes).TrimStart([char]0xFEFF)
    } catch [System.Text.DecoderFallbackException] {
        throw 'Job file must be UTF-8.'
    }

    # Windows PowerShell accepts some non-JSON syntax and discards duplicate keys.
    # Check the original tokens before deserializing. This schema uses unique key names
    # across its three objects, so a repeated key anywhere makes the job invalid.
    $keys = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    $end = 0
    $previous = ''
    foreach ($match in $lexer.Matches($source)) {
        $end = $match.Index + $match.Length
        $item = $match.Value.TrimStart()
        if (($previous -eq '' -and $item -ne '{') -or
            ($previous -eq ',' -and $item -in '}', ']')) {
            throw 'Job file must contain one JSON object.'
        }
        if ($item.StartsWith('"')) {
            # Parse a one-item array to decode JSON escapes.
            try {
                $value = ConvertFrom-Json -InputObject "[$item]" @jsonOptions
            } catch {
                throw 'Job file contains an invalid JSON string.'
            }
            if ($keySuffix.IsMatch($source, $end)) {
                if ($value -match $secretName -and $value -cnotin $accountingKeys) {
                    throw 'Job contains a secret-like property name.'
                }
                if (-not $keys.Add($value)) { throw 'Job contains a duplicate property name.' }
            } elseif ($value -match $secretValue) {
                throw 'Job contains a secret-like value.'
            }
        }
        $previous = $item
    }
    if ($previous -ne '}' -or $source.Substring($end) -cnotmatch '\A[ \t\r\n]*\z') {
        throw 'Job file must contain one JSON object.'
    }
    try {
        $job = ConvertFrom-Json -InputObject $source @jsonOptions
    } catch {
        throw 'Job file must contain one JSON object.'
    }
    return $job
}

function Assert-Fields($Object, [string]$Label, [string[]]$Required, [string[]]$Optional = @()) {
    if ($Object -isnot [pscustomobject]) { throw "$Label must be an object." }
    $names = $Object.PSObject.Properties.Name
    foreach ($name in $Required) {
        if ($name -cnotin $names) { throw "$Label is missing required field $name." }
    }
    foreach ($name in $names) {
        if ($name -cnotin ($Required + $Optional)) { throw "$Label contains an unknown field." }
    }
}

function Assert-Count($Value, [string]$Label) {
    if (($Value -isnot [int] -and $Value -isnot [long]) -or $Value -lt 0) {
        throw "$Label must be a nonnegative integer."
    }
}

function Assert-Job($Job, [string]$FileName) {
    Assert-Fields $Job 'Job' @('job_id', 'for', 'sender', 'task_id', 'project', 'task_type',
        'brief', 'files_to_read', 'return', 'gate', 'hop', 'usage', 'created_utc') @('hop_limit', 'next_for')
    if ($Job.job_id -isnot [string] -or $Job.job_id -cnotmatch $jobIdPattern -or
        $FileName -cne ($Job.job_id + '.json')) {
        throw 'job_id must be 8 to 64 ASCII letters, digits, hyphens or underscores and match the file name.'
    }
    if ($Job.for -isnot [string] -or $Job.for -cnotin $agents) { throw 'Invalid for agent.' }
    if ($Job.sender -isnot [string] -or $Job.sender -cnotin ($agents + 'director')) { throw 'Invalid sender.' }
    if ($Job.PSObject.Properties['next_for'] -and
        ($Job.next_for -isnot [string] -or $Job.next_for -cnotin $agents)) {
        throw 'Invalid next_for agent.'
    }
    if ($Job.task_type -isnot [string] -or $Job.task_type -cnotin $taskTypes) { throw 'Invalid task_type.' }
    foreach ($name in 'task_id', 'project', 'brief') {
        if ($Job.$name -isnot [string]) { throw "$name must be a string." }
    }
    if ([Globalization.StringInfo]::new($Job.brief).LengthInTextElements -gt 1200) {
        throw 'brief must have at most 1200 characters.'
    }
    if ($Job.files_to_read -isnot [array]) { throw 'files_to_read must be an array.' }
    foreach ($path in $Job.files_to_read) {
        if ($path -isnot [string] -or [string]::IsNullOrWhiteSpace($path) -or
            $path -match '\A[\\/]|[:*?"<>|\x00-\x1F]|(?:\A|[\\/])\.\.[ ]*(?:[\\/]|\z)') {
            throw 'files_to_read must contain repository-relative paths without parent traversal.'
        }
    }
    if ($Job.return -isnot [array] -or 'handoff' -cnotin $Job.return) {
        throw 'return must be an array that includes handoff.'
    }
    foreach ($item in $Job.return) {
        if ($item -isnot [string] -or [string]::IsNullOrWhiteSpace($item)) {
            throw 'return must contain nonblank strings.'
        }
    }
    Assert-Fields $Job.gate 'gate' @('required', 'reason')
    if ($Job.gate.required -isnot [bool] -or $Job.gate.reason -isnot [string]) {
        throw 'gate requires a Boolean required field and a string reason.'
    }
    Assert-Count $Job.hop 'hop'
    $limit = 4
    if ($Job.PSObject.Properties['hop_limit']) {
        Assert-Count $Job.hop_limit 'hop_limit'
        $limit = $Job.hop_limit
    }
    if ($Job.hop -gt $limit) { throw 'hop exceeds hop_limit.' }

    $counters = @('tokens_used', 'run_count', 'wall_clock_seconds')
    Assert-Fields $Job.usage 'usage' (@('agent', 'model', 'cap_tokens', 'cap_runs', 'cap_minutes') + $counters) @('cap_budget_usd', 'cap_turns')
    if ($Job.usage.agent -isnot [string] -or $Job.usage.agent -cnotin $agents -or
        $Job.usage.model -isnot [string]) {
        throw 'usage requires a valid agent and a string model.'
    }
    foreach ($name in @('cap_tokens', 'cap_runs') + $counters) {
        Assert-Count $Job.usage.$name "usage.$name"
    }
    $minutes = $Job.usage.cap_minutes
    if (($minutes -isnot [int] -and $minutes -isnot [long] -and
            $minutes -isnot [decimal] -and $minutes -isnot [double]) -or
        $minutes -lt 0 -or [double]::IsInfinity($minutes)) {
        throw 'usage.cap_minutes must be a finite nonnegative number.'
    }
    if ($Job.usage.PSObject.Properties['cap_budget_usd']) {
        $budget = $Job.usage.cap_budget_usd
        if (($budget -isnot [int] -and $budget -isnot [long] -and $budget -isnot [decimal] -and $budget -isnot [double]) -or $budget -le 0 -or [double]::IsInfinity($budget)) {
            throw 'usage.cap_budget_usd must be a finite positive number.'
        }
    }
    if ($Job.usage.PSObject.Properties['cap_turns']) { Assert-Count $Job.usage.cap_turns 'usage.cap_turns'; if ($Job.usage.cap_turns -lt 1) { throw 'usage.cap_turns must be positive.' } }
    if ($Job.hop -eq 0) {
        foreach ($name in $counters) {
            if ($Job.usage.$name -ne 0) { throw "usage.$name must start at zero." }
        }
    }

    $time = [DateTimeOffset]::MinValue
    if ($Job.created_utc -isnot [string] -or
        $Job.created_utc -cnotmatch '\A[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|\+00:00)\z' -or
        -not [DateTimeOffset]::TryParse($Job.created_utc, [Globalization.CultureInfo]::InvariantCulture,
            [Globalization.DateTimeStyles]::None, [ref]$time)) {
        throw 'created_utc must be an ISO 8601 UTC timestamp.'
    }
}

$root = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($RelayRoot)
$inboxes = @{}
foreach ($agent in $agents) {
    $inboxes[$agent] = [IO.Directory]::CreateDirectory((Join-Path $root "inbox/$agent")).FullName
}
$outbox = [IO.Directory]::CreateDirectory((Join-Path $root 'outbox')).FullName
$done = [IO.Directory]::CreateDirectory((Join-Path $root 'done')).FullName
$review = [IO.Directory]::CreateDirectory((Join-Path $root 'needs-jeffry')).FullName

# Hold the log open for writing across the scan to serialize cooperating routers.
$logStream = [IO.File]::Open((Join-Path $root 'relay.log'), 'Append', 'Write', 'Read')
try {
    $log = [IO.StreamWriter]::new($logStream, $utf8)
    $log.AutoFlush = $true
    try {
        foreach ($file in Get-ChildItem -LiteralPath $root -Filter '*.json' -File -Force) {
            if ($file.Extension -ine '.json') { continue }
            $reason = $null
            # Read errors are operational failures. Leave the staged file for a retry.
            try {
                $job = Read-RelayJob $file.FullName
                Assert-Job $job $file.Name
            } catch [System.Management.Automation.RuntimeException] {
                # Only report our fixed validation messages, never parser details or job text.
                if (-not $_.Exception.WasThrownFromThrowStatement) { throw }
                $reason = $_.Exception.Message
            }
            if (-not $reason) {
                foreach ($folder in @($inboxes.Values) + @($outbox, $done, $review)) {
                    if ((Test-Path -LiteralPath (Join-Path $folder $file.Name)) -or
                        (Test-Path -LiteralPath (Join-Path $folder $job.job_id))) {
                        $reason = 'job_id is already present in the relay queue.'
                        break
                    }
                }
            }
            $logId = '[invalid filename]'
            if ($file.BaseName -cmatch $jobIdPattern -and $file.BaseName -notmatch $secretValue) {
                $logId = $file.BaseName
            }
            if ($reason) {
                $stem = $file.BaseName
                if ($stem.Length -gt 220) { $stem = [guid]::NewGuid().ToString('N') }
                $suffix = 0
                do {
                    $name = $stem
                    if ($suffix) { $name = "$stem.$suffix" }
                    $destination = Join-Path $review "$name.json"
                    $reasonPath = Join-Path $review "$name.reason.txt"
                    $suffix++
                } while ((Test-Path -LiteralPath $destination) -or (Test-Path -LiteralPath $reasonPath))
                [IO.File]::WriteAllText($reasonPath, $reason + [Environment]::NewLine, $utf8)
                try {
                    [IO.File]::Move($file.FullName, $destination)
                } catch {
                    [IO.File]::Delete($reasonPath)
                    throw
                }
                $action = "quarantined $logId - $reason"
            } else {
                [IO.File]::Move($file.FullName, (Join-Path $inboxes[$job.for] $file.Name))
                $action = "routed $logId to inbox/$($job.for)"
            }
            $log.WriteLine(('{0:o} {1}' -f [DateTime]::UtcNow, $action))
        }
    } finally {
        $log.Dispose()
    }
} finally {
    $logStream.Dispose()
}
