#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$RelayRoot = 'C:\Users\jeyma\MycoQuest-Overnight\schedules\Relay',
    [int]$DailyRunCap = 3,
    [string]$FakeAgentPath,
    [switch]$TestPlanTermsVerified
)
$ErrorActionPreference = 'Stop'
$agents = @('claudius','codex','gemini') # Qwen is manual in R2.
$autoTypes = @('review','research','sort')
$utf8 = [Text.UTF8Encoding]::new($false)
$root = [IO.Path]::GetFullPath($RelayRoot)
$statePath = Join-Path $root 'relay-state.json'
$usagePath = Join-Path $root 'relay-usage.jsonl'
foreach ($name in 'outbox','done','needs-jeffry') { $null = [IO.Directory]::CreateDirectory((Join-Path $root $name)) }
foreach ($agent in $agents) { $null = [IO.Directory]::CreateDirectory((Join-Path $root "inbox/$agent")) }

function Reject-Job($file, [string]$reason) {
    $dest = Join-Path (Join-Path $root 'needs-jeffry') $file.Name
    if (Test-Path -LiteralPath $dest) { return }
    [IO.File]::WriteAllText((Join-Path (Join-Path $root 'needs-jeffry') ($file.BaseName + '.reason.txt')), $reason + "`n", $utf8)
    [IO.File]::Move($file.FullName, $dest)
}
function Add-Usage($job, [string]$outcome, $tokens, [int]$runs, [double]$seconds) {
    $record = [ordered]@{job_id=$job.job_id;agent=$job.for;model=$job.usage.model;project=$job.project;task_type=$job.task_type;tokens_used=$tokens;run_count=$runs;wall_clock_seconds=$seconds;cap_tokens=$job.usage.cap_tokens;cap_runs=$job.usage.cap_runs;cap_minutes=$job.usage.cap_minutes;outcome=$outcome;recorded_utc=[DateTime]::UtcNow.ToString('o')}
    [IO.File]::AppendAllText($usagePath, (ConvertTo-Json -InputObject $record -Compress) + "`n", $utf8)
    $job.usage.tokens_used = $tokens
    $job.usage.run_count = $runs
    $job.usage.wall_clock_seconds = [math]::Ceiling($seconds)
}
function Get-ReportedTokens([string]$text) {
    $reported=$null
    foreach($line in ($text -split "`r?`n")) {
        if([string]::IsNullOrWhiteSpace($line)){continue}
        try {
            $event=ConvertFrom-Json -InputObject $line
            foreach($property in 'total_tokens','totalTokenCount','tokens_used') { if($event.PSObject.Properties[$property] -and $event.$property -is [ValueType]){$reported=[int64]$event.$property} }
            if($event.PSObject.Properties['usage']) {
                $usage=$event.usage
                if($usage.PSObject.Properties['total_tokens']){$reported=[int64]$usage.total_tokens}
                elseif($usage.PSObject.Properties['input_tokens'] -and $usage.PSObject.Properties['output_tokens']){$reported=[int64]$usage.input_tokens+[int64]$usage.output_tokens}
            }
            if($event.PSObject.Properties['usageMetadata'] -and $event.usageMetadata.totalTokenCount){$reported=[int64]$event.usageMetadata.totalTokenCount}
        } catch {}
    }
    return $reported
}
function Launch-Agent($job, [string]$stdout, [string]$stderr) {
    # The only process launch point. Production arguments are fixed per provider; test mode requires an explicit fake executable.
    if ($FakeAgentPath) {
        if ([IO.Path]::GetFileName($FakeAgentPath) -notin @('powershell.exe','pwsh.exe')) { throw 'Fake mode accepts only PowerShell to run the test fixture.' }
        return @{file=$FakeAgentPath; arguments=@('-NoProfile','-File',(Join-Path $PSScriptRoot 'Test-FakeRelayAgent.ps1'),$job.usage.cap_tokens,$job.usage.cap_minutes,$job.brief,$root,$job.job_id)}
    }
    switch ($job.for) {
        'claudius' { return @{file='claude';arguments=@('-p',$job.brief,'--permission-mode','plan','--max-budget-usd',[string]$job.usage.cap_budget_usd,'--max-turns',[string]$job.usage.cap_turns,'--output-format','json')} }
        'codex' { return @{file='codex';arguments=@('exec','-s','read-only','--json','-o',(Join-Path (Split-Path $stdout) 'codex-final.md'),$job.brief)} }
        'gemini' { return @{file='gemini';arguments=@('-p',$job.brief,'--approval-mode','plan','--output-format','json')} }
        default { throw 'Agent is not enabled for automatic runs.' }
    }
}
function Run-Job($job, [string]$dir) {
    $stdout = Join-Path $dir 'stdout.tmp'; $stderr = Join-Path $dir 'stderr.tmp'
    $spec = Launch-Agent $job $stdout $stderr
    $quoted = @($spec.arguments | ForEach-Object { '"' + ([string]$_).Replace('"','\"') + '"' })
    $timer=[Diagnostics.Stopwatch]::StartNew()
    $proc=Start-Process -FilePath $spec.file -ArgumentList $quoted -PassThru -NoNewWindow -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    $timed=$false
    while (-not $proc.HasExited) {
        Start-Sleep -Milliseconds 100
        $live = if(Test-Path $stdout){Get-Content -LiteralPath $stdout -Raw -ErrorAction SilentlyContinue}else{''}
        if($null -eq $live){$live=''}
        $tokens = Get-ReportedTokens $live
        if($null -eq $tokens){$tokens=0L}
        if ($tokens -ge $job.usage.cap_tokens -or $timer.Elapsed.TotalSeconds -ge ($job.usage.cap_minutes * 60)) { $timed=$true; try {$proc.Kill()} catch {}; break }
    }
    if ($timed) { try {$proc.WaitForExit()} catch {} } else { $proc.WaitForExit() }
    $timer.Stop(); $out=if(Test-Path $stdout){Get-Content -LiteralPath $stdout -Raw}else{''}; $err=if(Test-Path $stderr){Get-Content -LiteralPath $stderr -Raw}else{''}
    [IO.File]::WriteAllText((Join-Path $dir 'partial.md'), $out + $err, $utf8)
    $tokens=Get-ReportedTokens $out
    $proc.Refresh()
    return @{stopped=$timed;exit=[int]$proc.ExitCode;tokens=$tokens;seconds=$timer.Elapsed.TotalSeconds;output=$out}
}

