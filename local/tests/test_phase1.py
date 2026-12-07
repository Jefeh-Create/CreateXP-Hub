from contextlib import closing
import http.client
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from server import ROOT, make_server
from store import Conflict, Store


class PhaseOne(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite3"
        config = json.loads((ROOT / "local/workspaces/undergrowth.json").read_text())
        self.task = config["tasks"][0]
        fixture = {"id": "fixture", "name": "Library fixture", "tasks": [self.task]}
        self.store = Store(self.path, [config, fixture])
        self.record = lambda revision, kind, outcome: dict(revision=revision,
            candidate=self.task["candidate"], kind=kind, outcome=outcome, note="Fixture evidence")

    def save(self, revision, kind, outcome):
        self.store.record("undergrowth", self.task["id"], self.record(revision, kind, outcome))

    def candidate(self):
        return dict(id="g1d5-functional-anatomy-370c438", title="G1D.5 Functional Anatomy",
            candidate="370c438c19c3c40674e6ee1ffa4afe11e37e1d50",
            baseline="230d0a572e098f58c711957ed6ab01076eedf07d",
            handoffSha="0cf4c63d5271b993c8373902c7bf3b9866271d0d",
            branch="auto/g1d5-gait-bank-lash-20261206", branchState="local-only",
            engineeringResult="Claudius (engineering report): 789 passed, 0 failed",
            scope="Walk/strike duties; a lash from your own limb.",
            source="docs/handoff.md#G1D.5",
            evidence=["docs/handoff.md@0cf4c63d5271b993c8373902c7bf3b9866271d0d",
                "Claudius engineering result: 789 passed, 0 failed on 370c438"])

    def record_candidate(self, task, revision, kind, outcome, evidence="Candidate QA receipt"):
        self.store.record("undergrowth", task["id"], dict(revision=revision,
            candidate=task["candidate"], kind=kind, outcome=outcome,
            note="Candidate-scoped evidence", evidence=evidence))

    def task_in(self, workspace, store=None):
        return (store or self.store).workspace(workspace)["tasks"][0]

    def test_lifecycle_restart_backup_and_amendment(self):
        self.save(0, "handoff", "permission-required")
        self.assertEqual(self.task_in("undergrowth")["state"], "awaiting-approval")
        with self.assertRaises(Conflict):
            self.save(1, "qa", "pass")
        self.save(1, "handoff", "sent")
        self.save(2, "qa", "fix-first")
        self.save(3, "disposition", "revision-requested")
        self.save(4, "disposition", "rejected")
        with self.assertRaisesRegex(Conflict, "passing independent QA"):
            self.save(5, "disposition", "accepted")
        self.assertEqual(self.task_in("fixture")["state"], "draft")
        backup = self.path.with_name("backup.sqlite3")
        self.store.backup(backup)
        for path in (self.path, backup):
            task = self.task_in("undergrowth", Store(path, []))
            self.assertEqual(task["state"], "rejected")
            self.assertEqual(len(task["history"]), 5)
            self.assertEqual(task["history"][3]["outcome"], "revision-requested")

    def test_acceptance_requires_passing_qa(self):
        for workspace, outcome in (("undergrowth", "fix-first"), ("fixture", "inconclusive")):
            with self.subTest(outcome=outcome):
                self.store.record(workspace, self.task["id"], self.record(0, "handoff", "sent"))
                self.store.record(workspace, self.task["id"], self.record(1, "qa", outcome))
                with self.assertRaisesRegex(Conflict, "passing independent QA"):
                    self.store.record(workspace, self.task["id"], self.record(2, "disposition", "accepted"))
                self.store.record(workspace, self.task["id"], self.record(2, "disposition", "revision-requested"))
                self.assertEqual(self.task_in(workspace)["state"], "revision-requested")

    def test_passing_qa_allows_acceptance(self):
        self.save(0, "handoff", "sent")
        self.save(1, "qa", "pass")
        self.save(2, "disposition", "accepted")
        self.assertEqual(self.task_in("undergrowth")["state"], "accepted")

    def test_candidate_qa_is_scoped_and_both_candidates_survive_reload(self):
        legacy = dict(id="g1d4-functional-anatomy", title="G1D.4",
            candidate="230d0a572e098f58c711957ed6ab01076eedf07d",
            baseline="734fd2295eac6d94bebc09b3ee6ca71b1e171fda",
            source="Prior MycoHub pilot", evidence=["Recorded prior handoff"])
        self.store.register_candidate("undergrowth", legacy)
        self.store.register_candidate("undergrowth", self.candidate())
        old = next(task for task in self.store.workspace("undergrowth")["tasks"]
                   if task["id"] == "g1d4-functional-anatomy")
        new = next(task for task in self.store.workspace("undergrowth")["tasks"]
                   if task["id"] == "g1d5-functional-anatomy-370c438")

        self.record_candidate(old, 0, "handoff", "sent")
        self.record_candidate(old, 1, "qa", "pass", "pass-state screenshot note")
        self.record_candidate(new, 0, "handoff", "sent")
        with self.assertRaisesRegex(Conflict, "not available in the current state"):
            self.record_candidate(new, 1, "disposition", "accepted")
        self.record_candidate(new, 1, "qa", "fix-first", "QA pending report URL")
        with self.assertRaisesRegex(Conflict, "passing independent QA"):
            self.record_candidate(new, 2, "disposition", "accepted")
        self.record_candidate(new, 2, "disposition", "revision-requested")

        reloaded = Store(self.path, []).workspace("undergrowth")
        by_id = {task["id"]: task for task in reloaded["tasks"]}
        self.assertTrue({old["id"], new["id"]}.issubset(by_id))
        self.assertEqual(by_id[old["id"]]["history"][-1]["outcome"], "pass")
        self.assertEqual(by_id[old["id"]]["history"][-1]["evidence"], "pass-state screenshot note")
        self.assertEqual(by_id[new["id"]]["history"][-1]["outcome"], "revision-requested")
        self.assertEqual(by_id[new["id"]]["history"][-2]["candidate"], new["candidate"])
        self.assertEqual(by_id[new["id"]]["candidate"], "370c438c19c3c40674e6ee1ffa4afe11e37e1d50")
        self.assertEqual(by_id[new["id"]]["handoffSha"], "0cf4c63d5271b993c8373902c7bf3b9866271d0d")
        self.assertEqual(by_id[new["id"]]["branchState"], "local-only")
        self.assertEqual(by_id[new["id"]]["branch"], "auto/g1d5-gait-bank-lash-20261206")
        self.assertEqual(by_id[new["id"]]["engineeringResult"],
                         "Claudius (engineering report): 789 passed, 0 failed")

    def test_candidate_registration_requires_unique_sha_and_evidence(self):
        candidate = self.candidate()
        with self.assertRaisesRegex(ValueError, "full commit SHA"):
            self.store.register_candidate("undergrowth", dict(candidate, candidate=None))
        with self.assertRaisesRegex(ValueError, "evidence reference"):
            self.store.register_candidate("undergrowth", dict(candidate, evidence=[]))
        self.store.register_candidate("undergrowth", candidate)
        with self.assertRaisesRegex(Conflict, "already registered"):
            self.store.register_candidate("undergrowth", dict(candidate, id="g1d5-second"))
        with self.assertRaisesRegex(ValueError, "Handoff SHA"):
            self.store.register_candidate("undergrowth", dict(candidate, id="g1d5-invalid-handoff",
                candidate="e" * 40, handoffSha="not-a-sha"))

    def test_failed_update_rolls_back_event(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TRIGGER fail_write BEFORE UPDATE ON tasks BEGIN
                        SELECT raise(ABORT, 'fixture failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.save(0, "handoff", "sent")
        self.assertEqual(self.task_in("undergrowth")["history"], [])

    def test_candidate_and_reviewer_validation(self):
        payload = self.record(0, "handoff", "sent")
        payload["candidate"] = "0" * 40
        with self.assertRaises(Conflict):
            self.store.record("undergrowth", self.task["id"], payload)
        with self.assertRaises(ValueError):
            Store.validate_task(dict(self.task, reviewer=self.task["author"].upper()))

    def test_http_origin_token_and_asset_boundary(self):
        server = make_server(0, self.store)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = http.client.HTTPConnection(server.host, timeout=3)
        self.addCleanup(client.close)
        route = "/api/workspaces/undergrowth/tasks/" + self.task["id"] + "/records"

        def request(method, path, headers=None, body=None):
            client.request(method, path, body, headers or {})
            result = client.getresponse()
            return result.status, result.read()

        body = json.dumps(self.record(0, "handoff", "sent"))
        headers = {"Content-Type": "application/json", "Origin": "http://" + server.host}
        self.assertEqual(request("POST", route, headers, body)[0], 403)
        token = json.loads(request("GET", "/api/session")[1])["token"]
        headers["X-MycoHub-Session"] = token
        self.assertEqual(request("POST", route, dict(headers, Origin="https://example.com"), body)[0], 403)
        self.assertEqual(request("POST", route, headers, "{")[0], 400)
        self.assertEqual(request("POST", route, headers, body)[0], 201)
        candidate_body = json.dumps(self.candidate())
        self.assertEqual(request("POST", "/api/workspaces/undergrowth/candidates",
            headers, candidate_body)[0], 201)
        self.assertEqual(len(json.loads(request("GET", "/api/workspaces/undergrowth")[1])["tasks"]), 2)
        self.assertEqual(request("GET", "/local/workspaces/undergrowth.json")[0], 404)
        self.assertEqual(request("GET", "/data/../local/workspaces/undergrowth.json")[0], 404)
        self.assertEqual(request("GET", "/")[0], 200)
        self.assertIn(b'meta name="mycohub-local"', request("GET", "/index.html")[1])
        self.assertEqual(request("GET", "/")[1], request("GET", "/index.html")[1])

    def test_correspondence_provenance_and_isolation(self):
        directive = dict(kind="directive", agent="gemini", title="Research field cues", body="Return evidence")
        self.store.correspond("undergrowth", directive)
        parent = self.store.workspace("undergrowth")["correspondence"][0]["id"]
        reply = dict(directive, kind="research", parent=parent)
        with self.assertRaises(ValueError):
            self.store.correspond("fixture", reply)
        with self.assertRaises(ValueError):
            self.store.correspond("undergrowth", dict(reply, agent="codex"))
        self.store.correspond("undergrowth", reply)
        dispatch = dict(reply, kind="dispatch")
        self.store.correspond("undergrowth", dispatch)
        with self.assertRaises(Conflict):
            self.store.correspond("undergrowth", dispatch)
        rows = Store(self.path, []).workspace("undergrowth")["correspondence"]
        self.assertEqual([row["kind"] for row in rows], ["dispatch", "research", "directive"])
        self.assertEqual(rows[1]["parent"], parent)
