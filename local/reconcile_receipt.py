"""Record an operator's investigation of an uncertain external action while Studio is stopped.

This never launches an action or reuses its key. Inspect the external system first.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


def reconcile(database, key, conclusion, evidence):
    if conclusion not in ("effect-confirmed", "no-effect-confirmed"):
        raise ValueError("An investigated conclusion is required")
    if len(evidence.strip()) < 20:
        raise ValueError("Record specific evidence (at least 20 characters)")
    path = Path(database).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=1)) as db:
        db.execute("BEGIN EXCLUSIVE")
        row = db.execute("SELECT response FROM request_receipts WHERE key=?", (key,)).fetchone()
        if not row or json.loads(row[0]).get("_external_effect") != "pending":
            raise ValueError("Receipt is absent or is not pending")
        db.execute("""CREATE TABLE IF NOT EXISTS receipt_reconciliations (
            receipt_key TEXT PRIMARY KEY, conclusion TEXT NOT NULL,
            evidence TEXT NOT NULL, recorded TEXT NOT NULL)""")
        db.execute("INSERT INTO receipt_reconciliations VALUES (?,?,?,?)",
                   (key, conclusion, evidence.strip(), datetime.now(timezone.utc).isoformat()))
        body = {"error": "This request was investigated and closed. Review the reconciliation record before any new action.",
                "reconciliation": conclusion}
        response = {"_external_effect": "finished", "status": 409, "body": body}
        db.execute("UPDATE request_receipts SET response=? WHERE key=?", (json.dumps(response), key))
        db.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    parser.add_argument("key")
    parser.add_argument("conclusion", choices=("effect-confirmed", "no-effect-confirmed"))
    parser.add_argument("--evidence", required=True)
    args = parser.parse_args()
    reconcile(args.database, args.key, args.conclusion, args.evidence)
    print("Receipt closed; no external action was started.")
