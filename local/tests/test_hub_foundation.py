from contextlib import closing
from datetime import date, timedelta
import http.client
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from github_sync import GitHubUnavailable
from server import ROOT, make_server
from store import Conflict, Store


class HubFoundation(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "hub.sqlite3"
        self.configs = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((ROOT / "local/workspaces").glob("*.json"))
        ]
        self.undergrowth = next(config for config in self.configs if config["id"] == "undergrowth")
        self.hub = next(config for config in self.configs if config["id"] == "create-xp-hub")
        self.store = Store(self.path, self.configs)

    def task(self, store=None):
        data = (store or self.store).workspace("create-xp-hub")
        return data["hubWorkItems"][0]

    def checkpoint(self, task=None):
        task = task or self.task()
        return self.store.create_checkpoint("create-xp-hub", {
            "taskId": task["id"],
            "owner": task["owner"],
            "branch": task["branch"],
            "revision": task["revision"],
            "completed": "Validated isolated migration and project-scoped sync.",
            "outstanding": "Independent Codex review and director rollout.",
            "blocker": "",
            "nextAction": "Review the feature branch.",
            "evidence": ["local/tests/test_hub_foundation.py"],
        })

    def commit(self, letter):
        return {
            "sha": letter * 40,
            "title": f"Hub fixture commit {letter.upper()}",
            "parentSha": None,
            "author": "Fixture",
            "committedAt": "2026-12-08T12:00:00Z",
            "url": f"https://github.com/Jefeh-Create/mycoquest-command-center/commit/{letter * 40}",
        }

    def test_projects_and_capacity_observations_survive_reload(self):
        projects = self.store.projects()
        self.assertEqual([project["id"] for project in projects],
                         ["undergrowth", "create-xp-hub"])
        old = self.store.workspace("undergrowth")
        new = self.store.workspace("create-xp-hub")
        self.assertTrue(old["tasks"])
        self.assertEqual(new["tasks"], [])
        self.assertEqual(new["hubWorkItems"][0]["source_directive_id"], 9)

        capacity = {item["agent"]: item for item in new["teamCapacity"]}
        self.assertEqual(capacity["claude"]["observation"]["usage_consumed"], 0)
        self.assertIsNone(capacity["copilot"]["observation"]["usage_consumed"])
        self.assertEqual(capacity["codex"]["agent"], "codex")
        self.assertEqual(capacity["gpt"]["agent"], "gpt")
        self.assertNotEqual(capacity["codex"]["agent"], capacity["gpt"]["agent"])
        status_by_agent = {item["agent"]: item for item in new["projectStatuses"]}
        self.assertEqual(status_by_agent["copilot"]["availability"], "busy")
        self.assertEqual(status_by_agent["copilot"]["eligibility"], "unknown")

        reloaded = Store(self.path, []).workspace("create-xp-hub")
        reloaded_capacity = {item["agent"]: item for item in reloaded["teamCapacity"]}
        self.assertEqual(reloaded_capacity["claude"]["observation"]["usage_consumed"], 0)
        self.assertIsNone(reloaded_capacity["copilot"]["observation"]["usage_consumed"])

    def test_v4_migration_preserves_under_growth_records_and_seeds_hub(self):
        legacy_path = self.path.with_name("legacy-v4.sqlite3")
        legacy_store = Store(legacy_path, [self.undergrowth])
        task = self.undergrowth["tasks"][0]
        legacy_store.record("undergrowth", task["id"], {
            "revision": 0, "candidate": task["candidate"], "kind": "handoff",
            "outcome": "sent", "note": "Existing handoff",
        })
        legacy_store.record("undergrowth", task["id"], {
            "revision": 1, "candidate": task["candidate"], "kind": "qa",
            "outcome": "pass", "note": "Existing QA",
        })
        directive_id = legacy_store.correspond("undergrowth", {
            "kind": "directive", "agent": "copilot", "title": "Legacy directive",
            "scope": "Preserve this record", "body": "Existing directive body",
            "source": "existing evidence", "evidence": [],
        })
        legacy_store.approve_directive("undergrowth", directive_id, {"revision": 1})
        with closing(sqlite3.connect(legacy_path)) as db, db:
            for table in ("checkpoint_transfers", "hub_checkpoints", "task_authorizations",
                          "agent_project_status", "hub_work_items", "capacity_observations"):
                db.execute(f"DROP TABLE {table}")
            db.execute("PRAGMA user_version = 4")

        migrated = Store(legacy_path, self.configs)
        preserved = migrated.workspace("undergrowth")
        existing_task = next(item for item in preserved["tasks"] if item["id"] == task["id"])
        workflow = next(item for item in preserved["directiveWorkflows"] if item["id"] == directive_id)
        self.assertEqual(existing_task["state"], "needs-disposition")
        self.assertEqual([event["outcome"] for event in existing_task["history"]], ["sent", "pass"])
        self.assertEqual(workflow["status"], "approved-awaiting-dispatch")
        self.assertEqual(workflow["revisions"][0]["title"], "Legacy directive")
        self.assertEqual(len(migrated.workspace("create-xp-hub")["hubWorkItems"]), 1)
        with closing(sqlite3.connect(legacy_path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)

    def test_transfer_requires_authorization_availability_and_eligibility(self):
        task = self.task()
        self.store.authorize_successor("create-xp-hub", {
            "taskId": task["id"], "agent": "gpt", "source": "Director test authorization",
        })
        observation_date = date.today().isoformat()
        self.store.record_project_status("create-xp-hub", {
            "taskId": task["id"], "agent": "gpt", "assignment": "Hub successor",
            "availability": "available", "eligibility": "eligible",
            "source": "Stale fixture status",
            "observedAt": (date.today() - timedelta(days=8)).isoformat(),
        })
        checkpoint = self.checkpoint(task)
        transfer = {"successor": "gpt", "reason": "Fixture director confirmation"}
        with self.assertRaisesRegex(Conflict, "current available status"):
            self.store.transfer_checkpoint("create-xp-hub", checkpoint["id"], transfer)

        self.store.record_project_status("create-xp-hub", {
            "taskId": task["id"], "agent": "gpt", "assignment": "Hub successor",
            "availability": "available", "eligibility": "unknown",
            "source": "Fixture availability observation", "observedAt": observation_date,
        })
        with self.assertRaisesRegex(Conflict, "eligibility must be separately recorded"):
            self.store.transfer_checkpoint("create-xp-hub", checkpoint["id"], transfer)

        self.store.record_project_status("create-xp-hub", {
            "taskId": task["id"], "agent": "gpt", "assignment": "Hub successor",
            "availability": "available", "eligibility": "eligible",
            "source": "Director eligibility decision", "observedAt": observation_date,
        })
        first = self.store.transfer_checkpoint("create-xp-hub", checkpoint["id"], transfer)
        retry = self.store.transfer_checkpoint("create-xp-hub", checkpoint["id"], transfer)
        self.assertEqual(first["id"], retry["id"])
        self.assertEqual(first["previous_owner"], "copilot")
        self.assertEqual(first["successor"], "gpt")
        with self.assertRaisesRegex(Conflict, "already has a confirmed transfer"):
            self.store.transfer_checkpoint("create-xp-hub", checkpoint["id"], {
                "successor": "claude", "reason": "Second transfer is not allowed",
            })

        reloaded = self.task(Store(self.path, []))
        self.assertEqual(reloaded["owner"], "gpt")
        self.assertEqual(reloaded["checkpoints"][0]["evidence"], ["local/tests/test_hub_foundation.py"])
        self.assertEqual(reloaded["transfers"][0]["previous_owner"], "copilot")
        self.assertEqual(reloaded["transfers"][0]["successor"], "gpt")

    def test_unknown_stale_and_zero_capacity_values_are_distinct(self):
        self.store.record_capacity_observation({
            "agent": "codex", "provider": "OpenAI", "account": "Fixture account",
            "usageConsumed": "0", "usageUnit": "%", "window": "daily", "resetsAt": "",
            "source": "Fixture manual observation",
            "observedAt": (date.today() - timedelta(days=8)).isoformat(),
        })
        capacity = {item["agent"]: item for item in self.store.workspace("undergrowth")["teamCapacity"]}
        self.assertEqual(capacity["codex"]["observation"]["usage_consumed"], 0)
        self.assertEqual(capacity["codex"]["status"], "stale")
        self.assertEqual(capacity["copilot"]["status"], "unknown")
        with self.assertRaisesRegex(ValueError, "between 0 and 100"):
            self.store.record_capacity_observation({
                "agent": "gpt", "provider": "OpenAI", "usageConsumed": 101,
                "usageUnit": "%", "source": "Invalid fixture", "observedAt": date.today().isoformat(),
            })

    def test_github_apply_is_project_scoped_idempotent_and_atomic(self):
        repository = self.hub["repository"]
        preview = self.store.save_github_preview(
            "create-xp-hub", repository, "main", [self.commit("a"), self.commit("b")])
        selection = {"branch": "main", "snapshotId": preview["snapshotId"],
                     "selected": ["a" * 40, "b" * 40]}
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TRIGGER fail_second_hub_sync BEFORE INSERT ON github_sync_applied
                WHEN NEW.workspace='create-xp-hub'
                    AND NEW.sha='bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb' BEGIN
                    SELECT raise(ABORT, 'fixture interrupted save'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.apply_github_selection("create-xp-hub", selection)
        self.assertEqual(self.store.workspace("create-xp-hub")["githubSync"]["applied"], [])
        self.assertEqual(self.store.workspace("undergrowth")["githubSync"]["applied"], [])

        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP TRIGGER fail_second_hub_sync")
        selection["selected"] = ["a" * 40]
        self.store.apply_github_selection("create-xp-hub", selection)
        retry = self.store.apply_github_selection("create-xp-hub", selection)
        reloaded = Store(self.path, []).workspace("create-xp-hub")
        self.assertEqual(retry["applied"][0]["status"], "already-tracked")
        self.assertEqual([item["sha"] for item in reloaded["githubSync"]["applied"]], ["a" * 40])
        self.assertEqual(self.store.workspace("undergrowth")["githubSync"]["applied"], [])

    def test_project_list_and_github_preview_retry_use_selected_workspace(self):
        server = make_server(0, self.store)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = http.client.HTTPConnection(server.host, timeout=3)
        self.addCleanup(client.close)

        def request(method, path):
            client.request(method, path)
            response = client.getresponse()
            return response.status, json.loads(response.read())

        status, projects = request("GET", "/api/projects")
        self.assertEqual(status, 200)
        self.assertEqual([project["id"] for project in projects],
                         ["undergrowth", "create-xp-hub"])
        route = "/api/workspaces/create-xp-hub/github-sync/preview?branch=main"
        with patch("server.list_commits", side_effect=[
                GitHubUnavailable("Fixture connection unavailable"), [self.commit("a")]]):
            status, failed = request("GET", route)
            self.assertEqual(status, 503)
            self.assertIn("Fixture connection unavailable", failed["error"])
            self.assertIsNone(self.store.workspace("create-xp-hub")["githubSync"]["lastCheck"])
            self.assertEqual(self.store.workspace("undergrowth")["githubSync"]["applied"], [])
            status, retried = request("GET", route)
            self.assertEqual(status, 200)
            self.assertEqual(retried["repository"], self.hub["repository"])


if __name__ == "__main__":
    unittest.main()
