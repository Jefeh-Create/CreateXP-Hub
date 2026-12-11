"""Exercise the Hub's browser retry state with a small Node DOM harness."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node.js is required for browser retry checks")
class SaveRetryUI(unittest.TestCase):
    def test_retry_key_draft_confirm_and_refresh(self):
        script = Path(__file__).with_name("save_retry_ui.mjs")
        result = subprocess.run(["node", str(script)], capture_output=True, text=True,
                                encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("save retry UI checks passed", result.stdout)
