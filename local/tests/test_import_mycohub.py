"""Importing the MycoHub service's records into Create XP Hub (director, 2026-12-09 21:25):
dry run writes nothing, apply is append-only with offset ids, and a second run adds nothing."""
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import import_mycohub as im
from server import load_configs
from store import Store

TABLES = ("workspaces", "correspondence", "directive_revisions", "directive_events", "tasks", "events")


class ImportMycoHub(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target = Path(folder.name) / "hub.sqlite3"
        Store(self.target, load_configs("createxp-hub"), assignments_on_dispatch=True)
        self.source = Path(folder.name) / "mycohub.sqlite3"
        with closing(sqlite3.connect(self.target)) as hub, closing(sqlite3.connect(self.source)) as src:
            for table in TABLES:
                src.execute(hub.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone()[0])
            # One Hub record already uses correspondence id 1, as on the live Hub.
            hub.execute("INSERT INTO correspondence VALUES (1,'mycohub',NULL,'codex','directive','Hub work','b','s','2026-12-09T01:00:00')")
            hub.commit()
            src.execute("INSERT INTO workspaces VALUES ('undergrowth','{}')")
            src.execute("INSERT INTO correspondence VALUES (1,'undergrowth',NULL,'claude','directive','Fix the bank','b','docs','2026-12-07T04:00:00')")
            src.execute("INSERT INTO correspondence VALUES (2,'undergrowth',1,'claude','note','Reply','b','x','2026-12-07T05:00:00')")
            src.execute("INSERT INTO directive_revisions VALUES ('undergrowth',1,1,'claude','Fix the bank','s','b','docs',NULL,'e','director','2026-12-07T04:00:00')")
            src.execute("INSERT INTO tasks VALUES ('undergrowth','g1d5','{\"id\":\"g1d5\"}','awaiting-response',1)")
            src.execute("INSERT INTO events VALUES ('undergrowth','g1d5',1,'2026-12-07T06:00:00','draft','awaiting-response','{}')")
            src.execute("""INSERT INTO directive_events (workspace, directive_id, revision, kind, actor, recorded, dispatch_id,
                           detail, candidate_id) VALUES ('undergrowth',1,1,'approved','director','2026-12-07T04:10:00',NULL,'ok',NULL)""")
            src.execute("""INSERT INTO directive_events (workspace, directive_id, revision, kind, actor, recorded, dispatch_id,
                           detail, candidate_id) VALUES ('undergrowth',1,1,'engineering-handoff','claude','2026-12-07T07:00:00',NULL,'done','g1d5')""")
            src.commit()

    def counts(self):
        with closing(sqlite3.connect(self.target)) as db:
            return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}

    def test_dry_run_writes_nothing(self):
        before = self.counts()
        report = im.run(self.source, self.target)
        self.assertEqual(report["correspondence"], (2, 2, 0))
        self.assertEqual(self.counts(), before)

    def test_apply_is_append_only_with_offset_ids_and_provenance(self):
        before = self.counts()
        im.run(self.source, self.target, apply=True)
        after = self.counts()
        self.assertEqual({t: after[t] - before[t] for t in TABLES},
                         {"workspaces": 0, "correspondence": 2, "directive_revisions": 1,
                          "directive_events": 2, "tasks": 1, "events": 1})
        with closing(sqlite3.connect(self.target)) as db:
            self.assertEqual(db.execute("SELECT title FROM correspondence WHERE id=1").fetchone()[0], "Hub work")
            imported = db.execute("SELECT workspace, title, source FROM correspondence WHERE id=101").fetchone()
            self.assertEqual(imported, ("mycoquest-undergrowth", "Fix the bank", "docs · imported from MycoHub #1"))
            self.assertEqual(db.execute("SELECT parent FROM correspondence WHERE id=102").fetchone()[0], 101)
            self.assertEqual(db.execute("SELECT candidate_id FROM directive_events WHERE directive_id=101 AND kind='engineering-handoff'")
                             .fetchone()[0], "g1d5")

    def test_running_twice_adds_nothing(self):
        im.run(self.source, self.target, apply=True)
        once = self.counts()
        report = im.run(self.source, self.target, apply=True)
        self.assertEqual(self.counts(), once)
        self.assertTrue(all(added == 0 for _, added, _ in report.values()))

    def test_a_clashing_id_stops_the_import(self):
        with closing(sqlite3.connect(self.target)) as db:
            db.execute("INSERT INTO correspondence VALUES (101,'mycohub',NULL,'codex','directive','Other','b','s','2026-12-09T02:00:00')")
            db.commit()
        with self.assertRaises(SystemExit):
            im.run(self.source, self.target, apply=True)


if __name__ == "__main__":
    unittest.main()
