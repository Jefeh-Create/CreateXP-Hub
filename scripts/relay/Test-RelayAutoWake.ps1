#requires -Version 5.1
$ErrorActionPreference='Stop'
$watcher=Join-Path $PSScriptRoot 'Invoke-RelayAutoWake.ps1'
$root=Join-Path $PSScriptRoot ('.test-autowake-'+[guid]::NewGuid().ToString('N'))
$utf8=[Text.UTF8Encoding]::new($false)
function Assert($ok,[string]$message){if(-not $ok){throw $message}}
function New-Job([string]$id,[string]$type='review',[string]$brief='ordinary fake review',[int]$tokens=100,[double]$minutes=1,[int]$runs=1,[int]$used=0){
    return [ordered]@{job_id=$id;for='codex';sender='director';task_id='119';project='mycohub';task_type=$type;brief=$brief;files_to_read=@();return=@('handoff');gate=@{required=$false;reason=''};hop=0;hop_limit=4;usage=@{agent='codex';model='fake';cap_tokens=$tokens;cap_runs=$runs;cap_minutes=$minutes;tokens_used=0;run_count=$used;wall_clock_seconds=0};created_utc='2026-12-18T00:00:00Z'}
}
function Stage($job){$box=Join-Path $root 'inbox/codex';$null=[IO.Directory]::CreateDirectory($box);[IO.File]::WriteAllText((Join-Path $box ($job.job_id+'.json')),(ConvertTo-Json -InputObject $job -Depth 8),$utf8)}
function RunWatcher([int]$daily=3){& $watcher -RelayRoot $root -DailyRunCap $daily -FakeAgentPath (Join-Path $PSHOME 'powershell.exe')}
try{
    foreach($id in 'review001','build0001','docs00001','runsused1','timecap01','tokencap1','dailycap1') { }
    Stage (New-Job 'review001')
    Stage (New-Job 'build0001' 'build')
    Stage (New-Job 'docs00001' 'docs')
    Stage (New-Job 'runsused1' 'review' 'ordinary' 100 1 1 1)
    Stage (New-Job 'timecap01' 'review' 'time-overrun' 100 0.02)
    Stage (New-Job 'tokencap1' 'review' 'token-overrun' 5 1)
    RunWatcher 10
    Assert (Test-Path (Join-Path $root 'done/review001.json')) ("Review fake run did not finish into done: " + ((Get-ChildItem $root -Recurse -File | ForEach-Object { $_.FullName + ': ' + (Get-Content $_.FullName -Raw -ErrorAction SilentlyContinue) }) -join "`n"))
    foreach($id in 'build0001','docs00001','runsused1','timecap01','tokencap1') {Assert (Test-Path (Join-Path $root "needs-jeffry/$id.json")) "Expected refusal/stop for $id."}
    Assert ((Get-Content (Join-Path $root 'needs-jeffry/runsused1.reason.txt') -Raw).Contains('cap_runs')) 'cap_runs reason missing.'
    Assert (Test-Path (Join-Path $root 'outbox/timecap01/partial.md')) 'Time stop output missing.'
    Assert (Test-Path (Join-Path $root 'outbox/tokencap1/partial.md')) 'Token stop output missing.'
    Assert ((Get-Content (Join-Path $root 'fake-runs-review001.txt') -Raw) -eq '1') 'Finished job did not run exactly once.'
    $savedJob=Get-Content (Join-Path $root 'done/review001.json') -Raw | ConvertFrom-Json
    Assert ($savedJob.usage.run_count -eq 1 -and $savedJob.usage.tokens_used -eq 2) 'Usage counters were not written back to the job.'
    $stoppedJob=Get-Content (Join-Path $root 'needs-jeffry/tokencap1.json') -Raw | ConvertFrom-Json
    Assert ($stoppedJob.usage.run_count -eq 1 -and $stoppedJob.usage.tokens_used -eq 12) 'Stopped run counters were not written to needs-jeffry job.'
    $lines=@(Get-Content (Join-Path $root 'relay-usage.jsonl'))
    Assert ($lines.Count -eq 3) 'Expected usage record for exactly three started runs.'
    foreach($line in $lines){$record=$line|ConvertFrom-Json;Assert ($record.job_id -and $record.outcome -in @('finished','stopped_by_cap','failed')) 'Usage JSON line invalid.'}
    RunWatcher 10
    Assert ((Get-Content (Join-Path $root 'fake-runs-review001.txt') -Raw) -eq '1') 'Rerun duplicated completed job.'
    $source=Get-Content $watcher -Raw
    $launchStart=$source.IndexOf('function Launch-Agent');$launchEnd=$source.IndexOf('function Run-Job')
    foreach($match in [regex]::Matches($source,"(?m).*file='(?:claude|codex|gemini)'.*")){ $line=$source.Substring(0,$match.Index).Split("`n").Count; Assert ($match.Index -ge $launchStart -and $match.Index -lt $launchEnd) 'Real agent CLI invocation escaped Launch-Agent.' }
    Assert ((Get-Content (Join-Path $PSScriptRoot 'Test-FakeRelayAgent.ps1') -Raw).Contains('synthetic fixed result')) 'Test fake fixture missing.'
    Assert ((Get-Content (Join-Path $root 'relay-usage.jsonl')).Count -eq 3) 'Rerun added usage records.'
    $dailyRoot=$root; $root=Join-Path $PSScriptRoot ('.test-autowake-'+[guid]::NewGuid().ToString('N'))
    Stage (New-Job 'dailyone1'); Stage (New-Job 'dailytwo1')
    RunWatcher 1
    Assert (@(Get-ChildItem (Join-Path $root 'done') -File).Count -eq 1) 'Daily cap did not limit the agent to one run.'
    Assert (@(Get-ChildItem (Join-Path $root 'needs-jeffry') -Filter 'dailytwo1.json').Count -eq 1) 'Daily cap did not route the excess job for review.'
    RunWatcher 1
    Assert ((Get-Content (Join-Path $root 'relay-usage.jsonl')).Count -eq 1) 'Daily cap rerun launched another job.'
    Write-Output 'PASS: review wake, build/docs refusal, used cap_runs, time/token watchdog stops, daily cap, JSONL, idempotence, fake-only test path.'
}finally{
    if(Test-Path $root){$parent=[IO.Path]::GetFullPath($PSScriptRoot);$resolved=(Resolve-Path $root).ProviderPath;if([IO.Path]::GetDirectoryName($resolved)-eq $parent -and [IO.Path]::GetFileName($resolved)-match '^\.test-autowake-[a-f0-9]{32}$'){Remove-Item -LiteralPath $resolved -Recurse -Force}}
    if($dailyRoot -and (Test-Path $dailyRoot)){$parent=[IO.Path]::GetFullPath($PSScriptRoot);$resolved=(Resolve-Path $dailyRoot).ProviderPath;if([IO.Path]::GetDirectoryName($resolved)-eq $parent -and [IO.Path]::GetFileName($resolved)-match '^\.test-autowake-[a-f0-9]{32}$'){Remove-Item -LiteralPath $resolved -Recurse -Force}}
}
