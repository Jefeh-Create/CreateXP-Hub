import sqlite3
from contextlib import closing
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from db_recovery import snapshot, prepare_restore
from store import Store


class RecoverySnapshotTest(unittest.TestCase):
    def test_guarded_restore_preserves_current_and_demands_downgrade_acknowledgment(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            current, backup, restored, safety, evidence = (folder / p for p in ("current.db", "backup.db", "restore.db", "safety.db", "audit.json"))
            for path, version in ((current, 6), (backup, 5)):
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute(f"PRAGMA user_version={version}")
                    db.execute("CREATE TABLE entries (value TEXT)")
                    db.execute("INSERT INTO entries VALUES (?)", (str(version),))
            with self.assertRaises(ValueError):
                prepare_restore(current, backup, restored, safety, evidence, authorize_downgrade=True)
            self.assertFalse(restored.exists())
            result = prepare_restore(current, backup, restored, safety, evidence,
                                     authorize_downgrade=True, acknowledge_later_writes=True)
            self.assertFalse(result["currentReplaced"])
            for path, expected in ((current, "6"), (safety, "6"), (restored, "5")):
                with closing(sqlite3.connect(path)) as db:
                    self.assertEqual(db.execute("SELECT value FROM entries").fetchone()[0], expected)
            self.assertTrue(evidence.is_file())

    def test_old_build_restores_synthetic_assignment_after_candidate_upgrade(self):
        old_sha = "b2298405419761f7efd3b0d21e2947b475079978"
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ("store.py", "operations.py"):
                content = subprocess.check_output(["git", "-C", str(root), "show", f"{old_sha}:local/{name}"])
                (folder / name).write_bytes(content)
            db_path, backup, restored = (folder / n for n in ("old.db", "backup.db", "restored.db"))
            env = dict(os.environ, PYTHONPATH=str(folder))
            old_open = "from store import Store; import sys; Store(sys.argv[1], [], True)"
            subprocess.run([sys.executable, "-c", old_open, str(db_path)], cwd=folder, env=env, check=True)
            with closing(sqlite3.connect(db_path)) as db, db:
                db.execute("INSERT INTO workspaces VALUES ('fixture', '{}')")
                db.execute("INSERT INTO hub_work_items (workspace,id,title,source_workspace,owner,status) VALUES ('fixture','task','Synthetic','fixture','codex','active')")
                db.execute("INSERT INTO hub_checkpoints (workspace,task_id,owner,branch,revision,completed,outstanding,blocker,next_action,evidence,actor,recorded_at) VALUES ('fixture','task','codex','test','abc','done','todo','none','next','fixture','director','2026-01-01')")
            snapshot(db_path, backup)
            Store(db_path, [], assignments_on_dispatch=True)
            with closing(sqlite3.connect(db_path)) as db, db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
                db.execute("UPDATE hub_work_items SET title='after migration'")
            snapshot(backup, restored)
            subprocess.run([sys.executable, "-c", old_open, str(restored)], cwd=folder, env=env, check=True)
            with closing(sqlite3.connect(restored)) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)
                self.assertEqual(db.execute("SELECT title FROM hub_work_items").fetchone()[0], "Synthetic")
                self.assertEqual(db.execute("SELECT next_action FROM hub_checkpoints").fetchone()[0], "next")

    def test_snapshot_preserves_version_and_data_and_refuses_overwrite(self):
        with TemporaryDirectory() as directory:
            source, backup, restored = (Path(directory) / name for name in ("live.db", "backup.db", "restore.db"))
            with closing(sqlite3.connect(source)) as db, db:
                db.execute("PRAGMA user_version=5")
                db.execute("CREATE TABLE sample (value TEXT)")
                db.execute("INSERT INTO sample VALUES ('before upgrade')")
            snapshot(source, backup)
            with closing(sqlite3.connect(source)) as db, db:
                db.execute("PRAGMA user_version=6")
                db.execute("INSERT INTO sample VALUES ('after upgrade')")
            snapshot(backup, restored)
            with closing(sqlite3.connect(restored)) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)
                self.assertEqual(db.execute("SELECT value FROM sample").fetchall(), [("before upgrade",)])
            with self.assertRaises(FileExistsError):
                snapshot(source, backup, 6)
            with self.assertRaises(ValueError):
                snapshot(source, Path(directory) / "wrong.db")
            self.assertFalse((Path(directory) / "wrong.db").exists())
            self.assertFalse(list(Path(directory).glob(".studio-snapshot-*.tmp")))
