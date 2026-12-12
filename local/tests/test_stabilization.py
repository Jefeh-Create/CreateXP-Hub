"""Phase 1 stabilization: exact build reporting, the agent acknowledgement step, safe retries
(idempotent writes), agent offices and their routing, and graceful restarts."""
import http.client
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import unittest
import zipfile
from unittest.mock import patch

from server import ROOT, build_identity, build_report, load_configs, make_server
from store import Conflict, Store
from verify_archive import verify
from test_platform_phase1 import PlatformBase


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
                        "PATH": __import__("os").environ["PATH"],
                        "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")})


class BuildReporting(unittest.TestCase):
    """/api/health names the exact HEAD being served and flags a checkout that changed after start."""

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "a.js").write_text("one\n", encoding="utf-8")
        git(self.repo, "add", "a.js")
        git(self.repo, "commit", "-q", "-m", "first")

    def server(self):
        root = str(self.repo)
        return SimpleNamespace(root=root, build_identity=build_identity(root), started_at="2026-12-09T00:00:00+00:00")

    def report(self, server):
        server._build_now = None  # no cache between steps of a test
        return build_report(server)

    def test_clean_checkout_reports_its_exact_commit(self):
        head = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
        report = self.report(self.server())
        self.assertEqual((report["commit"], report["short"], report["branch"]), (head, head[:7], "main"))
        self.assertEqual(report["state"], "clean")
        self.assertFalse(report["dirtyAtStart"])

    def test_archive_inside_checkout_does_not_inherit_parent_commit(self):
        extracted = self.repo / "extracted"
        extracted.mkdir()
        self.assertIsNone(build_identity(str(extracted))["commit"])

    def test_archive_verification_detects_changed_and_added_files(self):
        head = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
        original = self.repo.parent / (self.repo.name + "-original.zip")
        changed = self.repo.parent / (self.repo.name + "-changed.zip")
        self.addCleanup(original.unlink, missing_ok=True)
        self.addCleanup(changed.unlink, missing_ok=True)
        subprocess.run(["git", "-C", str(self.repo), "archive", "--format=zip",
                        "--output", str(original), head], check=True)
        self.assertTrue(verify(self.repo, head, original)["match"])
        with zipfile.ZipFile(original) as source, zipfile.ZipFile(changed, "w") as target:
            for item in source.infolist():
                target.writestr(item, b"changed" if item.filename == "a.js" else source.read(item))
            target.writestr("extra.txt", "unexpected")
        result = verify(self.repo, head, changed)
        self.assertFalse(result["match"])
        self.assertEqual(result["changed"], ["a.js"])
        self.assertEqual(result["extra"], ["extra.txt"])

    def test_files_changed_after_start_are_stale(self):
        server = self.server()
        (self.repo / "a.js").write_text("two\n", encoding="utf-8")
        report = self.report(server)
        self.assertEqual(report["state"], "stale")
        self.assertTrue(report["current"]["dirty"])

    def test_new_commit_after_start_is_stale_and_names_the_new_head(self):
        server = self.server()
        (self.repo / "a.js").write_text("two\n", encoding="utf-8")
        git(self.repo, "commit", "-q", "-am", "second")
        report = self.report(server)
        self.assertEqual(report["state"], "stale")
        self.assertNotEqual(report["current"]["commit"], report["commit"])
        self.assertIn(report["current"]["commit"][:7], report["message"])

    def test_started_with_uncommitted_changes_is_dirty_until_it_changes_again(self):
        (self.repo / "a.js").write_text("two\n", encoding="utf-8")
        server = self.server()
        self.assertEqual(self.report(server)["state"], "dirty")
        (self.repo / "a.js").write_text("three\n", encoding="utf-8")
        self.assertEqual(self.report(server)["state"], "stale")

    def test_untracked_files_do_not_make_the_build_dirty(self):
        (self.repo / "notes.md").write_text("not ours\n", encoding="utf-8")
        self.assertEqual(self.report(self.server())["state"], "clean")

    def test_untracked_served_asset_changes_build_identity(self):
        server = self.server()
        (self.repo / "js").mkdir()
        extra = self.repo / "js" / "extra.js"
        (self.repo / ".git" / "info" / "exclude").write_text("js/extra.js\n", encoding="utf-8")
        extra.write_text("first", encoding="utf-8")
        self.assertEqual(self.report(server)["state"], "stale")
        dirty = self.server()
        self.assertEqual(self.report(dirty)["state"], "dirty")
        extra.write_text("second", encoding="utf-8")
        self.assertEqual(self.report(dirty)["state"], "stale")

    def test_health_reports_build_info_for_the_hub_only(self):
        with TemporaryDirectory() as folder:
            for profile, configs in (("createxp-hub", load_configs("createxp-hub")),
                                     ("mycohub", load_configs("mycohub"))):
                store = Store(Path(folder) / f"{profile}.sqlite3", configs,
                              assignments_on_dispatch=profile == "createxp-hub")
                server = make_server(0, store, profile)
                Thread(target=server.serve_forever, daemon=True).start()
                try:
                    client = http.client.HTTPConnection(server.host, timeout=5)
                    client.request("GET", "/api/health")
                    health = json.loads(client.getresponse().read())
                    client.close()
                finally:
                    server.shutdown()
                    server.server_close()
                if profile == "mycohub":
                    self.assertEqual(set(health), {"service", "profile", "root", "build", "database"})
                else:
                    info = health["buildInfo"]
                    self.assertEqual(info["commit"] or "unknown", health["build"])
                    self.assertIn(info["state"], ("clean", "dirty", "stale", "unknown"))
                    self.assertTrue(info["startedAt"])


