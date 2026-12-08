"""Create XP Hub as an independent service: profile, managed projects, and dispatch-opened assignments."""
import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from server import PROFILES, ROOT, make_server
from store import Conflict, Store


def hub_configs():
    return [json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((ROOT / PROFILES["createxp-hub"]["configs"]).glob("*.json"))]


class CreateXPHub(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "createxp-hub.sqlite3"
        self.store = Store(self.path, hub_configs(), assignments_on_dispatch=True)

    def file_and_approve(self, workspace="mycohub", agent="copilot"):
        directive = self.store.correspond(workspace, {
            "kind": "directive", "agent": agent, "title": "TEST · Workflow demonstration",
            "scope": "Test assignment only.", "body": "Do not change project files.",
            "source": "test_createxp_hub.py",
        })
        self.store.approve_directive(workspace, directive, {"revision": 1})
        return directive

    def test_profiles_are_separate_services(self):
        mycohub, hub = PROFILES["mycohub"], PROFILES["createxp-hub"]
        self.assertEqual((mycohub["port"], mycohub["database"]), (8792, "phase1.sqlite3"))
        self.assertEqual(hub["port"], 8810)
        self.assertNotEqual(hub["directory"], mycohub["directory"])
        self.assertNotEqual(hub["configs"], mycohub["configs"])

    def test_managed_projects_are_registered_with_their_workspaces(self):
        projects = self.store.projects()
        self.assertEqual([project["id"] for project in projects], ["mycohub", "mycoquest-undergrowth"])
        for project in projects:
            self.assertTrue(project["workspaceLink"]["path"])
            self.assertTrue(project["repository"].startswith("https://github.com/Jefeh-Create/"))
        self.assertEqual(projects[0]["workspaceLink"]["service"], "http://127.0.0.1:8792/")

    def test_dispatch_requires_a_recorded_method(self):
        directive_id = self.file_and_approve()
        with self.assertRaisesRegex(ValueError, "how the directive was dispatched"):
            self.store.record_manual_dispatch("mycohub", directive_id, {"revision": 1})
        self.assertEqual(self.store.assignments(), [])

    def test_dispatch_opens_one_assignment_and_checkpoint_survives_restart(self):
        directive_id = self.file_and_approve()
        event = self.store.record_manual_dispatch("mycohub", directive_id, {
            "revision": 1, "method": "Pasted into Copilot Chat", "branch": "test/demo",
            "startRevision": "abc123"})
        self.assertIn("Pasted into Copilot Chat", event["detail"])
        task_id = event["assignment"]
        repeat = self.store.record_manual_dispatch("mycohub", directive_id, {
            "revision": 1, "method": "Second click"})
        self.assertEqual(repeat["dispatch_id"], event["dispatch_id"])
        item = self.store.workspace("mycohub")["hubWorkItems"][0]
        self.assertEqual((item["id"], item["owner"], item["branch"], item["revision"]),
                         (task_id, "copilot", "test/demo", "abc123"))
        self.assertEqual([(a["agent"], a["role"]) for a in item["authorizations"]],
                         [("copilot", "owner"), ("claude", "successor")])
        self.assertEqual(item["dispatch"]["dispatch_id"], event["dispatch_id"])
        self.store.create_checkpoint("mycohub", {
            "taskId": task_id, "owner": "copilot", "branch": "test/demo", "revision": "def456",
            "completed": "Opened the assignment.", "outstanding": "Nothing real.",
            "nextAction": "Resume from this checkpoint.", "evidence": ["test"]})

        reopened = Store(self.path, hub_configs(), assignments_on_dispatch=True)
        [assignment] = reopened.assignments()
        self.assertEqual(assignment["projectName"], "MycoHub")
        self.assertEqual(assignment["latestCheckpoint"]["next_action"], "Resume from this checkpoint.")
        self.assertEqual(assignment["revision"], "def456")
        self.assertEqual(assignment["status"], "checkpointed")
        self.assertEqual(reopened.workspace("mycoquest-undergrowth")["hubWorkItems"], [])

    def dispatched_to_copilot(self):
        directive_id = self.file_and_approve()
        return self.store.record_manual_dispatch("mycohub", directive_id, {
            "revision": 1, "method": "Pasted into Copilot Chat"})["assignment"]

    def checkpoint(self, task_id, owner="copilot", limit=False, workspace="mycohub"):
        return self.store.create_checkpoint(workspace, {
            "taskId": task_id, "owner": owner, "branch": "test/demo", "revision": "r1",
            "completed": "Part one.", "outstanding": "Part two.", "nextAction": "Do part two.",
            "evidence": ["test"], "limitReached": limit})

    def test_every_project_names_claudius_as_standing_backup(self):
        for project in self.store.projects():
            backup = self.store.workspace(project["id"])["backup"]
            self.assertEqual(backup["agent"], "claude")
            self.assertIn("not the Hollow Wood PowerShell session", backup["label"])

    def test_backup_is_not_authorized_twice_when_claudius_owns_the_assignment(self):
        directive_id = self.file_and_approve("mycoquest-undergrowth", "claude")
        task_id = self.store.record_manual_dispatch("mycoquest-undergrowth", directive_id, {
            "revision": 1, "method": "Typed into the Claude app"})["assignment"]
        item = self.store.workspace("mycoquest-undergrowth")["hubWorkItems"][0]
        self.assertEqual([(a["agent"], a["role"]) for a in item["authorizations"]], [("claude", "owner")])
        self.checkpoint(task_id, owner="claude", limit=True, workspace="mycoquest-undergrowth")
        with self.assertRaisesRegex(Conflict, "already owns"):
            self.store.hand_off_to_backup("mycoquest-undergrowth", task_id, {"reason": "x"})

    def test_limit_checkpoint_readies_handoff_to_claudius(self):
        task_id = self.dispatched_to_copilot()
        self.checkpoint(task_id)
        item = self.store.workspace("mycohub")["hubWorkItems"][0]
        self.assertFalse(item["handoffReady"])
        self.checkpoint(task_id, limit=True)
        item = self.store.workspace("mycohub")["hubWorkItems"][0]
        self.assertTrue(item["handoffReady"])
        self.assertEqual((item["ownerStatus"]["agent"], item["ownerStatus"]["availability"]),
                         ("copilot", "unavailable"))
        self.assertTrue(self.store.assignments()[0]["handoffReady"])

    def test_handoff_to_claudius_transfers_latest_checkpoint_once(self):
        task_id = self.dispatched_to_copilot()
        with self.assertRaisesRegex(Conflict, "checkpoint"):
            self.store.hand_off_to_backup("mycohub", task_id, {"reason": "Limit"})
        checkpoint = self.checkpoint(task_id, limit=True)
        transfer = self.store.hand_off_to_backup("mycohub", task_id, {"reason": "Copilot limit"})
        self.assertEqual((transfer["previous_owner"], transfer["successor"], transfer["checkpoint_id"]),
                         ("copilot", "claude", checkpoint["id"]))
        again = self.store.hand_off_to_backup("mycohub", task_id, {"reason": "Clicked twice"})
        self.assertEqual(again["id"], transfer["id"])
        item = Store(self.path, hub_configs(), assignments_on_dispatch=True).workspace("mycohub")["hubWorkItems"][0]
        self.assertEqual((item["owner"], item["status"], item["handoffReady"]), ("claude", "transferred", False))
        self.assertEqual(len(item["transfers"]), 1)
        self.assertEqual(item["checkpoints"][-1]["next_action"], "Do part two.")

    def test_handoff_authorizes_backup_for_assignments_opened_before_the_rule(self):
        task_id = self.dispatched_to_copilot()
        with self.store.transaction() as db:
            db.execute("DROP TRIGGER task_authorizations_no_delete")
            db.execute("DELETE FROM task_authorizations WHERE role='successor'")
        self.checkpoint(task_id, limit=True)
        transfer = self.store.hand_off_to_backup("mycohub", task_id, {"reason": "Copilot limit"})
        self.assertEqual(transfer["successor"], "claude")

    def test_handoff_requires_a_reason(self):
        task_id = self.dispatched_to_copilot()
        self.checkpoint(task_id, limit=True)
        with self.assertRaisesRegex(ValueError, "why"):
            self.store.hand_off_to_backup("mycohub", task_id, {"reason": " "})

    def test_unapproved_directive_cannot_be_dispatched(self):
        directive = self.store.correspond("mycoquest-undergrowth", {
            "kind": "directive", "agent": "claude", "title": "TEST", "scope": "x", "body": "y"})
        with self.assertRaises(Conflict):
            self.store.record_manual_dispatch("mycoquest-undergrowth", directive,
                                              {"revision": 1, "method": "Typed"})

    def test_original_mycohub_dispatch_is_unchanged(self):
        configs = [json.loads(path.read_text(encoding="utf-8"))
                   for path in sorted((ROOT / "local/workspaces").glob("*.json"))]
        store = Store(self.path.with_name("mycohub.sqlite3"), configs)
        directive = store.correspond("undergrowth", {
            "kind": "directive", "agent": "claude", "title": "T", "scope": "s", "body": "b"})
        store.approve_directive("undergrowth", directive, {"revision": 1})
        event = store.record_manual_dispatch("undergrowth", directive, {"revision": 1})
        self.assertNotIn("assignment", event)
        self.assertIn("Claudius acknowledgement is pending", event["detail"])

    def serve(self, profile):
        server = make_server(0, self.store, profile)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = http.client.HTTPConnection(server.host, timeout=5)
        self.addCleanup(client.close)

        def get(path):
            client.request("GET", path)
            response = client.getresponse()
            return response.status, response.read()
        return get

    def test_http_profile_identity_and_project_links(self):
        get = self.serve("createxp-hub")
        health = json.loads(get("/api/health")[1])
        self.assertEqual((health["service"], health["profile"]), ("Create XP Hub", "createxp-hub"))
        self.assertIn(b'name="createxp-hub"', get("/")[1])
        with patch("server.urlopen", side_effect=OSError("offline")):
            projects = json.loads(get("/api/projects")[1])
        self.assertEqual(projects[0]["workspaceStatus"]["serviceStatus"], {"online": False})
        self.assertIn("activeWorkspaces", projects[1]["workspaceStatus"])
        self.assertEqual(json.loads(get("/api/assignments")[1]), [])

    def test_http_handoff_route_is_hub_only(self):
        task_id = self.dispatched_to_copilot()
        self.checkpoint(task_id, limit=True)
        for profile, expected in (("mycohub", 404), ("createxp-hub", 201)):
            server = make_server(0, self.store, profile)
            Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            client = http.client.HTTPConnection(server.host, timeout=5)
            self.addCleanup(client.close)
            client.request("GET", "/api/session")
            token = json.loads(client.getresponse().read())["token"]
            client.request("POST", f"/api/workspaces/mycohub/assignments/{task_id}/handoff",
                           json.dumps({"reason": "Copilot limit"}),
                           {"Content-Type": "application/json", "Origin": "http://" + server.host,
                            "X-MycoHub-Session": token})
            response = client.getresponse()
            body = json.loads(response.read())
            self.assertEqual(response.status, expected, body)
        self.assertEqual(body["result"]["successor"], "claude")

    def test_mycohub_profile_keeps_its_identity(self):
        get = self.serve("mycohub")
        self.assertEqual(json.loads(get("/api/health")[1])["service"], "MycoHub")
        self.assertNotIn(b'name="createxp-hub"', get("/")[1])
        self.assertNotIn("workspaceStatus", json.loads(get("/api/projects")[1])[0])


if __name__ == "__main__":
    unittest.main()
