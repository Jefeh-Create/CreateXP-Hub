"""Exercise the launcher's health probe without starting or contacting a service."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import unittest


class LauncherHealthProbe(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "Windows PowerShell required")
    def test_launcher_rejects_dirty_stale_and_unknown_builds(self):
        root = Path(__file__).resolve().parents[2]
        script = r'''
$ErrorActionPreference = 'Stop'
$tokens = $null; $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:CXP_TEST_LAUNCHER, [ref]$tokens, [ref]$errors)
$fn = $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Assert-CreateXPHubTarget' }, $true)[0]
Invoke-Expression $fn.Extent.Text
$root = 'C:\Fixture\Source'; $database = 'C:\Fixture\db.sqlite3'; $build = 'a' * 40; $Port = 1234
$health = @{service='Create XP Hub'; root=$root; database=$database; build=$build; buildInfo=@{commit=$build;state='clean'}}
Assert-CreateXPHubTarget $health
foreach ($state in @('dirty', 'stale', 'unknown')) {
  $health.buildInfo.state = $state; $blocked = $false
  try { Assert-CreateXPHubTarget $health } catch { $blocked = $true }
  if (-not $blocked) { throw "Unverified build accepted: $state" }
}
'''
        env = dict(os.environ, CXP_TEST_LAUNCHER=str(root / "Launch-CreateXPHub.ps1"))
        result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                env=env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "Windows PowerShell required")
    def test_remote_secret_is_sent_only_in_authorization_header(self):
        root = Path(__file__).resolve().parents[2]
        script = r'''
$tokens = $null; $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($env:CXP_TEST_LAUNCHER, [ref]$tokens, [ref]$errors)
if ($errors.Count) { throw 'Launcher syntax error' }
$fn = $ast.FindAll({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Get-CreateXPHubHealth' }, $true)[0]
Invoke-Expression $fn.Extent.Text
$healthUrl = 'http://127.0.0.1:1/api/health'
function Invoke-RestMethod { param([switch]$UseBasicParsing, $Uri, $TimeoutSec, $Headers)
  if ($Uri -ne $healthUrl -or $TimeoutSec -ne 2) { throw 'Unexpected probe' }
  $expected = 'Basic ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('director:' + $env:CXP_REMOTE_SECRET))
  if ($Headers.Authorization -cne $expected) { throw 'Missing authorization' }
  if ($Uri.Contains($env:CXP_REMOTE_SECRET)) { throw 'Secret in URL' }
}
Get-CreateXPHubHealth
'''
        env = dict(os.environ, CXP_TEST_LAUNCHER=str(root / "Launch-CreateXPHub.ps1"),
                   CXP_REMOTE_SECRET="launcher-fixture-not-a-real-credential")
        result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                env=env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "Windows PowerShell required")
    def test_protected_credential_round_trip_and_no_overwrite(self):
        root = Path(__file__).resolve().parents[2]
        script = r'''
$ErrorActionPreference = 'Stop'
Import-Module Microsoft.PowerShell.Security -ErrorAction Stop
. $env:CXP_TEST_VAULT
$secure = ConvertTo-SecureString $env:CXP_TEST_SECRET -AsPlainText -Force
try {
  Set-CxpRemoteCredential -Credential $secure -Path $env:CXP_TEST_PATH
  if ((Get-CxpRemoteCredential -Path $env:CXP_TEST_PATH) -cne $env:CXP_TEST_SECRET) { throw 'Round trip failed' }
  if ([IO.File]::ReadAllText($env:CXP_TEST_PATH).Contains($env:CXP_TEST_SECRET)) { throw 'Plaintext stored' }
  $blocked = $false
  try { Set-CxpRemoteCredential -Credential $secure -Path $env:CXP_TEST_PATH } catch { $blocked = $true }
  if (-not $blocked) { throw 'Existing credential was overwritten' }
  if ((Get-CxpRemoteCredential -Path $env:CXP_TEST_PATH) -cne $env:CXP_TEST_SECRET) { throw 'Existing credential changed' }
  $bad = $env:CXP_TEST_PATH + '.invalid'
  [IO.File]::WriteAllText($bad, 'not-a-protected-credential')
  $blocked = $false
  try { Get-CxpRemoteCredential -Path $bad | Out-Null } catch { $blocked = $true }
  if (-not $blocked) { throw 'Invalid protected credential accepted' }
} finally { $secure.Dispose() }
'''
        with TemporaryDirectory() as folder:
            env = dict(os.environ, CXP_TEST_VAULT=str(root / "local" / "RemoteCredential.ps1"),
                       CXP_TEST_SECRET="synthetic-fixture-secret-not-a-real-credential",
                       CXP_TEST_PATH=str(Path(folder) / "remote.dat"),
                       PSModulePath=str(Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "Modules"))
            result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                    env=env, text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "Windows PowerShell required")
    def test_secured_startup_uses_disposable_database(self):
        root = Path(__file__).resolve().parents[2]
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        script = r'''
$ErrorActionPreference = 'Stop'
Import-Module Microsoft.PowerShell.Security -ErrorAction Stop
. $env:CXP_TEST_VAULT
$port = [int]$env:CXP_TEST_PORT
if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { throw 'Fixture port already occupied' }
$folder = Join-Path $env:CXP_TEST_ROOT 'CreatEXP\CreateXPHub'
[IO.Directory]::CreateDirectory($folder) | Out-Null
[IO.File]::WriteAllText((Join-Path $folder 'launch.json'), '{"allowRemoteHost":"test.example.ts.net:8444"}')
$secure = ConvertTo-SecureString $env:CXP_TEST_SECRET -AsPlainText -Force
try { Set-CxpRemoteCredential -Credential $secure -Path $env:CXP_TEST_PATH } finally { $secure.Dispose() }
$pidToStop = $null
try {
  & $env:CXP_TEST_START -Port $port -CredentialPath $env:CXP_TEST_PATH -DataRoot $env:CXP_TEST_ROOT
  $conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction Stop | Select-Object -First 1
  $pidToStop = $conn.OwningProcess
  $process = Get-CimInstance Win32_Process -Filter "ProcessId=$pidToStop"
  if ($process.CommandLine -notmatch 'local\\server\.py' -or $process.CommandLine -notmatch "--port $port") {
    $pidToStop = $null; throw 'Unexpected fixture process'
  }
  $auth = 'Basic ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('director:' + $env:CXP_TEST_SECRET))
  $health = Invoke-RestMethod -UseBasicParsing -Uri "http://127.0.0.1:$port/api/health" -Headers @{Authorization=$auth} -TimeoutSec 3
  if ($health.service -ne 'Create XP Hub' -or -not $health.database.StartsWith($env:CXP_TEST_ROOT, [StringComparison]::OrdinalIgnoreCase)) { throw 'Wrong fixture target' }
  if ($process.CommandLine.Contains($env:CXP_TEST_SECRET)) { throw 'Secret appeared in process arguments' }
} finally {
  if (-not $pidToStop) {
    $found = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($found) {
      $candidate = Get-CimInstance Win32_Process -Filter "ProcessId=$($found.OwningProcess)" -ErrorAction SilentlyContinue
      if ($candidate -and $candidate.CommandLine -match 'local\\server\.py' -and $candidate.CommandLine -match "--port $port") { $pidToStop = $found.OwningProcess }
    }
  }
  if ($pidToStop) { Stop-Process -Id $pidToStop -ErrorAction SilentlyContinue }
}
'''
        with TemporaryDirectory() as folder:
            checkout = Path(folder) / "checkout"
            subprocess.run(["git", "clone", "--no-hardlinks", "--quiet", str(root), str(checkout)],
                           check=True, capture_output=True, timeout=30)
            shutil.copyfile(root / "Launch-CreateXPHub.ps1", checkout / "Launch-CreateXPHub.ps1")
            subprocess.run(["git", "-C", str(checkout), "add", "Launch-CreateXPHub.ps1"], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(checkout), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                            "commit", "--quiet", "--allow-empty", "-m", "Fixture"], check=True, capture_output=True)
            data_root = Path(folder) / "fixture-data"
            data_root.mkdir()
            env = dict(os.environ, CXP_TEST_VAULT=str(checkout / "local" / "RemoteCredential.ps1"),
                       CXP_TEST_START=str(checkout / "local" / "Start-SecuredHub.ps1"),
                       CXP_TEST_SECRET="synthetic-fixture-secret-not-a-real-credential",
                       CXP_TEST_ROOT=str(data_root), CXP_TEST_PATH=str(Path(folder) / "remote.dat"), CXP_TEST_PORT=str(port),
                       PSModulePath=str(Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "Modules"))
            result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                    env=env, text=True, capture_output=True, timeout=35)
            self.assertEqual(result.returncode, 0, result.stderr)