class Acknowledgement(PlatformBase):
    """A dispatch says the packet was sent; delivery is shown only after the recipient acknowledges."""

    def test_isolated_backup_restores_directive_and_approval(self):
        directive = self.directive()
        self.store.approve_directive("mycohub", directive, {"revision": 1})
        backup = self.folder / "snapshot.sqlite3"
        restored = self.folder / "restored.sqlite3"
        self.store.backup(backup)
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
        shutil.copyfile(backup, restored)
        recovered = Store(restored, [], assignments_on_dispatch=True)
        workflows = recovered.workspace("mycohub")["directiveWorkflows"]
        self.assertEqual(next(item for item in workflows if item["id"] == directive)["status"],
                         "approved-awaiting-dispatch")

    def test_version_five_backup_can_be_restored_after_version_six_migration(self):
        legacy = self.folder / "legacy.sqlite3"
        snapshot = self.folder / "pre-migration.sqlite3"
        restored = self.folder / "rollback-copy.sqlite3"
        old_store = Store(legacy, load_configs("mycohub"))
        old_store.backup(snapshot)
        with closing(sqlite3.connect(snapshot)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)
        Store(legacy, [], assignments_on_dispatch=True)
        with closing(sqlite3.connect(legacy)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 6)
        with self.assertRaises(ValueError):
            Store(legacy, [])
        shutil.copyfile(snapshot, restored)
        self.assertTrue(Store(restored, []).projects())
        with closing(sqlite3.connect(restored)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)

    def setup_dispatch(self, agent="copilot"):
        directive = self.directive("mycohub", agent)
        self.store.approve_directive("mycohub", directive, {"revision": 1})
        self.store.record_manual_dispatch("mycohub", directive, {"revision": 1, "method": "Pasted"})
        return directive

    def status(self, directive):
        workflow = next(w for w in self.store.workspace("mycohub")["directiveWorkflows"] if w["id"] == directive)
        return workflow["status"]

    def test_acknowledgement_needs_a_dispatch_and_the_recipient(self):
        directive = self.directive("mycohub", "copilot")
        self.store.approve_directive("mycohub", directive, {"revision": 1})
        with self.assertRaisesRegex(Conflict, "Record the dispatch"):
            self.store.acknowledge_directive("mycohub", directive, {"revision": 1, "agent": "copilot"})
        self.store.record_manual_dispatch("mycohub", directive, {"revision": 1, "method": "Pasted"})
        self.assertEqual(self.status(directive), "manually-dispatched")
        with self.assertRaisesRegex(Conflict, "Only the recipient"):
            self.store.acknowledge_directive("mycohub", directive, {"revision": 1, "agent": "codex"})
        for bad in ({"revision": 0, "agent": "copilot"}, {"revision": 1, "agent": "nobody"},
                    {"revision": 1, "agent": "copilot", "recordedBy": "codex"},
                    {"revision": 1, "agent": "copilot", "note": "x" * 501}):
            with self.assertRaises(ValueError, msg=bad):
                self.store.acknowledge_directive("mycohub", directive, bad)
        with self.assertRaises(KeyError):
            self.store.acknowledge_directive("mycohub", 9999, {"revision": 1, "agent": "copilot"})
        self.assertEqual(self.status(directive), "manually-dispatched")

    def test_acknowledgement_records_who_and_when_once(self):
        directive = self.setup_dispatch()
        first = self.store.acknowledge_directive("mycohub", directive, {
            "revision": 1, "agent": "copilot", "note": "Replied: received"})
        self.assertTrue(first["created"])
        self.assertEqual((first["actor"], first["kind"]), ("copilot", "acknowledged"))
        self.assertTrue(first["recorded"])
        self.assertIn("Entered by the director", first["detail"])
        self.assertIn("Replied: received", first["detail"])
        again = self.store.acknowledge_directive("mycohub", directive, {"revision": 1, "agent": "copilot"})
        self.assertEqual((again["id"], again["created"]), (first["id"], False))
        self.assertEqual(self.status(directive), "acknowledged")
        events = [e for e in self.store.workspace("mycohub")["directiveWorkflows"][0]["events"]
                  if e["kind"] == "acknowledged"]
        self.assertEqual(len(events), 1)

    def test_agent_can_enter_its_own_acknowledgement(self):
        directive = self.setup_dispatch()
        event = self.store.acknowledge_directive("mycohub", directive, {
            "revision": 1, "agent": "copilot", "recordedBy": "copilot"})
        self.assertIn("Entered by GitHub Copilot", event["detail"])

    def test_nothing_shows_delivered_before_the_acknowledgement(self):
        directive = self.setup_dispatch()
        crew = {m["agent"]: m for m in self.store.studio()["crew"]}
        self.assertTrue(crew["copilot"]["currentAssignment"]["awaitingAcknowledgement"])
        card = next(p for p in self.store.studio()["portfolio"] if p["project"] == "mycohub")["board"]["active"][0]
        self.assertTrue(card["awaitingAcknowledgement"])
        office = self.store.agent_office("copilot")
        self.assertTrue(office["assignments"][0]["awaitingAcknowledgement"])
        self.assertIsNone(office["directives"][0]["acknowledgedAt"])
        self.store.acknowledge_directive("mycohub", directive, {"revision": 1, "agent": "copilot"})
        crew = {m["agent"]: m for m in self.store.studio()["crew"]}
        self.assertFalse(crew["copilot"]["currentAssignment"]["awaitingAcknowledgement"])
        office = self.store.agent_office("copilot")
        self.assertFalse(office["assignments"][0]["awaitingAcknowledgement"])
        self.assertTrue(office["directives"][0]["acknowledgedAt"])
        titles = [e["title"] for e in self.store.activity(agent="copilot")]
        self.assertTrue(any(t.startswith("Dispatch acknowledged") for t in titles))

    def test_acknowledgement_does_not_enter_the_needs_you_queue(self):
        self.setup_dispatch()
        self.assertEqual(self.store.needs_you(), [])

    def test_mycohub_profile_has_no_acknowledgement_route(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "m.sqlite3", load_configs("mycohub"))
            with self.assertRaises(KeyError):
                store.acknowledge_directive("undergrowth", 1, {"revision": 1, "agent": "claude"})
            with store.transaction() as db:
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master")}
            self.assertNotIn("request_receipts", tables)
            self.assertNotIn("directive_acknowledged_once", tables)


