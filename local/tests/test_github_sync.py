from contextlib import closing
import http.client
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import github_sync
from github_sync import GitHubUnavailable
from server import ROOT, make_server
from store import Store


class GitHubSync(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sync.sqlite3"
        self.config = json.loads((ROOT / "local/workspaces/undergrowth.json").read_text())
        self.store = Store(self.path, [self.config])
        self.task = self.config["tasks"][0]
        self.items = [
            self.commit("a"),
            self.commit("b"),
        ]

    def commit(self, letter, parent=None):
        return {
            "sha": letter * 40,
            "title": f"Fixture change {letter.upper()}",
            "parentSha": parent,
            "author": "Claudius fixture",
            "committedAt": "2026-12-07T12:00:00Z",
            "url": f"https://github.com/Jefeh-Create/Mycoquest.Undergrowth/commit/{letter * 40}",
        }

    def preview(self, items=None, branch="main"):
        return self.store.save_github_preview(
            "undergrowth", self.config["repository"], branch, self.items if items is None else items)

    def test_preview_cancel_and_successful_check_do_not_change_tracker(self):
        before = self.store.workspace("undergrowth")
        preview = self.preview()
        checked = self.store.workspace("undergrowth")
        self.assertEqual(checked["tasks"], before["tasks"])
        self.assertEqual(checked["githubSync"]["applied"], [])
        self.assertEqual(checked["githubSync"]["lastCheck"]["branch"], "main")
        self.assertEqual(checked["githubSync"]["latestPreview"]["snapshotId"], preview["snapshotId"])

        self.store.cancel_github_preview("undergrowth", {"snapshotId": preview["snapshotId"]})
        canceled = self.store.workspace("undergrowth")
        self.assertIsNone(canceled["githubSync"]["latestPreview"])
        self.assertIsNotNone(canceled["githubSync"]["lastCheck"])
        self.assertEqual(canceled["githubSync"]["applied"], [])
        self.assertEqual(canceled["tasks"], before["tasks"])

    def test_only_selected_commit_is_applied_and_retry_is_idempotent(self):
        preview = self.preview()
        selection = {"branch": "main", "snapshotId": preview["snapshotId"], "selected": ["a" * 40]}
        first = self.store.apply_github_selection("undergrowth", selection)
        retry = self.store.apply_github_selection("undergrowth", selection)
        reloaded = Store(self.path, []).workspace("undergrowth")

        self.assertEqual(len(first["applied"]), 1)
        self.assertEqual(first["applied"][0]["status"], "applied")
        self.assertEqual(retry["applied"][0]["status"], "already-tracked")
        self.assertEqual([item["sha"] for item in reloaded["githubSync"]["applied"]], ["a" * 40])
        self.assertNotIn("b" * 40, [item["sha"] for item in reloaded["githubSync"]["applied"]])
        self.assertEqual(len(reloaded["tasks"]), len(self.config["tasks"]))
        self.assertEqual(reloaded["githubSync"]["lastApplied"]["sha"], "a" * 40)

    def test_exact_local_candidate_becomes_remote_only_after_apply(self):
        candidate_sha = "c" * 40
        self.store.register_candidate("undergrowth", {
            "id": "local-only-sync-candidate", "title": "Local-only fixture candidate",
            "candidate": candidate_sha, "baseline": self.task["candidate"],
            "source": "fixture handoff", "evidence": ["fixture commit evidence"],
            "branch": "feature/fixture", "branchState": "local-only",
        })
        preview = self.preview([self.commit("c", self.task["candidate"])], "feature/fixture")
        before = self.store.workspace("undergrowth")
        local = next(task for task in before["tasks"] if task["candidate"] == candidate_sha)
        self.assertEqual(local["branchState"], "local-only")
        self.assertEqual(local["history"], [])

        self.store.apply_github_selection("undergrowth", {
            "branch": "feature/fixture", "snapshotId": preview["snapshotId"],
            "selected": [candidate_sha],
        })
        after = self.store.workspace("undergrowth")
        remote = next(task for task in after["tasks"] if task["candidate"] == candidate_sha)
        self.assertEqual(remote["branchState"], "remote")
        self.assertEqual(remote["branch"], "feature/fixture")
        self.assertEqual(remote["history"], [])
        self.assertEqual(remote["state"], "draft")

    def test_retry_links_candidate_registered_after_commit_was_applied(self):
        candidate_sha = "c" * 40
        preview = self.preview([self.commit("c")])
        selection = {"branch": "main", "snapshotId": preview["snapshotId"],
            "selected": [candidate_sha]}
        self.store.apply_github_selection("undergrowth", selection)
        self.store.register_candidate("undergrowth", {
            "id": "late-local-candidate", "title": "Late local candidate",
            "candidate": candidate_sha, "baseline": self.task["candidate"],
            "source": "fixture handoff", "evidence": ["fixture commit evidence"],
            "branch": "feature/late", "branchState": "local-only",
        })

        retry = self.store.apply_github_selection("undergrowth", selection)
        after = self.store.workspace("undergrowth")
        candidate = next(task for task in after["tasks"] if task["id"] == "late-local-candidate")
        applied = after["githubSync"]["applied"]

        self.assertEqual(retry["applied"][0]["status"], "already-tracked")
        self.assertEqual(retry["applied"][0]["task_id"], "late-local-candidate")
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0]["task_id"], "late-local-candidate")
        self.assertEqual(candidate["branchState"], "remote")
        self.assertEqual(candidate["branch"], "main")
        self.assertEqual(candidate["history"], [])
        self.assertEqual(candidate["state"], "draft")

    def test_failed_apply_rolls_back_every_selected_item_and_can_retry(self):
        preview = self.preview()
        selection = {"branch": "main", "snapshotId": preview["snapshotId"],
            "selected": ["a" * 40, "b" * 40]}
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TRIGGER fail_second_sync BEFORE INSERT ON github_sync_applied
                WHEN NEW.sha = 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'
                BEGIN SELECT raise(ABORT, 'fixture interrupted save'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.apply_github_selection("undergrowth", selection)
        self.assertEqual(self.store.workspace("undergrowth")["githubSync"]["applied"], [])

        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TRIGGER fail_second_sync")
        self.store.apply_github_selection("undergrowth", selection)
        self.assertEqual(len(self.store.workspace("undergrowth")["githubSync"]["applied"]), 2)

    def test_http_fetch_failure_is_read_only_and_retry_succeeds(self):
        server = make_server(0, self.store)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = http.client.HTTPConnection(server.host, timeout=3)
        self.addCleanup(client.close)

        def request(method, path, body=None, headers=None):
            client.request(method, path, body, headers or {})
            response = client.getresponse()
            return response.status, json.loads(response.read())

        session = request("GET", "/api/session")[1]["token"]
        headers = {"Content-Type": "application/json", "Origin": "http://" + server.host,
            "X-MycoHub-Session": session}
        route = "/api/workspaces/undergrowth/github-sync/preview?branch=main"
        with patch("server.list_commits", side_effect=[
                GitHubUnavailable("Fixture connection unavailable"), self.items]):
            status, failed = request("GET", route)
            self.assertEqual(status, 503)
            self.assertIn("Fixture connection unavailable", failed["error"])
            unchanged = self.store.workspace("undergrowth")["githubSync"]
            self.assertIsNone(unchanged["lastCheck"])
            self.assertIsNone(unchanged["latestPreview"])

            status, success = request("GET", route)
            self.assertEqual(status, 200)
            self.assertEqual(success["items"][0]["sha"], "a" * 40)
            self.assertIsNotNone(self.store.workspace("undergrowth")["githubSync"]["lastCheck"])

        status, denied = request("POST", "/api/workspaces/undergrowth/github-sync/preview",
            json.dumps({"branch": "main"}), headers)
        self.assertEqual(status, 405)
        self.assertIn("read-only", denied["error"])

    def test_cancelled_and_stale_previews_cannot_be_applied(self):
        preview = self.preview()
        self.store.cancel_github_preview("undergrowth", {"snapshotId": preview["snapshotId"]})
        with self.assertRaisesRegex(ValueError, "expired or was canceled"):
            self.store.apply_github_selection("undergrowth", {
                "branch": "main", "snapshotId": preview["snapshotId"], "selected": ["a" * 40],
            })
        with self.assertRaisesRegex(ValueError, "valid GitHub branch"):
            self.store.save_github_preview("undergrowth", self.config["repository"], "../main", [])

    def test_github_cli_requests_are_read_only_gets(self):
        response = type("Response", (), {"returncode": 0, "stdout": "[]", "stderr": ""})()
        with patch("github_sync.subprocess.run", return_value=response) as run:
            self.assertEqual(github_sync.list_branches(self.config["repository"]), [])
        args = run.call_args.args[0]
        self.assertIn("-X", args)
        self.assertEqual(args[args.index("-X") + 1], "GET")
        self.assertFalse(any(value.upper() in ("POST", "PUT", "PATCH", "DELETE") for value in args))


if __name__ == "__main__":
    unittest.main()
