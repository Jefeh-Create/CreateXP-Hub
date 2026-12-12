"""Offline end-to-end staged downgrade using the actual prior HTTP server."""
from contextlib import closing
import http.client
import io
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
import zipfile

from db_recovery import snapshot, prepare_restore
from store import Store


class PriorServerRestore(unittest.TestCase):
    def test_staged_restore_starts_previous_server_with_original_record(self):
        sha = "b2298405419761f7efd3b0d21e2947b475079978"
        root = Path(__file__).resolve().parents[2]
        archive = subprocess.check_output(["git", "-C", str(root), "archive", "--format=zip", sha])
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            old = folder / "old"
            old.mkdir()
            with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
                zipped.extractall(old)
            env = dict(os.environ, LOCALAPPDATA=str(folder / "data"), PYTHONPATH=str(old / "local"),
                       PYTHONDONTWRITEBYTECODE="1")
            source, backup, restored, safety, audit = (folder / n for n in
                ("current.db", "backup.db", "restored.db", "safety.db", "audit.json"))
            subprocess.run([sys.executable, "-c", "from store import Store; import sys; Store(sys.argv[1], [], True)",
                            str(source)], cwd=old, env=env, check=True)
            with closing(sqlite3.connect(source)) as db, db:
                db.execute("INSERT INTO workspaces VALUES ('restore-fixture', '{}')")
                db.execute("INSERT INTO hub_work_items (workspace,id,title,source_workspace,owner,status) VALUES ('restore-fixture','task','Before backup','restore-fixture','codex','active')")
            snapshot(source, backup)
            Store(source, [], assignments_on_dispatch=True)
            with closing(sqlite3.connect(source)) as db, db:
                db.execute("UPDATE hub_work_items SET title='After backup'")
            prepare_restore(source, backup, restored, safety, audit, authorize_downgrade=True,
                            acknowledge_later_writes=True)
            data = folder / "data" / "CreatEXP" / "CreateXPHub"
            data.mkdir(parents=True)
            shutil.copyfile(restored, data / "createxp-hub.sqlite3")
            with closing(socket.socket()) as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            process = subprocess.Popen([sys.executable, "-B", str(old / "local" / "server.py"),
                                        "--profile", "createxp-hub", "--port", str(port), "--no-session-launch"],
                                       cwd=old, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                deadline = time.monotonic() + 15
                while True:
                    try:
                        with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=1)) as client:
                            client.request("GET", "/api/health")
                            response = client.getresponse()
                            self.assertEqual(response.status, 200)
                            response.read()
                        break
                    except OSError:
                        if process.poll() is not None or time.monotonic() >= deadline:
                            self.fail("Previous server did not start on the restored fixture")
                        time.sleep(0.1)
                with closing(sqlite3.connect(data / "createxp-hub.sqlite3")) as db:
                    self.assertEqual(db.execute("SELECT title FROM hub_work_items WHERE workspace='restore-fixture'").fetchone()[0], "Before backup")
                with closing(sqlite3.connect(safety)) as db:
                    self.assertEqual(db.execute("SELECT title FROM hub_work_items WHERE workspace='restore-fixture'").fetchone()[0], "After backup")
            finally:
                process.terminate()
                process.wait(timeout=10)
