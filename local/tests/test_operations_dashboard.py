"""The Operations Dashboard (director, 2026-12-09 07:10): the renamed home view, its real figures,
inline actions on the mission queue, and the data the server gives it."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from test_platform_phase1 import PlatformBase

ROOT = Path(__file__).resolve().parents[2]
OPS = (ROOT / "js" / "core" / "ops.js").as_uri()
PLATFORM = (ROOT / "js" / "views" / "platform.js").read_text(encoding="utf-8")
APP = (ROOT / "js" / "app.js").read_text(encoding="utf-8")


def run(expression):
    script = f"import * as ops from '{OPS}'; console.log(JSON.stringify({expression}));"
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                         encoding="utf-8", timeout=20, check=True).stdout
    return json.loads(out)


class Rename(unittest.TestCase):
    def test_studio_command_is_now_the_operations_dashboard(self):
        self.assertIn("'hub-home': guard(operationsDashboard)", PLATFORM)
        self.assertIn("['hub-home', 'Operations', 'gauge']", PLATFORM)
        self.assertIn('<h1 id="ops-title">Operations Dashboard</h1>', PLATFORM)
        self.assertIn("'hub-home': 'Operations Dashboard'", APP)
        self.assertNotIn("Studio Command", PLATFORM + APP)

    def test_operations_address_is_an_alias_for_the_home_view(self):
        self.assertIn("if (CXP && (hash === 'operations' || hash === '#operations')) return 'hub-home';", APP)


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to run the dashboard figures")
class Figures(unittest.TestCase):
    STUDIO = {
        "attention": 3,
        "needsYou": [{}, {}, {}],
        "crew": [{"connected": True, "currentAssignment": {"title": "a"}}, {"connected": True}, {"connected": False}],
        "portfolio": [
            {"activeAssignments": 5, "openDirectives": 0, "board": {"active": [1, 2], "checkpointed": [1, 2], "transferred": [1]}},
            {"activeAssignments": 1, "openDirectives": 2, "board": {"active": [1]}},
        ],
    }
    PROJECTS = [{"workspaceStatus": {"serviceStatus": {"online": True}}}, {"workspaceStatus": None}]

    def test_offline_links_count_but_internal_projects_do_not(self):
        projects = self.PROJECTS + [{"workspaceLink": {"service": "http://127.0.0.1:8810/"}}]
        k = run(f"ops.kpis({json.dumps(self.STUDIO)}, null, {json.dumps(projects)})")
        self.assertEqual((k["online"], k["services"]), (1, 2))

    def test_kpis_are_sums_of_what_the_hub_reports(self):
        args = json.dumps([self.STUDIO, {"buildInfo": {"short": "abc1234", "state": "clean"}}, self.PROJECTS])
        k = run(f"ops.kpis(...{args})")
        self.assertEqual(k, {"needsYou": 3, "activeAssignments": 6, "openDirectives": 2, "crewConnected": 2,
                             "crewWorking": 1, "crewTotal": 3, "services": 1, "online": 1,
                             "build": {"short": "abc1234", "state": "clean"}})
        self.assertIsNone(run(f"ops.kpis({json.dumps(self.STUDIO)}, null, [])")["build"])

    def test_assignment_totals_add_every_board_column(self):
        self.assertEqual(run(f"ops.boardTotals({json.dumps(self.STUDIO)})"), {"active": 3, "checkpointed": 2, "transferred": 1})

    def test_feed_filter_chips(self):
        entries = [{"category": c} for c in ("directive", "approval", "dispatch", "checkpoint", "handoff", "qa")]
        self.assertEqual(len(run(f"ops.filterFeed({json.dumps(entries)}, 'all')")), 6)
        self.assertEqual([e["category"] for e in run(f"ops.filterFeed({json.dumps(entries)}, 'directive')")], ["directive", "approval"])
        self.assertEqual(len(run(f"ops.filterFeed({json.dumps(entries)}, 'nonsense')")), 6)

    def test_inline_actions_only_for_directives_the_hub_can_act_on(self):
        approve = run("ops.inlineAction({ kind: 'approve-directive', project: 'mycohub', directive: 4, revision: 2 })")
        self.assertEqual(approve, {"kind": "approve", "url": "/api/workspaces/mycohub/directives/4/approve", "payload": {"revision": 2}})
        dispatch = run("ops.inlineAction({ kind: 'dispatch-directive', project: 'mycoquest-undergrowth', directive: 4, revision: 1 })")
        self.assertEqual(dispatch["url"], "/api/workspaces/mycoquest-undergrowth/directives/4/dispatch")
        self.assertEqual(dispatch["needs"], "method")
        for kind in ("handoff-ready", "disposition", "permission", "dispatch-failed"):
            self.assertIsNone(run(f"ops.inlineAction({{ kind: '{kind}', project: 'p', directive: 1, revision: 1 }})"))
        self.assertIsNone(run("ops.inlineAction({ kind: 'approve-directive', project: 'p' })"))


class TheCentreExplainsItself(unittest.TestCase):
    def test_label_names_the_count_and_links_the_oldest_and_the_queue(self):
        block = PLATFORM[PLATFORM.index("function coreLabel(count, oldest) {"):]
        block = block[:block.index("\n}\n")]
        self.assertIn("All clear", block)
        self.assertIn("need${count === 1 ? 's' : ''} you", block)
        self.assertIn('href="#cxp-inbox">Queue →</a>', block)
        self.assertIn("Oldest: ${esc(oldest.title)}", block)
        self.assertIn("const oldest = studio.needsYou[0] || null;", PLATFORM)

    def test_available_agents_light_up_and_unknown_or_offline_recede(self):
        css = (ROOT / "styles" / "createxp.css").read_text(encoding="utf-8")
        self.assertIn(".xp-brand .xp-node.is-idle, .xp-brand .xp-node.is-offline { opacity: .42;", css)
        self.assertIn(".xp-brand .xp-node.is-ready { opacity: 1; }", css)
        self.assertIn(".xp-brand .xp-node.is-blocked .xp-node-halo { opacity: 0; }", css)
        self.assertIn(".xp-brand .xp-node.is-pending .xp-node-halo { opacity: .5; animation: xpPulse 1.6s", css)
        self.assertIn(".xp-brand .xp-node:hover, .xp-brand .xp-node:focus-visible { opacity: 1; }", css)


class InlineActionsAskFirst(unittest.TestCase):
    def test_both_writes_confirm_and_dispatch_needs_a_method(self):
        approve = PLATFORM[PLATFORM.index("async 'cxp-approve'"):PLATFORM.index("async 'cxp-dispatch'")]
        dispatch = PLATFORM[PLATFORM.index("async 'cxp-dispatch'"):PLATFORM.index("'cxp-feed-filter'")]
        for block in (approve, dispatch):
            self.assertIn("if (!confirm(", block)
            self.assertIn("net.postJson(", block)
            self.assertIn("toast(error.message", block)
        self.assertIn("if (!method) {", dispatch)
        self.assertLess(dispatch.index("if (!method)"), dispatch.index("confirm("))


class BrandArtworkIsServedByTheHubOnly(unittest.TestCase):
    def get(self, profile, path):
        import http.client
        from threading import Thread
        from server import make_server, load_configs
        from store import Store
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store = Store(Path(folder.name) / "s.sqlite3", load_configs(profile))
        server = make_server(0, store, profile)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        client = http.client.HTTPConnection(server.host, timeout=5)
        self.addCleanup(client.close)
        client.request("GET", path)
        response = client.getresponse()
        return response.status, response.getheader("Content-Type"), response.read()

    def test_hub_serves_the_artwork_with_image_types(self):
        status, kind, body = self.get("createxp-hub", "/assets/brand/cxp-mark.webp")
        self.assertEqual((status, kind), (200, "image/webp"))
        self.assertEqual(body[8:12], b"WEBP")
        self.assertEqual(self.get("createxp-hub", "/assets/brand/cxp-tile-32.png")[:2], (200, "image/png"))
        self.assertEqual(self.get("createxp-hub", "/assets/brand/../../local/server.py")[0], 404)
        self.assertEqual(self.get("createxp-hub", "/assets/brand/missing.png")[0], 404)

    def test_mycohub_does_not(self):
        self.assertEqual(self.get("mycohub", "/assets/brand/cxp-mark.webp")[0], 404)


class NeedsYouCarriesTheRevision(PlatformBase):
    def test_directive_items_name_the_directive_and_revision(self):
        draft = self.directive("mycoquest-undergrowth", "gemini", "Draft first")
        approved = self.directive("mycohub", "codex", "Approved second")
        self.store.approve_directive("mycohub", approved, {"revision": 1})
        queue = {item["kind"]: item for item in self.store.needs_you()}
        self.assertEqual((queue["approve-directive"]["directive"], queue["approve-directive"]["revision"]), (draft, 1))
        self.assertEqual((queue["dispatch-directive"]["directive"], queue["dispatch-directive"]["revision"]), (approved, 1))

    def test_the_dashboard_actions_work_against_the_store(self):
        directive = self.directive("mycohub", "codex", "Act inline")
        self.store.approve_directive("mycohub", directive, {"revision": 1})
        self.store.record_manual_dispatch("mycohub", directive, {"revision": 1, "method": "Pasted into the Codex session"})
        self.assertEqual([item for item in self.store.needs_you() if item.get("directive") == directive], [])


if __name__ == "__main__":
    unittest.main()
