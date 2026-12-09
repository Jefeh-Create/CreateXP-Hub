"""One-off import of the MycoHub service's (port 8792) MycoQuest records into Create XP Hub.

    python local/import_mycohub.py --source <MycoHub phase1.sqlite3> --target <createxp-hub.sqlite3> [--apply]

Director, 2026-12-09: "Manage in Create XP Hub, show in MycoHub". The 8792 service retires once its
records are in the Hub. Without --apply this is a dry run: it imports into an in-memory copy of the
target and prints the counts, and the target file is not changed.

- Append-only: nothing in the target is changed or deleted. The source is opened read-only.
- Correspondence ids are global in both databases, so imported ids are offset (MycoHub #1 becomes
  Hub #101). The record's source line notes "imported from MycoHub #1" as provenance.
- Idempotent: rows already imported are recognised and skipped, so running it twice adds nothing.
- Tasks, task events, directive revisions and directive events keep their content and timestamps;
  only the workspace id ('undergrowth' → 'mycoquest-undergrowth') and the offset ids change.
"""
import argparse
import sqlite3
import sys
from contextlib import closing

FROM_WS, TO_WS, OFFSET = "undergrowth", "mycoquest-undergrowth", 100
NOTE = " · imported from MycoHub #{}"


def _rows(db, sql, *args):
    db.row_factory = sqlite3.Row
    return [dict(row) for row in db.execute(sql, args)]


def import_records(source, target):
    """Copy the records; return {table: (in source, newly added, already present)}."""
    report = {}
    corr = _rows(source, "SELECT * FROM correspondence WHERE workspace=? ORDER BY id", FROM_WS)
    added = present = 0
    for row in corr:
        new_id = row["id"] + OFFSET
        existing = target.execute("SELECT workspace, title, recorded FROM correspondence WHERE id=?", (new_id,)).fetchone()
        if existing:
            if tuple(existing) != (TO_WS, row["title"], row["recorded"]):
                raise SystemExit(f"Hub correspondence #{new_id} already exists and is not MycoHub #{row['id']}; stopping.")
            present += 1
            continue
        target.execute("INSERT INTO correspondence VALUES (?,?,?,?,?,?,?,?,?)", (
            new_id, TO_WS, row["parent"] + OFFSET if row["parent"] else None, row["agent"], row["kind"],
            row["title"], row["body"], row["source"] + NOTE.format(row["id"]), row["recorded"]))
        added += 1
    report["correspondence"] = (len(corr), added, present)

    tasks = _rows(source, "SELECT * FROM tasks WHERE workspace=?", FROM_WS)
    added = present = 0
    for row in tasks:
        if target.execute("SELECT 1 FROM tasks WHERE workspace=? AND id=?", (TO_WS, row["id"])).fetchone():
            present += 1
            continue
        target.execute("INSERT INTO tasks VALUES (?,?,?,?,?)",
                       (TO_WS, row["id"], row["config"], row["state"], row["revision"]))
        added += 1
    report["tasks"] = (len(tasks), added, present)

    events = _rows(source, "SELECT * FROM events WHERE workspace=?", FROM_WS)
    added = present = 0
    for row in events:
        if target.execute("SELECT 1 FROM events WHERE workspace=? AND task=? AND revision=?",
                          (TO_WS, row["task"], row["revision"])).fetchone():
            present += 1
            continue
        target.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)", (
            TO_WS, row["task"], row["revision"], row["recorded"], row["prior"], row["state"], row["record"]))
        added += 1
    report["events"] = (len(events), added, present)

    revisions = _rows(source, "SELECT * FROM directive_revisions WHERE workspace=?", FROM_WS)
    added = present = 0
    for row in revisions:
        key = (TO_WS, row["directive_id"] + OFFSET, row["revision"])
        if target.execute("SELECT 1 FROM directive_revisions WHERE workspace=? AND directive_id=? AND revision=?",
                          key).fetchone():
            present += 1
            continue
        target.execute("INSERT INTO directive_revisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", key + (
            row["agent"], row["title"], row["scope"], row["body"], row["source"], row["candidate_sha"],
            row["evidence"], row["actor"], row["recorded"]))
        added += 1
    report["directive_revisions"] = (len(revisions), added, present)

    directive_events = _rows(source, "SELECT * FROM directive_events WHERE workspace=? ORDER BY id", FROM_WS)
    added = present = 0
    for row in directive_events:
        directive = row["directive_id"] + OFFSET
        if target.execute("""SELECT 1 FROM directive_events WHERE workspace=? AND directive_id=? AND revision=?
                             AND kind=? AND recorded=?""",
                          (TO_WS, directive, row["revision"], row["kind"], row["recorded"])).fetchone():
            present += 1
            continue
        target.execute("""INSERT INTO directive_events (workspace, directive_id, revision, kind, actor, recorded,
                          dispatch_id, detail, candidate_id) VALUES (?,?,?,?,?,?,?,?,?)""", (
            TO_WS, directive, row["revision"], row["kind"], row["actor"], row["recorded"],
            row["dispatch_id"], row["detail"], row["candidate_id"]))
        added += 1
    report["directive_events"] = (len(directive_events), added, present)
    return report


def run(source_path, target_path, apply=False):
    with closing(sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)) as source:
        if not source.execute("SELECT 1 FROM workspaces WHERE id=?", (FROM_WS,)).fetchone():
            raise SystemExit(f"The source has no '{FROM_WS}' workspace.")
        with closing(sqlite3.connect(target_path)) as live:
            if apply:
                target = live
            else:
                target = sqlite3.connect(":memory:")
                live.backup(target)
            try:
                if not target.execute("SELECT 1 FROM workspaces WHERE id=?", (TO_WS,)).fetchone():
                    raise SystemExit(f"The Hub has no '{TO_WS}' project; start the Hub once first.")
                target.execute("PRAGMA foreign_keys=ON")
                with target:
                    report = import_records(source, target)
                problems = target.execute("PRAGMA foreign_key_check").fetchall()
                if problems:
                    raise SystemExit(f"Foreign key check failed: {problems[:5]}")
            finally:
                if not apply:
                    target.close()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--apply", action="store_true", help="write to the target (default: dry run)")
    args = parser.parse_args()
    report = run(args.source, args.target, args.apply)
    print("APPLIED" if args.apply else "DRY RUN (nothing written)")
    for table, (total, added, present) in report.items():
        print(f"  {table:20} in MycoHub {total:3}   added {added:3}   already in the Hub {present:3}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
