"""Create a verified, non-overwriting SQLite snapshot for an offline recovery rehearsal.

Never replaces a database. Stop all writers before using the resulting copy for rollback.
"""
import argparse
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import hashlib
import json
from datetime import datetime, timezone
from maintenance_lock import DatabaseLease
from recovery_inventory import affected_records


def snapshot(source, destination, expected_version=5):
    source = Path(source).resolve(strict=True)
    destination = Path(destination).resolve()
    if source == destination:
        raise ValueError("Source and destination must differ")
    if destination.exists():
        raise FileExistsError(destination)
    # The temporary file is in the same directory so publication can use an
    # atomic, no-replace hard link. Incomplete snapshots never receive the
    # requested backup name.
    handle, temporary = tempfile.mkstemp(prefix=".studio-snapshot-", suffix=".tmp", dir=destination.parent)
    os.close(handle)
    temporary = Path(temporary)
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
            version = src.execute("PRAGMA user_version").fetchone()[0]
            if version != expected_version:
                raise ValueError(f"Expected database version {expected_version}, found {version}")
            if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Source database failed integrity_check")
            with closing(sqlite3.connect(temporary)) as dst:
                src.backup(dst)
                if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Snapshot failed integrity_check")
                if dst.execute("PRAGMA user_version").fetchone()[0] != version:
                    raise ValueError("Snapshot version mismatch")
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def prepare_restore(current, backup, restored, safety, evidence, *, authorize_downgrade=False,
                    acknowledge_later_writes=False):
    """Prepare an isolated restore; never replace or modify the current database."""
    current = Path(current).resolve(strict=True)
    backup = Path(backup).resolve(strict=True)
    restored, safety, evidence = (Path(p).resolve() for p in (restored, safety, evidence))
    paths = (current, backup, restored, safety, evidence)
    if len(set(paths)) != len(paths):
        raise ValueError("All input and output paths must be distinct")
    if any(p.exists() for p in (restored, safety, evidence)):
        raise FileExistsError("Restore, safety and evidence paths must all be new")
    with DatabaseLease(current):
        def version(path):
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                result = db.execute("PRAGMA user_version").fetchone()[0]
                if result not in (5, 6) or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Database must be an intact version 5 or 6")
                return result
        current_version, backup_version = version(current), version(backup)
        if backup_version < current_version and not (authorize_downgrade and acknowledge_later_writes):
            raise ValueError("Downgrade requires explicit authorization and acknowledgment of later-write loss")
        snapshot(current, safety, current_version)
        snapshot(backup, restored, backup_version)
        def digest(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()
        record = {"kind": "staged-restore", "recorded": datetime.now(timezone.utc).isoformat(),
                  "current": str(current), "currentVersion": current_version,
                  "backup": str(backup), "backupVersion": backup_version,
                  "safety": str(safety), "safetySha256": digest(safety),
                  "restored": str(restored), "restoredSha256": digest(restored),
                  "downgradeAuthorized": authorize_downgrade,
                  "laterWritesAcknowledged": acknowledge_later_writes,
                  "currentReplaced": False, "affectedRecords": affected_records(restored, safety)}
        with evidence.open("x", encoding="utf-8") as output:
            json.dump(record, output, indent=2)
            output.flush()
            os.fsync(output.fileno())
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("destination", help="new path; existing files are never overwritten")
    parser.add_argument("--expected-version", type=int, default=5)
    args = parser.parse_args()
    print(f"Verified snapshot: {snapshot(args.source, args.destination, args.expected_version)}")
