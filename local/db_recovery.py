"""Create a verified, non-overwriting SQLite snapshot for an offline recovery rehearsal.

Never replaces a database. Stop all writers before using the resulting copy for rollback.
"""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3


def snapshot(source, destination, expected_version=5):
    source = Path(source).resolve(strict=True)
    destination = Path(destination).resolve()
    if source == destination:
        raise ValueError("Source and destination must differ")
    # Exclusive creation ensures an existing backup or database cannot be overwritten.
    with destination.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
            version = src.execute("PRAGMA user_version").fetchone()[0]
            if version != expected_version:
                raise ValueError(f"Expected database version {expected_version}, found {version}")
            if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Source database failed integrity_check")
            with closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
                if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Snapshot failed integrity_check")
                if dst.execute("PRAGMA user_version").fetchone()[0] != version:
                    raise ValueError("Snapshot version mismatch")
    except Exception:
        # Preserve any incomplete output for investigation; it must not be used.
        raise
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("destination", help="new path; existing files are never overwritten")
    parser.add_argument("--expected-version", type=int, default=5)
    args = parser.parse_args()
    print(f"Verified snapshot: {snapshot(args.source, args.destination, args.expected_version)}")
