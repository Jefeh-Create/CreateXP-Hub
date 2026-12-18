param([int]$CapTokens,[double]$CapMinutes,[string]$Brief,[string]$RelayRoot,[string]$JobId)
$countPath=Join-Path $RelayRoot ('fake-runs-'+$JobId+'.txt')
$n=0; if(Test-Path $countPath){$n=[int](Get-Content $countPath -Raw)}
[IO.File]::WriteAllText($countPath,[string]($n+1))
$tokens=if($Brief -match 'token-overrun'){12}else{2}
Write-Output ('{"total_tokens":'+$tokens+'}')
if($Brief -match 'time-overrun'){Start-Sleep -Seconds 3}else{Start-Sleep -Milliseconds 250}
Write-Output 'synthetic fixed result'