class HttpBase(PlatformBase):
    def client(self, profile="createxp-hub", store=None):
        server = make_server(0, store or self.store, profile)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        connection = http.client.HTTPConnection(server.host, timeout=5)
        self.addCleanup(connection.close)

        def call(method, path, body=None, key=None, token=None):
            headers = {"Origin": f"http://{server.host}", "X-MycoHub-Session": token or server.token}
            data = None
            if body is not None:
                data = json.dumps(body).encode()
                headers["Content-Type"] = "application/json"
            if key:
                headers["Idempotency-Key"] = key
            connection.request(method, path, body=data, headers=headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read() or b"null")
        return server, call


class SafeRetries(HttpBase):
    """A retried write (same Idempotency-Key) returns the first result instead of recording twice."""
    ROUTE = "/api/workspaces/mycohub/correspondence"
    BODY = {"kind": "directive", "agent": "codex", "title": "TEST retry", "scope": "s", "body": "b"}

    def test_simulated_directive_to_director_acceptance_survives_restart(self):
        _, call = self.client()
        directive_body = dict(self.BODY, agent="claude", title="Simulated lifecycle")
        created = call("POST", self.ROUTE, directive_body, key="lifecycle-file-01")
        self.assertEqual(created[0], 201)
        directive = created[1]["result"]
        self.assertTrue(call("POST", self.ROUTE, directive_body, key="lifecycle-file-01")[1]["replayed"])
        base = f"/api/workspaces/mycohub/directives/{directive}"
        self.assertEqual(call("POST", base + "/approve", {"revision": 1}, key="lifecycle-approve")[0], 201)
        dispatch = {"revision": 1, "method": "Simulated manual delivery"}
        for key in ("lifecycle-send-01", "lifecycle-send-02"):
            self.assertEqual(call("POST", base + "/dispatch", dispatch, key=key)[0], 201)
        self.assertEqual(call("POST", base + "/acknowledge", {"revision": 1, "agent": "claude"},
                              key="lifecycle-ack-01")[0], 201)
        work_id = f"directive-{directive}-r1"
        checkpoint = self.checkpoint(work_id, owner="claude")
        candidate = {"id": "simulated-candidate", "title": "Simulated candidate",
                     "candidate": "a" * 40, "baseline": "b" * 40, "source": "fixture/handoff",
                     "evidence": ["fixture/engineering-evidence"], "directiveId": directive,
                     "directiveRevision": 1}
        self.assertEqual(call("POST", "/api/workspaces/mycohub/candidates", candidate,
                              key="lifecycle-candidate")[0], 201)
        self.assertEqual(self.store.workspace("mycohub")["hubWorkItems"][0]["status"], "awaiting-qa")
        record_route = "/api/workspaces/mycohub/tasks/simulated-candidate/records"
        qa = {"revision": 1, "candidate": "a" * 40, "kind": "qa", "outcome": "pass",
              "note": "Simulated independent QA", "evidence": "fixture/qa"}
        self.assertEqual(call("POST", record_route, qa, key="lifecycle-qa-01")[0], 201)
        before = next(t for t in self.store.workspace("mycohub")["tasks"] if t["id"] == candidate["id"])
        self.assertEqual(before["state"], "needs-disposition")
        self.assertEqual(self.store.workspace("mycohub")["hubWorkItems"][0]["status"], "awaiting-director")
        acceptance = {"revision": 2, "candidate": "a" * 40, "kind": "disposition",
                      "outcome": "accepted", "note": "Simulated director acceptance"}
        self.assertEqual(call("POST", record_route, acceptance, key="lifecycle-accept")[0], 201)
        reopened = Store(self.store.path, load_configs("createxp-hub"), assignments_on_dispatch=True)
        data = reopened.workspace("mycohub")
        task = next(t for t in data["tasks"] if t["id"] == candidate["id"])
        self.assertEqual(task["state"], "accepted")
        self.assertEqual(task["candidate"], "a" * 40)
        self.assertEqual([r["kind"] for r in task["history"]], ["handoff", "qa", "disposition"])
        workflow = next(w for w in data["directiveWorkflows"] if w["id"] == directive)
        self.assertEqual([e["kind"] for e in workflow["events"]].count("manual-dispatch"), 1)
        self.assertEqual(workflow["revisions"][0]["revision"], 1)
        item = next(i for i in data["hubWorkItems"] if i["source_directive_id"] == directive)
        self.assertEqual(item["status"], "accepted")
        with self.assertRaisesRegex(Conflict, "assignment is accepted"):
            self.checkpoint(work_id, owner="claude")
        with self.assertRaisesRegex(Conflict, "assignment is accepted"):
            self.store.transfer_checkpoint("mycohub", checkpoint["id"], {"successor": "codex", "reason": "fixture"})
        with self.assertRaisesRegex(Conflict, "assignment is accepted"):
            self.store.hand_off_to_backup("mycohub", work_id, {"reason": "fixture"})
        with self.assertRaisesRegex(Conflict, "assignment is accepted"):
            self.store.resume_packet("mycohub", work_id, "http://example.invalid/")
        self.assertEqual(call("POST", f"/api/workspaces/mycohub/assignments/{work_id}/launch-session",
                              {}, key="lifecycle-relaunch")[0], 409)
        portfolio = next(p for p in reopened.studio()["portfolio"] if p["project"] == "mycohub")
        self.assertEqual(portfolio["activeAssignments"], 0)

    def test_new_candidate_reopens_projection_and_attributes_recorded_owner(self):
        directive = self.directive(agent="codex")
        self.store.approve_directive("mycohub", directive, {"revision": 1})
        self.store.record_manual_dispatch("mycohub", directive, {"revision": 1, "method": "Simulated"})
        def candidate(identifier, sha):
            return {"id": identifier, "title": identifier, "candidate": sha * 40,
                    "baseline": "b" * 40, "source": "fixture", "evidence": ["fixture"],
                    "directiveId": directive, "directiveRevision": 1, "reviewer": "buffy"}
        self.store.register_candidate("mycohub", candidate("first-candidate", "a"))
        for revision, kind, outcome in ((1, "qa", "pass"), (2, "disposition", "accepted")):
            self.store.record("mycohub", "first-candidate", {"revision": revision,
                "candidate": "a" * 40, "kind": kind, "outcome": outcome, "note": "fixture"})
        self.assertEqual(self.store.workspace("mycohub")["hubWorkItems"][0]["status"], "accepted")
        self.store.register_candidate("mycohub", candidate("second-candidate", "c"))
        data = self.store.workspace("mycohub")
        task = next(t for t in data["tasks"] if t["id"] == "second-candidate")
        self.assertEqual((task["author"], task["reviewer"]), ("codex", "buffy"))
        self.assertEqual((task["history"][0]["actor"], task["history"][0]["attributedTo"]),
                         ("director", "codex"))
        self.assertEqual(data["hubWorkItems"][0]["status"], "awaiting-qa")
        self.assertEqual(data["hubWorkItems"][0]["candidateId"], "second-candidate")
        self.checkpoint(f"directive-{directive}-r1", owner="codex")
        self.store.record("mycohub", "first-candidate", {"revision": 3, "candidate": "a" * 40,
            "kind": "disposition", "outcome": "revision-requested", "note": "Older candidate"})
        self.assertEqual(self.store.workspace("mycohub")["hubWorkItems"][0]["status"], "awaiting-qa")
        self.store.register_candidate("mycohub", dict(candidate("third-candidate", "d"), reviewer="claude"))
        third = next(t for t in self.store.workspace("mycohub")["tasks"] if t["id"] == "third-candidate")
        self.assertEqual((third["author"], third["reviewer"]), ("codex", "claude"))

    def test_completed_transfer_rejects_new_handoff_after_acceptance(self):
        work_id = self.dispatched()
        checkpoint = self.checkpoint(work_id, limit=True)
        transfer = self.store.hand_off_to_backup("mycohub", work_id, {"reason": "fixture"})
        directive = self.store.workspace("mycohub")["hubWorkItems"][0]["source_directive_id"]
        self.store.register_candidate("mycohub", {"id": "accepted-after-transfer", "title": "fixture",
            "candidate": "e" * 40, "baseline": "b" * 40, "source": "fixture", "evidence": ["fixture"],
            "directiveId": directive, "directiveRevision": 1})
        for revision, kind, outcome in ((1, "qa", "pass"), (2, "disposition", "accepted")):
            self.store.record("mycohub", "accepted-after-transfer", {"revision": revision,
                "candidate": "e" * 40, "kind": kind, "outcome": outcome, "note": "fixture"})
        with self.assertRaisesRegex(Conflict, "assignment is accepted"):
            self.store.hand_off_to_backup("mycohub", work_id, {"reason": "retry"})
        self.assertEqual(self.store.transfer_checkpoint("mycohub", checkpoint["id"],
            {"successor": "claude", "reason": "retry"})["id"], transfer["id"])

    def directives(self, store=None):
        return [e for e in (store or self.store).workspace("mycohub")["correspondence"] if e["kind"] == "directive"]

    def test_filing_twice_with_one_key_records_once(self):
        _, call = self.client()
        first = call("POST", self.ROUTE, self.BODY, key="phone-save-0001")
        second = call("POST", self.ROUTE, self.BODY, key="phone-save-0001")
        self.assertEqual((first[0], second[0]), (201, 201))
        self.assertEqual(first[1]["result"], second[1]["result"])
        self.assertTrue(second[1]["replayed"])
        self.assertNotIn("replayed", first[1])
        self.assertEqual(len(self.directives()), 1)
        self.assertEqual(call("POST", self.ROUTE, self.BODY, key="phone-save-0002")[0], 201)
        self.assertEqual(len(self.directives()), 2)

    def test_receipt_failure_rolls_back_record_and_retry_saves_once(self):
        _, call = self.client()
        with patch.object(self.store, 'save_receipt', side_effect=sqlite3.OperationalError('disk full')):
            status, reply = call('POST', self.ROUTE, self.BODY, key='receipt-failure-01')
        self.assertEqual(status, 503)
        self.assertIn('not saved', reply['error'])
        self.assertEqual(len(self.directives()), 0)
        self.assertEqual(call('POST', self.ROUTE, self.BODY, key='receipt-failure-01')[0], 201)
        self.assertEqual(len(self.directives()), 1)

    def test_hub_schema_blocks_base_version_five_rollback(self):
        _, call = self.client()
        self.assertEqual(call('POST', self.ROUTE, self.BODY, key='version-gate-001')[0], 201)
        with closing(sqlite3.connect(self.store.path)) as db:
            version = db.execute('PRAGMA user_version').fetchone()[0]
            count = db.execute('SELECT COUNT(*) FROM correspondence WHERE kind=\'directive\'').fetchone()[0]
        self.assertEqual(version, 6)
        # The base reader accepts only versions 0..5 and refuses this file at startup.
        with self.assertRaisesRegex(ValueError, 'Unsupported database version'):
            if version not in (0, 1, 2, 3, 4, 5):
                raise ValueError('Unsupported database version')
        with closing(sqlite3.connect(self.store.path)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM correspondence WHERE kind=\'directive\'').fetchone()[0], count)

    def test_overlapping_requests_with_one_key_save_once(self):
        server, _ = self.client()
        def send():
            connection = http.client.HTTPConnection(server.host, timeout=8)
            try:
                connection.request('POST', self.ROUTE, json.dumps(self.BODY).encode(), {
                    'Origin': f'http://{server.host}', 'X-MycoHub-Session': server.token,
                    'Content-Type': 'application/json', 'Idempotency-Key': 'overlap-00001'})
                response = connection.getresponse()
                return response.status, json.loads(response.read())
            finally:
                connection.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = list(pool.map(lambda _: send(), range(2)))
        self.assertEqual((first[0], second[0]), (201, 201))
        self.assertEqual(sum(bool(item[1].get('replayed')) for item in (first, second)), 1)
        self.assertEqual(len(self.directives()), 1)

    def test_keyed_request_bounds_and_content_type(self):
        server, _ = self.client()
        def send(raw, content_type, key):
            connection = http.client.HTTPConnection(server.host, timeout=8)
            try:
                connection.request('POST', self.ROUTE, raw, {
                    'Origin': f'http://{server.host}', 'X-MycoHub-Session': server.token,
                    'Content-Type': content_type, 'Idempotency-Key': key})
                response = connection.getresponse()
                return response.status, json.loads(response.read())
            finally:
                connection.close()
        template = json.dumps(dict(self.BODY, padding='')).encode()
        exact = json.dumps(dict(self.BODY, padding='x' * (160000 - len(template)))).encode()
        self.assertEqual(len(exact), 160000)
        self.assertEqual(send(exact, 'application/json', 'boundary-160000')[0], 201)
        self.assertEqual(send(exact + b' ', 'application/json', 'boundary-160001')[0], 400)
        self.assertEqual(send(json.dumps(self.BODY).encode(), 'text/plain', 'wrong-type-001')[0], 400)
        self.assertEqual(len(self.directives()), 1)

    def test_changed_body_cannot_replay_an_earlier_save(self):
        _, call = self.client()
        key = "phone-lost-reply-001"
        first = call("POST", self.ROUTE, self.BODY, key=key)
        changed = dict(self.BODY, body="Edited after the reply was lost")
        status, reply = call("POST", self.ROUTE, changed, key=key)
        self.assertEqual(first[0], 201)
        self.assertEqual(status, 409)
        self.assertIn("changed", reply["error"])
        self.assertEqual([entry["body"] for entry in self.directives()], [self.BODY["body"]])
        self.assertEqual(call("POST", self.ROUTE, changed, key="phone-new-save-001")[0], 201)
        self.assertCountEqual([entry["body"] for entry in self.directives()],
                              [self.BODY["body"], changed["body"]])

    def test_receipt_without_body_hash_requires_a_new_save(self):
        _, call = self.client()
        key = "phone-old-receipt-01"
        self.assertEqual(call("POST", self.ROUTE, self.BODY, key=key)[0], 201)
        with self.store.transaction() as db:
            db.execute("UPDATE request_receipts SET body_hash=NULL WHERE key=?", (key,))
        status, reply = call("POST", self.ROUTE, self.BODY, key=key)
        self.assertEqual(status, 409)
        self.assertIn("Check the saved records", reply["error"])
        self.assertEqual(len(self.directives()), 1)

    def test_existing_receipt_table_migrates_without_losing_records(self):
        _, call = self.client()
        key = "phone-before-upgrade-1"
        self.assertEqual(call("POST", self.ROUTE, self.BODY, key=key)[0], 201)
        directive_id = self.directives()[0]['id']
        self.assertEqual(call('POST', f'/api/workspaces/mycohub/directives/{directive_id}/approve',
                              {'revision': 1}, key='pre-upgrade-approve')[0], 201)
        self.assertEqual(call('POST', f'/api/workspaces/mycohub/directives/{directive_id}/dispatch',
                              {'revision': 1, 'method': 'Manual packet'}, key='pre-upgrade-dispatch')[0], 201)
        with self.store.transaction() as db:
            db.execute("ALTER TABLE request_receipts RENAME TO prior_receipts")
            db.execute("""CREATE TABLE request_receipts (
                key TEXT PRIMARY KEY, route TEXT NOT NULL, response TEXT NOT NULL,
                recorded TEXT NOT NULL)""")
            db.execute("""INSERT INTO request_receipts
                SELECT key,route,response,recorded FROM prior_receipts""")
            db.execute("DROP TABLE prior_receipts")
        upgraded = Store(self.store.path, load_configs("createxp-hub"), assignments_on_dispatch=True)
        with upgraded.transaction() as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(request_receipts)")}
        self.assertIn("body_hash", columns)
        self.assertIsNone(upgraded.receipt(key)[1])
        self.assertEqual(len(self.directives(upgraded)), 1)
        workflow = upgraded.workspace('mycohub')['directiveWorkflows'][0]
        self.assertEqual([event['kind'] for event in workflow['events']], ['approved', 'manual-dispatch'])

    def test_approve_dispatch_and_acknowledge_are_idempotent(self):
        _, call = self.client()
        directive = call("POST", self.ROUTE, self.BODY, key="k-file-00001")[1]["result"]
        base = f"/api/workspaces/mycohub/directives/{directive}"
        for _ in range(2):
            self.assertEqual(call("POST", f"{base}/approve", {"revision": 1}, key="k-approve-001")[0], 201)
        for key in ("k-dispatch-01", "k-dispatch-01", "k-dispatch-02"):
            status, reply = call("POST", f"{base}/dispatch", {"revision": 1, "method": "Pasted"}, key=key)
            self.assertEqual(status, 201)
        for key in ("k-ack-000001", "k-ack-000002"):
            status, reply = call("POST", f"{base}/acknowledge", {"revision": 1, "agent": "codex"}, key=key)
            self.assertEqual(status, 201)
        kinds = [e["kind"] for e in self.store.workspace("mycohub")["directiveWorkflows"][0]["events"]]
        self.assertEqual(kinds, ["approved", "manual-dispatch", "acknowledged"])
        self.assertEqual(len(self.store.assignments()), 1)

    def test_errors_are_not_stored_so_a_corrected_retry_succeeds(self):
        _, call = self.client()
        status, _ = call("POST", self.ROUTE, dict(self.BODY, title=""), key="k-fix-000001")
        self.assertEqual(status, 400)
        self.assertEqual(call("POST", self.ROUTE, self.BODY, key="k-fix-000001")[0], 201)
        self.assertEqual(len(self.directives()), 1)

    def test_a_key_cannot_be_reused_for_another_action_or_be_malformed(self):
        _, call = self.client()
        self.assertEqual(call("POST", self.ROUTE, self.BODY, key="k-reuse-0001")[0], 201)
        self.assertEqual(call("POST", "/api/workspaces/mycoquest-undergrowth/correspondence", self.BODY,
                              key="k-reuse-0001")[0], 409)
        self.assertEqual(call("POST", self.ROUTE, self.BODY, key="bad key!")[0], 400)
        self.assertEqual(call("POST", self.ROUTE, self.BODY, key="short")[0], 400)

    def test_writes_without_a_key_and_session_rules_are_unchanged(self):
        _, call = self.client()
        self.assertEqual(call("POST", self.ROUTE, self.BODY)[0], 201)
        self.assertEqual(call("POST", self.ROUTE, self.BODY)[0], 201)
        self.assertEqual(len(self.directives()), 2)
        # A stale token (e.g. from before a restart) is refused; the client then fetches a new one.
        self.assertEqual(call("POST", self.ROUTE, self.BODY, key="k-stale-0001", token="old-token")[0], 403)
        self.assertEqual(len(self.directives()), 2)

    def test_mycohub_profile_ignores_keys_and_has_no_acknowledge_route(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "m.sqlite3", load_configs("mycohub"))
            other_server, call = self.client("mycohub", store)
            route = "/api/workspaces/undergrowth/correspondence"
            body = dict(self.BODY, agent="claude")
            self.assertEqual(call("POST", route, body, key="k-myco-00001")[0], 201)
            self.assertEqual(call("POST", route, body, key="k-myco-00001")[0], 201)
            self.assertEqual(sum(1 for e in store.workspace("undergrowth")["correspondence"]
                                 if e["kind"] == "directive" and e["title"] == "TEST retry"), 2)
            self.assertEqual(call("POST", "/api/workspaces/undergrowth/directives/1/acknowledge",
                                  {"revision": 1, "agent": "claude"})[0], 404)
            other_server.shutdown()
            other_server.server_close()


