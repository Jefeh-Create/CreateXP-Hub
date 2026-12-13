"""Read-only inventory of record differences for a director's rollback selection."""
from contextlib import closing
from pathlib import Path
import sqlite3


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


def read_table(db, table):
    columns = db.execute(f"PRAGMA table_info({quoted(table)})").fetchall()
    if not columns:
        return {}, []
    keys = [c["name"] for c in sorted(columns, key=lambda c: c["pk"]) if c["pk"]]
    selection = "*" if keys else "rowid AS _rowid_, *"
    keys = keys or ["_rowid_"]
    rows = {}
    for row in db.execute(f"SELECT {selection} FROM {quoted(table)}"):
        rows[tuple(row[k] for k in keys)] = dict(row)
    return rows, keys


def affected_records(restored, safety):
    def connect(path):
        db = sqlite3.connect(Path(path).as_uri()+"?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        return db
    changes = []
    with closing(connect(restored)) as before, closing(connect(safety)) as after:
        def tables(db):
            return {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        for table in sorted(tables(before) | tables(after)):
            first, old_keys = read_table(before, table)
            last, new_keys = read_table(after, table)
            for key in sorted(first.keys() | last.keys(), key=repr):
                old, new = first.get(key), last.get(key)
                if old == new:
                    continue
                record = new or old
                changes.append({"table": table, "identifier": dict(zip(new_keys or old_keys,key)),
                                "changeSinceBackup": "added" if old is None else "removed" if new is None else "modified",
                                "title": record.get("title"), "recorded": record.get("recorded_at") or record.get("recorded"),
                                "changedFields": sorted(k for k in (old or {}).keys() | (new or {}).keys()
                                                        if old is None or new is None or old.get(k) != new.get(k))})
    return changes
