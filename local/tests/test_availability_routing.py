"""Agent availability set by the director, and role-based backup routing (director, 2026-12-09 08:55)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest
from contextlib import closing

from store import Conflict, Store
from server import load_configs
from test_platform_phase1 import PlatformBase
from test_stabilization import HttpBase


class Availability(PlatformBase):
    def test_director_sets_availability_with_a_note_and_it_is_append_only(self):
        first = self.store.set_availability("codex", {"state": "limit", "note": "Confirmed in the GPT usage page"})
        self.assertEqual((first["state"], first["source"], first["actor"]), ("limit", "director", "director"))
        now = self.store.availability("codex")
        self.assertEqual((now["state"], now["label"], now["source"], now["available"]), ("limit", "At usage limit", "director", False))
        self.store.set_availability("codex", {"state": "available", "note": "Usage reset"})
        self.assertTrue(self.store.availability("codex")["available"])
        self.assertEqual([e["state"] for e in self.store.availability_history("codex")], ["available", "limit"])

    def test_note_state_and_until_are_validated(self):
        for bad in ({"state": "limit"}, {"state": "limit", "note": "  "}, {"state": "sleeping", "note": "x"},
                    {"state": "busy", "note": "x", "until": "tomorrow-ish"}, {"state": "busy", "note": "x" * 301}):
            with self.assertRaises(ValueError):
                self.store.set_availability("codex", bad)
        with self.assertRaises(KeyError):
            self.store.set_availability("nobody", {"state": "busy", "note": "x"})
        with self.assertRaises(ValueError):
            self.store.set_availability("codex", {"state": "busy", "note": "x", "recordedBy": "gemini"})

    def test_an_agent_can_report_its_own_availability(self):
        event = self.store.set_availability("gemini", {"state": "available", "note": "Answered the test", "recordedBy": "gemini"})
        self.assertEqual(event["source"], "agent")

    def test_until_in_the_past_is_expired_and_old_states_are_stale(self):
        past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        self.store.set_availability("codex", {"state": "available", "note": "Until a minute ago", "until": past})
        now = self.store.availability("codex")
        self.assertTrue(now["expired"])
        self.assertFalse(now["available"])
        with closing(sqlite3.connect(self.store.path)) as db, db:
            old = (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
            db.execute("UPDATE agent_availability_events SET recorded_at=?", (old,))
        self.assertTrue(self.store.availability("codex")["stale"])

    def test_the_dashboard_and_office_show_the_current_state_and_source(self):
        self.store.set_availability("codex", {"state": "limit", "note": "GPT dashboard shows 100%"})
        crew = {member["agent"]: member for member in self.store.studio()["crew"]}
        self.assertEqual(crew["codex"]["availability"], "unavailable")
        self.assertEqual(crew["codex"]["availabilityNow"]["source"], "director")
        self.assertEqual(crew["codex"]["availabilityNow"]["note"], "GPT dashboard shows 100%")
        office = self.store.agent_office("codex")
        self.assertEqual(office["availabilityNow"]["label"], "At usage limit")
        self.assertEqual(office["availabilityEvents"][0]["note"], "GPT dashboard shows 100%")

    def test_mycohub_profile_has_no_availability_writes(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "m.sqlite3", load_configs("mycohub"))
            with self.assertRaises(KeyError):
                store.set_availability("codex", {"state": "busy", "note": "x"})
            with closing(sqlite3.connect(store.path)) as db:
                tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertFalse({"agent_availability_events", "role_routes", "directive_routes"} & tables)


class Routing(PlatformBase):
    def approve(self, agent="codex", workspace="mycohub"):
        directive = self.directive(workspace, agent, "QA review")
        result = self.store.approve_directive(workspace, directive, {"revision": 1})
        return directive, result

    def needs(self, directive):
        return next(item for item in self.store.needs_you() if item.get("directive") == directive)

    def test_default_roles(self):
        roles = {role["role"]: role for role in self.store.roles()}
        self.assertEqual((roles["qa"]["lead"], roles["qa"]["backups"], roles["qa"]["auto"]), ("codex", ["gemini"], True))
        self.assertEqual((roles["engineering"]["lead"], roles["engineering"]["backups"]), ("claude", ["copilot"]))
        self.assertEqual(roles["research"]["backups"], ["codex"])
        self.assertEqual(roles["automation"]["lead"], "hydrogen")

    def test_lead_available_or_unknown_keeps_the_directive(self):
        directive, result = self.approve()
        self.assertNotIn("routing", result)  # unknown availability: the Hub does not guess
        self.store.set_availability("codex", {"state": "available", "note": "ok"})
        directive, result = self.approve()
        self.assertNotIn("routing", result)
        self.assertEqual(self.needs(directive)["action"], "Send it and record the dispatch")

    def test_lead_out_routes_to_the_first_available_backup(self):
        self.store.set_availability("codex", {"state": "limit", "note": "GPT at its usage limit"})
        self.store.set_availability("gemini", {"state": "available", "note": "Answered the test"})
        directive, result = self.approve()
        self.assertEqual((result["routing"]["kind"], result["routing"]["to_agent"]), ("auto", "gemini"))
        self.assertIn("routed to Gemini (QA & architecture backup)", result["routing"]["reason"])
        item = self.needs(directive)
        self.assertEqual((item["kind"], item["agent"], item["action"]), ("dispatch-directive", "gemini", "Ready to send to Gemini"))
        dispatch = self.store.record_manual_dispatch("mycohub", directive, {"revision": 1, "method": "Pasted into Gemini"})
        self.assertEqual(dispatch["recipient"], "gemini")
        task = next(i for i in self.store.workspace("mycohub")["hubWorkItems"] if i["id"] == dispatch["assignment"])
        self.assertEqual(task["owner"], "gemini")
        with self.assertRaises(Conflict):  # the addressed lead is no longer the recipient
            self.store.acknowledge_directive("mycohub", directive, {"revision": 1, "agent": "codex"})
        self.store.acknowledge_directive("mycohub", directive, {"revision": 1, "agent": "gemini"})

    def test_backup_not_available_means_no_one_and_never_routes_to_them(self):
        self.store.set_availability("codex", {"state": "offline", "note": "Signed out"})
        self.store.set_availability("gemini", {"state": "busy", "note": "On research"})
        directive, result = self.approve()
        self.assertEqual((result["routing"]["kind"], result["routing"]["to_agent"]), ("none", None))
        item = self.needs(directive)
        self.assertEqual((item["kind"], item["action"]), ("no-one-available", "No one available for qa"))
        with self.assertRaises(Conflict):
            self.store.record_manual_dispatch("mycohub", directive, {"revision": 1, "method": "x"})

    def test_auto_routing_can_be_switched_off_per_role(self):
        self.store.update_role("qa", {"lead": "codex", "backups": ["gemini"], "auto": False})
        self.store.set_availability("codex", {"state": "limit", "note": "x"})
        self.store.set_availability("gemini", {"state": "available", "note": "x"})
        directive, result = self.approve()
        self.assertNotIn("routing", result)

    def test_director_can_undo_assign_and_recheck(self):
        self.store.set_availability("codex", {"state": "limit", "note": "x"})
        self.store.set_availability("gemini", {"state": "available", "note": "x"})
        directive, _ = self.approve()
        undo = self.store.route_directive("mycohub", directive, {"action": "undo", "revision": 1})
        self.assertEqual(undo["kind"], "undo")
        self.assertEqual(self.needs(directive)["agent"], "codex")
        with self.assertRaises(Conflict):  # never to an agent that is not available
            self.store.route_directive("mycohub", directive, {"action": "assign", "revision": 1, "agent": "claude"})
        self.store.set_availability("claude", {"state": "available", "note": "x"})
        self.store.route_directive("mycohub", directive, {"action": "assign", "revision": 1, "agent": "claude"})
        self.assertEqual(self.needs(directive)["agent"], "claude")
        recheck = self.store.route_directive("mycohub", directive, {"action": "recheck", "revision": 1})
        self.assertEqual(recheck["to_agent"], "gemini")

    def test_routing_is_for_new_dispatches_only(self):
        directive, _ = self.approve()
        self.store.record_manual_dispatch("mycohub", directive, {"revision": 1, "method": "Sent"})
        with self.assertRaises(Conflict):
            self.store.route_directive("mycohub", directive, {"action": "undo", "revision": 1})

    def test_roles_are_validated(self):
        for bad in ({"lead": "nobody", "backups": [], "auto": True}, {"lead": "codex", "backups": ["x"], "auto": True},
                    {"lead": "codex", "backups": [], "auto": "yes"}):
            with self.assertRaises(ValueError):
                self.store.update_role("qa", bad)
        with self.assertRaises(KeyError):
            self.store.update_role("nope", {"lead": "codex", "backups": [], "auto": True})
        role = self.store.update_role("qa", {"lead": "codex", "backups": ["gemini", "codex", "gemini", "claude"], "auto": True})
        self.assertEqual(role["backups"], ["gemini", "claude"])

    def test_routing_appears_in_the_activity_trail(self):
        self.store.set_availability("codex", {"state": "limit", "note": "x"})
        self.store.set_availability("gemini", {"state": "available", "note": "x"})
        directive, _ = self.approve()
        titles = [entry["title"] for entry in self.store.activity()]
        self.assertIn(f"Directive #{directive} routed automatically to Gemini", titles)


class AcknowledgedAtARevision(PlatformBase):
    def test_acknowledgement_records_the_starting_branch_and_revision(self):
        directive = self.directive("mycohub", "claude", "MycoQuest repair")
        self.store.approve_directive("mycohub", directive, {"revision": 1})
        dispatch = self.store.record_manual_dispatch("mycohub", directive, {"revision": 1, "method": "Pasted"})
        ack = self.store.acknowledge_directive("mycohub", directive, {
            "revision": 1, "agent": "claude", "startBranch": "fix/hollow-wood", "startRevision": "a1b2c3d"})
        self.assertEqual(ack["start"], {"branch": "fix/hollow-wood", "revision": "a1b2c3d"})
        self.assertIn("Starting from fix/hollow-wood @ a1b2c3d", ack["detail"])
        crew = {m["agent"]: m for m in self.store.studio()["crew"]}
        self.assertEqual(crew["claude"]["currentAssignment"]["start"], {"branch": "fix/hollow-wood", "revision": "a1b2c3d"})
        office = self.store.agent_office("claude")
        self.assertEqual(office["assignments"][0]["start"]["revision"], "a1b2c3d")
        task = next(i for i in self.store.workspace("mycohub")["hubWorkItems"] if i["id"] == dispatch["assignment"])
        self.assertEqual((task["branch"], task["revision"]), ("fix/hollow-wood", "a1b2c3d"))


class Http(HttpBase):
    def test_routes_are_hub_only_and_need_a_session(self):
        server, call = self.client()
        status, body = call("POST", "/api/agents/codex/availability", {"state": "limit", "note": "GPT at limit"})
        self.assertEqual(status, 201)
        self.assertEqual(body["result"]["state"], "limit")
        self.assertEqual(call("POST", "/api/agents/codex/availability", {"state": "limit", "note": "x"}, token="bad")[0], 403)
        self.assertEqual(call("GET", "/api/roles")[0], 200)
        self.assertEqual(call("POST", "/api/roles/qa", {"lead": "codex", "backups": ["gemini"], "auto": True})[0], 201)
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "m.sqlite3", load_configs("mycohub"))
            other_server, mycohub = self.client("mycohub", store)
            self.assertEqual(mycohub("POST", "/api/agents/codex/availability", {"state": "limit", "note": "x"})[0], 404)
            self.assertEqual(mycohub("GET", "/api/roles")[0], 404)
            other_server.shutdown()
            other_server.server_close()


if __name__ == "__main__":
    unittest.main()