$date=[DateTime]::UtcNow.ToString('yyyy-MM-dd')
$state=@{date=$date;counts=@{claudius=0;codex=0;gemini=0}}
if (Test-Path -LiteralPath $statePath) { try {$state=Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json} catch {$state=@{date=$date;counts=@{claudius=0;codex=0;gemini=0}}} }
if ($state.date -ne $date) {$state=@{date=$date;counts=@{claudius=0;codex=0;gemini=0}}}
foreach($agent in $agents){if(-not $state.counts.PSObject.Properties[$agent]){if($state.counts -is [Collections.IDictionary]){$state.counts[$agent]=0}else{$state.counts|Add-Member -NotePropertyName $agent -NotePropertyValue 0}}}
foreach($agent in $agents){
    foreach($file in Get-ChildItem -LiteralPath (Join-Path $root "inbox/$agent") -Filter '*.json' -File){
        $job=$null
        try {
            $job=Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json
            if($job.job_id -notmatch '\A[A-Za-z0-9_-]{8,64}\z' -or $job.job_id -ne $file.BaseName -or $job.for -ne $agent -or $job.task_type -notin @('build','review','research','sort','docs')){throw 'Job validation failed.'}
            if($job.sender -notin @('claudius','codex','gemini','qwen','director') -or $job.task_id -isnot [string] -or $job.project -isnot [string] -or $job.project -notmatch '\A[A-Za-z0-9_-]{1,80}\z' -or $job.brief -isnot [string] -or $job.files_to_read -isnot [array] -or $job.return -isnot [array] -or 'handoff' -cnotin $job.return -or $job.gate.required -isnot [bool] -or $job.gate.reason -isnot [string]){throw 'Job fields are invalid.'}
            if($job.hop -isnot [int] -and $job.hop -isnot [long]){throw 'Job hop is invalid.'}
            if($job.hop_limit -isnot [int] -and $job.hop_limit -isnot [long]){throw 'Job hop_limit is invalid.'}
            if($job.usage.agent -ne $agent -or $job.usage.model -isnot [string] -or $job.usage.cap_tokens -isnot [int] -and $job.usage.cap_tokens -isnot [long] -or $job.usage.cap_runs -isnot [int] -and $job.usage.cap_runs -isnot [long] -or $job.usage.cap_minutes -le 0 -or $job.usage.run_count -lt 0 -or $job.usage.tokens_used -lt 0 -or $job.usage.wall_clock_seconds -lt 0){throw 'Job usage caps are invalid.'}
            if($job.created_utc -isnot [string] -or $job.created_utc -notmatch '^[0-9]{4}-[0-9]{2}-[0-9]{2}T.*(?:Z|\+00:00)$'){throw 'Job timestamp is invalid.'}
            if($agent -eq 'claudius' -and ($null -eq $job.usage.cap_budget_usd -or $null -eq $job.usage.cap_turns -or $job.usage.cap_budget_usd -le 0 -or $job.usage.cap_turns -lt 1)){throw 'Claude jobs require cap_budget_usd and cap_turns.'}
            if($job.hop -ge $job.hop_limit){Reject-Job $file 'hop is at or above hop_limit.'; continue}
        } catch { Reject-Job $file 'Job is invalid or its required fields are missing.'; continue }
        if($job.task_type -notin $autoTypes){Reject-Job $file 'Auto-wake is limited to review, research and sort jobs.'; continue}
        if(-not $FakeAgentPath -and -not $TestPlanTermsVerified){Reject-Job $file 'Plan terms are unverified; agent remains manual.'; continue}
        if($state.counts[$agent] -ge $DailyRunCap){Reject-Job $file 'Agent daily run cap is used up.'; continue}
        if($job.usage.run_count -ge $job.usage.cap_runs){Reject-Job $file 'Job cap_runs is used up.'; continue}
        if($job.usage.tokens_used -ge $job.usage.cap_tokens -or $job.usage.wall_clock_seconds -ge ($job.usage.cap_minutes * 60)){Reject-Job $file 'Job token or time cap is used up.'; continue}
        $lock=Join-Path $root ("locks/$($job.project).lock"); $null=[IO.Directory]::CreateDirectory((Split-Path $lock))
        try {$lockStream=[IO.File]::Open($lock,'CreateNew','Write','None')} catch {Reject-Job $file 'Repository lock is held.';continue}
        try {
            $runDir=Join-Path (Join-Path $root 'outbox') $job.job_id; $null=[IO.Directory]::CreateDirectory($runDir)
            $result=Run-Job $job $runDir; $state.counts[$agent]++
            $outcome=if($result.stopped -or ($agent -eq 'gemini' -and $result.exit -eq 53)){'stopped_by_cap'}elseif($result.exit -eq 0){'finished'}else{'failed'}
            Add-Usage $job $outcome $result.tokens ($job.usage.run_count + 1) $result.seconds
            $jobJson=ConvertTo-Json -InputObject $job -Depth 12
            $jobPath=Join-Path $runDir ($job.job_id+'.json'); [IO.File]::WriteAllText($jobPath,$jobJson,$utf8)
            [IO.File]::WriteAllText($file.FullName,$jobJson,$utf8)
            if($outcome -eq 'finished') { if($result.output){[IO.File]::WriteAllText((Join-Path $runDir 'result.md'),$result.output,$utf8)}; Move-Item -LiteralPath $file.FullName -Destination (Join-Path (Join-Path $root 'done') $file.Name) }
            else {Reject-Job $file "Run outcome: $outcome."}
        } finally {$lockStream.Dispose(); Remove-Item -LiteralPath $lock -Force -ErrorAction SilentlyContinue}
    }
}
[IO.File]::WriteAllText($statePath,(ConvertTo-Json -InputObject $state -Depth 5),$utf8)
