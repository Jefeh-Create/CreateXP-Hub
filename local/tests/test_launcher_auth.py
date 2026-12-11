"""Exercise the launcher's health probe without starting or contacting a service."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest


class LauncherHealthProbe(unittest.TestCase):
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
