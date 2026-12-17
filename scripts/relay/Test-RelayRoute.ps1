#requires -Version 5.1
$ErrorActionPreference = 'Stop'
$router = Join-Path $PSScriptRoot 'Invoke-RelayRoute.ps1'
$root = Join-Path $PSScriptRoot ('.test-relay-' + [guid]::NewGuid().ToString('N'))
$utf8 = [Text.UTF8Encoding]::new($false)
$null = [IO.Directory]::CreateDirectory($root)

function Assert($Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}

function New-Job([string]$Id, [string]$Agent = 'codex') {
    return [ordered]@{
        job_id = $Id
        for = $Agent
        sender = 'director'
        task_id = '118'
        project = 'mycohub'
        task_type = 'review'
        brief = "Review the relay format $([char]0x2014) use the handoff."
        files_to_read = @('docs/handoffs/handoff.md')
        return = @('handoff')
        gate = @{ required = $false; reason = '' }
        hop = 0
        hop_limit = 4
        usage = @{
            agent = $Agent; model = 'unassigned'; cap_tokens = 0; cap_runs = 0; cap_minutes = 0
            tokens_used = 0; run_count = 0; wall_clock_seconds = 0
        }
        created_utc = '2026-12-17T15:30:00Z'
    }
}

function Write-Job($Job) {
    [IO.File]::WriteAllText((Join-Path $root "$($Job.job_id).json"),
        (ConvertTo-Json -InputObject $Job -Depth 8), $utf8)
}

try {
    Write-Job (New-Job 'valid-001')
    $default = New-Job 'default-001' 'gemini'
    $default.Remove('hop_limit')
    $default.hop = 4
    $default.next_for = 'qwen'
    $default.files_to_read = @()
    $default.usage.tokens_used = 5
    Write-Job $default
    $missing = New-Job 'missing-001'
    $missing.Remove('project')
    Write-Job $missing
    $name = New-Job 'name-0001'
    $name.gate['api_key'] = 'placeholder'
    Write-Job $name
    $value = New-Job 'value-001'
    $value.brief = 'password' + '=placeholder'
    Write-Job $value
    $over = New-Job 'overhop-001'
    $over.hop = 5
    Write-Job $over
    $badDefault = New-Job 'badlimit-001'
    $badDefault.Remove('hop_limit')
    $badDefault.hop = 5
    Write-Job $badDefault
    $dupField = New-Job 'dupfield-001'
    $raw = ConvertTo-Json -InputObject $dupField -Depth 8 -Compress
    [IO.File]::WriteAllText((Join-Path $root 'dupfield-001.json'), ('{"hop":1,' + $raw.Substring(1)), $utf8)
    $path = New-Job 'badpath-001'
    $path.files_to_read = @('docs/../outside.md')
    Write-Job $path
    $counter = New-Job 'counter-001'
    $counter.usage.run_count = 1
    Write-Job $counter
    $timestamp = New-Job 'badtime-001'
    $timestamp.created_utc = '2026-12-17T15:30:00-06:00'
    Write-Job $timestamp
    $null = [IO.Directory]::CreateDirectory((Join-Path $root 'done'))
    $replayed = New-Job 'replay-001'
    Write-Job $replayed
    [IO.File]::Copy((Join-Path $root 'replay-001.json'), (Join-Path $root 'done/replay-001.json'))

    & $router -RelayRoot $root
    foreach ($folder in 'inbox/claudius', 'inbox/codex', 'inbox/gemini', 'inbox/qwen', 'outbox', 'done', 'needs-jeffry') {
        Assert (Test-Path -LiteralPath (Join-Path $root $folder) -PathType Container) "Missing folder $folder"
    }
    Assert (Test-Path -LiteralPath (Join-Path $root 'inbox/codex/valid-001.json')) 'Valid job was not routed.'
    Assert (Test-Path -LiteralPath (Join-Path $root 'inbox/gemini/default-001.json')) 'Default limit or next_for was misapplied.'
    $reasons = @{
        'missing-001' = 'missing required field project'
        'name-0001' = 'secret-like property'
        'value-001' = 'secret-like value'
        'overhop-001' = 'hop exceeds hop_limit'
        'badlimit-001' = 'hop exceeds hop_limit'
        'dupfield-001' = 'duplicate property'
        'badpath-001' = 'repository-relative'
        'counter-001' = 'must start at zero'
        'badtime-001' = 'ISO 8601 UTC'
        'replay-001' = 'already present'
    }
    foreach ($id in $reasons.Keys) {
        Assert (Test-Path -LiteralPath (Join-Path $root "needs-jeffry/$id.json")) "Missing quarantined job $id"
        $reason = Get-Content -LiteralPath (Join-Path $root "needs-jeffry/$id.reason.txt") -Raw
        Assert ($reason.Contains($reasons[$id]) -and -not $reason.Contains('placeholder')) "Unexpected reason for $id"
    }
    Assert (@(Get-ChildItem -LiteralPath $root -Filter '*.json' -File).Count -eq 0) 'A staged job was left behind.'
    $logPath = Join-Path $root 'relay.log'
    $firstLog = Get-Content -LiteralPath $logPath
    Assert ($firstLog.Count -eq 12 -and -not ($firstLog -match 'placeholder')) 'Expected one safe log line per action.'
    & $router -RelayRoot $root
    Assert ((Get-Content -LiteralPath $logPath -Raw) -ceq (($firstLog -join [Environment]::NewLine) +
        [Environment]::NewLine)) 'Second run added an action.'
    Assert (@(Get-ChildItem -LiteralPath (Join-Path $root 'inbox') -Recurse -File).Count -eq 2) 'Unexpected inbox file count.'
    Assert (@(Get-ChildItem -LiteralPath (Join-Path $root 'needs-jeffry') -File).Count -eq 20) 'Unexpected quarantine file count.'
    Write-Output 'PASS: queue layout, 12 routing decisions and rerun idempotence.'
} finally {
    $parent = [IO.Path]::GetFullPath($PSScriptRoot)
    $resolved = (Resolve-Path -LiteralPath $root).ProviderPath
    if ([IO.Path]::GetDirectoryName($resolved) -eq $parent -and
        [IO.Path]::GetFileName($resolved) -match '\A\.test-relay-[a-f0-9]{32}\z') {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
