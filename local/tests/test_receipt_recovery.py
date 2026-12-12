from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from reconcile_receipt import reconcile
from maintenance_lock import DatabaseBusy, DatabaseLease


class ReceiptRecoveryTest(unittest.TestCase):
    def test_lease_blocks_reconciliation_and_sqlite_writer_is_respected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.db"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE request_receipts (key TEXT PRIMARY KEY, response TEXT)")
                db.execute("INSERT INTO request_receipts VALUES (?,?)", ("key", json.dumps({"_external_effect": "pending"})))
            with DatabaseLease(path):
                with self.assertRaises(DatabaseBusy):
                    reconcile(path, "key", "no-effect-confirmed", "Checked runner logs and process state.", directory)
            with closing(sqlite3.connect(path)) as writer:
                writer.execute("BEGIN IMMEDIATE")
                with self.assertRaises(sqlite3.OperationalError):
                    reconcile(path, "key", "no-effect-confirmed", "Checked runner logs and process state.", directory)
                writer.rollback()
            reconcile(path, "key", "no-effect-confirmed", "Checked runner logs and process state.", directory)

    def test_reconcile_only_pending_receipt_once_and_preserve_evidence(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.db"
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("CREATE TABLE request_receipts (key TEXT PRIMARY KEY, response TEXT)")
                db.execute("INSERT INTO request_receipts VALUES (?,?)", ("key", json.dumps({"_external_effect": "pending"})))
            with self.assertRaises(ValueError):
                reconcile(path, "key", "no-effect-confirmed", "short", directory)
            reconcile(path, "key", "no-effect-confirmed", "Checked the runner log and process list.", directory)
            with closing(sqlite3.connect(path)) as db:
                response = json.loads(db.execute("SELECT response FROM request_receipts").fetchone()[0])
                self.assertEqual((response["_external_effect"], response["status"]), ("finished", 409))
                self.assertEqual(db.execute("SELECT conclusion FROM receipt_reconciliations").fetchone()[0], "no-effect-confirmed")
                self.assertIn("sha256:", db.execute("SELECT evidence FROM receipt_reconciliations").fetchone()[0])
            self.assertEqual(len(list(Path(directory).glob("receipt-reconciliation-*.json"))), 1)
            with self.assertRaises(ValueError):
                reconcile(path, "key", "no-effect-confirmed", "Checked the runner log and process list.", directory)
