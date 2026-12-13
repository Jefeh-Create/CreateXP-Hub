"""Retain a synthetic rollback and its encrypted safety package in a NEW directory."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from db_recovery import prepare_restore, snapshot
from seal_recovery import seal, verify
from store import Store

OLD = "b2298405419761f7efd3b0d21e2947b475079978"
ROOT = Path(__file__).resolve().parents[1]


def rehearse(directory):
    directory.mkdir(parents=True, exist_ok=False)
    historical = directory / "old-store"
    historical.mkdir()
    for name in ("store.py","operations.py"):
        (historical/name).write_bytes(subprocess.check_output(["git","show",f"{OLD}:local/{name}"],cwd=ROOT))
    current, backup, safety, restored, evidence = (directory/n for n in
        ("current.sqlite3","before.sqlite3","safety.sqlite3","restored.sqlite3","recovery-evidence.json"))
    old_env = dict(os.environ,PYTHONPATH=str(historical),PYTHONDONTWRITEBYTECODE="1")
    old_cmd = [sys.executable,"-B","-c","import sys; from store import Store; Store(sys.argv[1],[],True)"]
    subprocess.run(old_cmd+[str(current)],cwd=historical,env=old_env,check=True)
    with closing(sqlite3.connect(current)) as db, db:
        db.execute("INSERT INTO workspaces VALUES('fixture','{}')")
        db.execute("""INSERT INTO hub_work_items(workspace,id,title,source_workspace,owner,status)
                   VALUES('fixture','fixture-task','Original rehearsal assignment','fixture','codex','active')""")
    snapshot(current,backup)
    store = Store(current,[],True)
    checkpoint = dict(taskId="fixture-task",owner="codex",actor="codex",branch="fixture/recovery",
                      revision=OLD,completed="Synthetic post-backup checkpoint",outstanding="Director selection",
                      nextAction="Inspect inventory",evidence=["synthetic fixture"])
    store.create_checkpoint("fixture",checkpoint)
    audit = prepare_restore(current,backup,restored,safety,evidence,authorize_downgrade=True,acknowledge_later_writes=True)
    if not any(r["table"]=="hub_checkpoints" and r["changeSinceBackup"]=="added" for r in audit["affectedRecords"]):
        raise ValueError("Later checkpoint missing from rollback inventory")
    # Validate disposable copies through both store versions, retaining originals unmodified.
    check = directory / "old-verify.sqlite3"
    snapshot(restored,check)
    subprocess.run(old_cmd+[str(check)],cwd=historical,env=old_env,check=True)
    for path, count in ((check,0),(safety,1)):
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
            if db.execute("PRAGMA foreign_key_check").fetchall() or db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise ValueError("Recovery integrity check failed")
            if db.execute("SELECT count(*) FROM hub_checkpoints WHERE task_id='fixture-task'").fetchone()[0]!=count:
                raise ValueError("Recovery checkpoint relationship mismatch")
    revision = subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    envelope = directory / "studio-recovery.aesgcm.json"
    seal(safety,evidence,envelope,revision)
    result = dict(verify(envelope),artifactSha256=hashlib.sha256(envelope.read_bytes()).hexdigest(),
                  verifiedAt=datetime.now(timezone.utc).isoformat(),fixtureOnly=True)
    (directory/"verification.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("new_directory",type=Path)
    rehearse(p.parse_args().new_directory.resolve())
