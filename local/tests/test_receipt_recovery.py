from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from reconcile_receipt import reconcile


class ReceiptRecoveryTest(unittest.TestCase):
    def test_reconcile_only_pending_receipt_once_and_preserve_evidence(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.db"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE request_receipts (key TEXT PRIMARY KEY, response TEXT)")
                db.execute("INSERT INTO request_receipts VALUES (?,?)", ("key", json.dumps({"_external_effect": "pending"})))
            with self.assertRaises(ValueError):
                reconcile(path, "key", "no-effect-confirmed", "short")
            reconcile(path, "key", "no-effect-confirmed", "Checked the runner log and process list.")
            with closing(sqlite3.connect(path)) as db:
                response = json.loads(db.execute("SELECT response FROM request_receipts").fetchone()[0])
                self.assertEqual((response["_external_effect"], response["status"]), ("finished", 409))
                self.assertEqual(db.execute("SELECT conclusion FROM receipt_reconciliations").fetchone()[0], "no-effect-confirmed")
            with self.assertRaises(ValueError):
                reconcile(path, "key", "no-effect-confirmed", "Checked the runner log and process list.")