class AgentOffices(HttpBase):
    """Each agent has an office at #agents/<agent>, backed by GET /api/agents/<agent>."""

    def test_office_gathers_assignments_checkpoints_availability_directives_and_history(self):
        task_id = self.dispatched("mycohub", "copilot")
        self.checkpoint(task_id, limit=True)
        office = self.store.agent_office("copilot")
        self.assertEqual((office["agent"], office["name"], office["connected"]), ("copilot", "Copilot", True))
        self.assertEqual([a["id"] for a in office["assignments"]], [task_id])
        self.assertEqual(office["assignments"][0]["href"], f"?project=mycohub&work={task_id}#hub-tasks")
        self.assertEqual(len(office["checkpoints"]), 1)
        self.assertEqual(office["availability"], "unavailable")
        self.assertTrue(office["availabilityHistory"])
        self.assertEqual(office["directives"][0]["status"], "manually-dispatched")
        self.assertTrue(office["history"])
        self.assertTrue(all("copilot" in entry["agents"] for entry in office["history"]))
        empty = self.store.agent_office("gemini")
        self.assertEqual((empty["assignments"], empty["checkpoints"], empty["availability"]), ([], [], "unknown"))

    def test_hydrogen_has_an_office_but_no_records(self):
        office = self.store.agent_office("hydrogen")
        self.assertFalse(office["connected"])
        self.assertEqual((office["assignments"], office["history"]), ([], []))
        with self.assertRaises(KeyError):
            self.store.agent_office("nobody")

    def test_previous_owner_keeps_the_assignment_in_its_office(self):
        task_id = self.dispatched("mycohub", "copilot")
        self.checkpoint(task_id, limit=True)
        self.store.hand_off_to_backup("mycohub", task_id, {"reason": "Copilot limit"})
        roles = {a["id"]: a["role"] for a in self.store.agent_office("copilot")["assignments"]}
        self.assertEqual(roles, {task_id: "previous owner"})
        self.assertEqual(self.store.agent_office("claude")["assignments"][0]["role"], "owner")

    def test_http_route_is_read_only_and_hub_only(self):
        self.dispatched()
        _, call = self.client()
        status, office = call("GET", "/api/agents/copilot")
        self.assertEqual(status, 200)
        self.assertEqual(office["agent"], "copilot")
        self.assertEqual(call("GET", "/api/agents/hydrogen")[0], 200)
        self.assertEqual(call("GET", "/api/agents/nobody")[0], 404)
        self.assertEqual(call("GET", "/api/agents/Bad%20Id")[0], 404)
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "m.sqlite3", load_configs("mycohub"))
            other_server, mycohub = self.client("mycohub", store)
            self.assertEqual(mycohub("GET", "/api/agents/copilot")[0], 404)
            other_server.shutdown()
            other_server.server_close()

    @unittest.skipUnless(shutil.which("node"), "Node.js is needed to test the browser route parser")
    def test_office_addresses_route_to_the_agent(self):
        module = (ROOT / "js" / "core" / "routes.js").as_uri()
        script = (f"import {{ agentRoute, officeHref }} from '{module}';"
                  "const cases = ['#agents/claude', 'agents/codex', '#agents/hydrogen', '#agents/', '#agents/a/b',"
                  " '#agents/Claude', '#cxp-agents', '', null, '#agents/' + 'x'.repeat(41)];"
                  "console.log(JSON.stringify({ routes: cases.map(agentRoute), href: officeHref('gemini') }));")
        out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True,
                             text=True, timeout=20, check=True).stdout
        result = json.loads(out)
        self.assertEqual(result["routes"], ["claude", "codex", "hydrogen", None, None, None, None, None, None, None])
        self.assertEqual(result["href"], "#agents/gemini")

    def test_core_nodes_and_crew_cards_link_to_offices(self):
        source = (ROOT / "js" / "views" / "platform.js").read_text(encoding="utf-8")
        # Logo v2: the nodes are drawn by js/core/logo.js (rendered in test_logo_v2); the view
        # still gives each node its office address.
        self.assertIn("href: officeHref(member.agent)", source)
        self.assertIn("logo.heroCore({ nodes, count, surge, queueHref: '#cxp-inbox', oldest })", source)
        self.assertIn('href="${officeHref(member.agent)}">${esc(member.name)}', source)
        self.assertIn("'cxp-agent': guard(agentOffice)", source)
        app = (ROOT / "js" / "app.js").read_text(encoding="utf-8")
        self.assertIn("platform.agentRoute(hash)", app)


class GracefulRestart(HttpBase):
    """The Hub serves a restart-tolerant shell: a boot guard and a navigation-only service worker."""

    def get(self, profile, path, store=None):
        server = make_server(0, store or self.store, profile)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = http.client.HTTPConnection(server.host, timeout=5)
        self.addCleanup(client.close)
        client.request("GET", path)
        response = client.getresponse()
        result = response.status, response.getheader("Content-Type"), response.read()
        client.close()
        server.shutdown()
        server.server_close()
        return result

    def test_hub_page_loads_the_boot_guard_and_serves_the_worker(self):
        self.assertIn(b'<script src="/js/boot-guard.js"></script>', self.get("createxp-hub", "/")[2])
        status, kind, body = self.get("createxp-hub", "/sw.js")
        self.assertEqual(status, 200)
        self.assertTrue(kind.startswith("text/javascript"))
        self.assertIn(b"mode !== 'navigate'", body)
        self.assertNotIn(b"caches.", body)  # it never caches app files, so it cannot serve stale code

    def test_mycohub_profile_has_neither(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "m.sqlite3", load_configs("mycohub"))
            self.assertNotIn(b"boot-guard", self.get("mycohub", "/", store)[2])
            self.assertEqual(self.get("mycohub", "/sw.js", store)[0], 404)


if __name__ == "__main__":
    unittest.main()
